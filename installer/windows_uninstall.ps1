$ErrorActionPreference = 'Stop'

function Remove-EmptyDirectory($Path) {
    if ((Test-Path -LiteralPath $Path -PathType Container) -and
        -not (Get-ChildItem -LiteralPath $Path -Force | Select-Object -First 1)) {
        [IO.Directory]::Delete($Path)
    }
}

try {
    Set-Location -LiteralPath $env:SystemRoot
    [IO.Directory]::SetCurrentDirectory($env:SystemRoot)

    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        $arguments = '-NoProfile -ExecutionPolicy Bypass -File "{0}"' -f $PSCommandPath
        $uninstaller = Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') `
            -ArgumentList $arguments -WorkingDirectory $env:SystemRoot -Verb RunAs -Wait -PassThru
        exit $uninstaller.ExitCode
    }

    Write-Host 'Removing HajezNet...'
    $executables = @((Join-Path $PSScriptRoot 'HajezNet.exe'), (Join-Path $PSScriptRoot 'HajezNetRescue.exe'))
    Get-Process -Name HajezNet, HajezNetRescue -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -in $executables } | ForEach-Object {
            Stop-Process -InputObject $_ -ErrorAction Stop
            if (-not $_.WaitForExit(5000)) {
                throw "Could not stop $($_.ProcessName). Close it and try again."
            }
        }

    foreach ($relativePath in $manifest.files) {
        $file = Join-Path $PSScriptRoot $relativePath
        if (Test-Path -LiteralPath $file -PathType Leaf) {
            Remove-Item -LiteralPath $file -Force
        }
    }
    foreach ($relativePath in $manifest.directories) {
        Remove-EmptyDirectory (Join-Path $PSScriptRoot $relativePath)
    }

    $shortcuts = $manifest.shortcuts | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf }
    if ($shortcuts) {
        $shell = New-Object -ComObject WScript.Shell
        foreach ($shortcut in $shortcuts) {
            if ($shell.CreateShortcut($shortcut).TargetPath -in $executables) {
                Remove-Item -LiteralPath $shortcut -Force
            }
        }
    }
    Remove-EmptyDirectory $manifest.startMenu

    $key = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\HajezNet'
    if ((Test-Path -LiteralPath $key) -and
        (Get-ItemProperty -LiteralPath $key).InstallLocation -eq $PSScriptRoot) {
        Remove-Item -LiteralPath $key
    }

    $launcher = [IO.Path]::ChangeExtension($PSCommandPath, '.cmd')
    if (Test-Path -LiteralPath $launcher) {
        Remove-Item -LiteralPath $launcher -Force
    }
    Remove-Item -LiteralPath $PSCommandPath -Force
    Remove-EmptyDirectory $PSScriptRoot
    Write-Host 'HajezNet was removed.'
    exit 0
} catch {
    Write-Host "Could not finish removing HajezNet. $($_.Exception.Message)" -ForegroundColor Red
    Read-Host 'Press Enter to close' | Out-Null
    exit 1
}

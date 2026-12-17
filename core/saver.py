"""Serialize saver changes with the independent rollback process (Windows, Linux, macOS)."""
import math
import os
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from core.firewall import FirewallManager
from db.storage import Storage


@contextmanager
def policy_lock():
    if sys.platform == "win32":
        import win32event

        handle = win32event.CreateMutex(None, False, "HajezNet_Saver_Policy")
        try:
            result = win32event.WaitForSingleObject(handle, 15000)
            if result not in (0, 128):
                raise TimeoutError("HajezNet policy busy")
            try:
                yield
            finally:
                win32event.ReleaseMutex(handle)
        finally:
            handle.Close()
        return

    import fcntl

    lock_path = os.path.join(tempfile.gettempdir(), "hajeznet_saver_policy.lock")
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    deadline = time.monotonic() + 15.0
    try:
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("HajezNet policy busy")
                time.sleep(0.05)
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def _posix_ready_path(token: str) -> Path:
    return Path(tempfile.gettempdir()) / f"hajeznet_trial_{token}.ready"


def start_watchdog(token):
    if getattr(sys, "frozen", False):
        rescue_name = "HajezNetRescue.exe" if sys.platform == "win32" else "HajezNetRescue"
        args = [str(Path(sys.executable).with_name(rescue_name))]
    else:
        args = [sys.executable, str(Path(__file__).resolve().parents[1] / "rescue.py")]

    if sys.platform == "win32":
        import win32event

        ready = win32event.CreateEvent(None, True, False, "HajezNet_trial_" + token)
        try:
            subprocess.Popen(args + ["--watch", token], creationflags=subprocess.CREATE_NO_WINDOW)
            if win32event.WaitForSingleObject(ready, 20000) != 0:
                raise RuntimeError("Recovery process did not start")
        finally:
            ready.Close()
        return

    ready_file = _posix_ready_path(token)
    try:
        ready_file.unlink()
    except FileNotFoundError:
        pass
    subprocess.Popen(args + ["--watch", token], start_new_session=True)
    deadline = time.monotonic() + 20.0
    while time.monotonic() < deadline:
        if ready_file.exists():
            try:
                ready_file.unlink()
            except OSError:
                pass
            return
        time.sleep(0.1)
    raise RuntimeError("Recovery process did not start")


class Saver:
    def __init__(self, storage=None, firewall=None):
        self.db = storage or Storage.get_instance()
        self.fw = firewall or FirewallManager.get_instance()

    def trial(self):
        return self.db.get_setting("saver_trial", None)

    def begin(self, network=""):
        with policy_lock():
            if self.trial() or self.db.get_setting("whitelist_mode_enabled", False):
                raise RuntimeError("Saver already active or pending cleanup")
            if not self.fw.is_available():
                raise RuntimeError("Firewall unavailable")
            token = uuid4().hex
            first = not self.db.get_setting("saver_confirmed_once", False)
            if first:
                start_watchdog(token)
            self.db.set_setting("saver_source", network)
            if first:
                self.db.set_setting("saver_trial", {"token": token, "until": time.time() + 60})
            self.db.set_setting("saver_skipped", None)
            self.db.set_setting("whitelist_mode_enabled", True)
            return token if first else None

    def remaining(self, trial):
        return max(0, min(60, math.ceil(trial["until"] - time.time())))

    def confirm(self, token):
        with policy_lock():
            trial = self.trial()
            if not trial or trial["token"] != token:
                return False
            if not self.remaining(trial):
                self.stop()
                return False
            self.db.set_setting("saver_trial", None)
            self.db.set_setting("saver_confirmed_once", True)
            return True

    def stop(self):
        with policy_lock():
            self.db.set_setting("whitelist_mode_enabled", False)
            self.db.set_setting("saver_skipped", self.db.get_setting("saver_source", ""))
            self.fw.disable_whitelist_mode()
            if self.db.get_setting("saver_source", None) is None:
                from core.windows_updates import COMMON_UPDATERS
                keep = {path.lower() for u in COMMON_UPDATERS for path in u["known_paths"]}
                keep.update(path for path, row in self.db.get_all_app_rules().items() if row["block_mode"])
                for rule in self.fw.get_all_hajeznet_rules():
                    if rule["source"] == "legacy" and rule["app"].lower() not in keep:
                        self.fw.remove_rule(rule)
                self.db.set_setting("saver_source", "")
            self.db.set_setting("saver_exceptions", [])
            self.db.set_setting("saver_trial", None)

    def expire(self, token, interrupted=False):
        with policy_lock():
            trial = self.trial()
            if trial and trial["token"] == token and (interrupted or not self.remaining(trial)):
                self.stop()

    def enforce(self, active):
        with policy_lock():
            if not self.db.get_setting("whitelist_mode_enabled", False):
                return
            trial = self.trial()
            if trial and not self.remaining(trial):
                self.stop()
                return
            network = self.db.get_setting("saver_source", "")
            allowed = self.db.get_whitelisted_apps() | set(self.db.get_setting("saver_exceptions", []))
            self.fw.apply_whitelist_mode(allowed, active, "profile" if network else "saver", network)

    def undo(self, rule):
        with policy_lock():
            if rule["source"] in ("saver", "profile"):
                exceptions = set(self.db.get_setting("saver_exceptions", []))
                exceptions.add(rule["app"].lower())
                self.db.set_setting("saver_exceptions", sorted(exceptions))
            self.fw.remove_rule(rule)
            if rule["source"] in ("legacy", "manual") and self.db.get_app_rule(rule["app"]):
                mode = self.fw.get_app_block_status(rule["app"], "manual")
                self.db.set_app_rule(rule["app"], os.path.basename(rule["app"]), block_mode=mode)


def watch(token):
    saver = Saver()
    if sys.platform == "win32":
        import win32event
        ready = win32event.OpenEvent(win32event.EVENT_MODIFY_STATE, False, "HajezNet_trial_" + token)
        win32event.SetEvent(ready)
        ready.Close()
    else:
        _posix_ready_path(token).write_text("ready", encoding="utf-8")

    observed = None
    while True:
        try:
            with policy_lock():
                trial = saver.trial()
                if not trial or trial["token"] != token:
                    return
                if observed is None:
                    observed = time.monotonic()
                saver.expire(token, interrupted=time.monotonic() - observed >= 60)
        except Exception:
            pass
        time.sleep(1)

(function () {
  const downloads = window.HAJEZNET_RELEASE?.platforms;
  const packages = {
    setup: downloads?.windows.setup,
    portable: downloads?.windows.portable,
    linux: downloads?.linux,
    macos: downloads?.macos
  };

  function renderDownloadState(lang) {
    const release = window.HAJEZNET_RELEASE;
    if (!release) return;
    document.querySelector('[data-release="version"]').textContent = 'v' + release.version;
    document.getElementById('heroSizeVal').textContent =
      lang === 'en' ? packages.setup.sizeLabel : packages.setup.sizeLabelAr;

    document.querySelectorAll('[data-release-download]').forEach(link => {
      const pkg = packages[link.dataset.releaseDownload];
      if (pkg) {
        link.href = pkg.url;
        link.download = pkg.fileName;
      }
    });
  }

  function initDownloadModal() {
    const modal = document.getElementById('downloadModal');
    const manual = document.getElementById('modalManualBtn');
    const file = document.getElementById('modalFileName');
    const steps = document.getElementById('modalStepsList');
    const close = document.getElementById('closeDownloadModalBtn');

    document.querySelectorAll('[data-release-download]').forEach(link => {
      link.addEventListener('click', event => {
        if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        const t = window.HAJEZNET_TRANSLATIONS[document.documentElement.lang].modal;
        const instructions = {
          setup: [t.winStep1, t.winStep2, t.winStep3],
          portable: [t.portableStep1, t.portableStep2],
          linux: [t.linuxStep1, t.linuxStep2, t.linuxStep3],
          macos: [t.macStep1, t.macStep2, t.macStep3]
        };
        file.textContent = link.download;
        manual.href = link.href;
        manual.download = link.download;
        steps.innerHTML = instructions[link.dataset.releaseDownload].map(step => '<li>' + step + '</li>').join('');
        if (!modal.open) {
          modal.showModal();
          document.body.classList.add('overflow-hidden');
          close.focus();
        }
      });
    });

    close.addEventListener('click', () => modal.close());
    document.getElementById('closeDownloadModalFooterBtn').addEventListener('click', () => modal.close());
    modal.addEventListener('click', event => {
      if (event.target === modal) modal.close();
    });
    modal.addEventListener('close', () => document.body.classList.remove('overflow-hidden'));
  }

  function initMobileMenu() {
    const button = document.getElementById('mobileMenuBtn');
    const menu = document.getElementById('mobileMenu');
    const close = document.getElementById('closeMobileMenuBtn');

    function closeMenu() {
      menu.classList.add('hidden');
      button.setAttribute('aria-expanded', 'false');
      document.body.classList.remove('overflow-hidden');
      button.focus();
    }

    button.addEventListener('click', () => {
      menu.classList.remove('hidden');
      button.setAttribute('aria-expanded', 'true');
      document.body.classList.add('overflow-hidden');
      close.focus();
    });
    close.addEventListener('click', closeMenu);
    menu.addEventListener('click', event => {
      if (event.target === menu || event.target.closest('.mobile-nav-link')) closeMenu();
    });
    menu.addEventListener('keydown', event => {
      if (event.key === 'Escape') closeMenu();
    });
    const desktop = window.matchMedia('(min-width: 761px)');
    desktop.addEventListener('change', event => {
      if (event.matches && !menu.classList.contains('hidden')) closeMenu();
    });
  }

  window.toggleHajezLang = function () {
    const next = document.documentElement.lang === 'ar' ? 'en' : 'ar';
    window.setLanguage(next);
  };
  window.renderHajezNetDynamic = renderDownloadState;

  document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('currentYear').textContent = new Date().getFullYear();
    initMobileMenu();
    initDownloadModal();
  });
})();

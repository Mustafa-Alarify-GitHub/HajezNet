/**
 * ==============================================================================
 * HajezNet (حاجز نت) — Multi-OS Download & UI Controller (main.js)
 * ==============================================================================
 */

(function () {
  let selectedOs = 'windows';

  function detectVisitorOs() {
    const ua = (navigator.userAgent || '').toLowerCase();
    if (ua.includes('mac os') || ua.includes('macintosh')) return 'macos';
    if (ua.includes('linux') && !ua.includes('android')) return 'linux';
    return 'windows';
  }

  function getLang() {
    return typeof window.getCurrentLanguage === 'function' ? window.getCurrentLanguage() : 'ar';
  }

  function getDict(lang) {
    return (window.HAJEZNET_TRANSLATIONS && window.HAJEZNET_TRANSLATIONS[lang]) || window.HAJEZNET_TRANSLATIONS.ar;
  }

  function renderDownloadState(lang) {
    const rel = window.HAJEZNET_RELEASE;
    if (!rel || !rel.platforms) return;
    const isEn = lang === 'en';
    const t = getDict(lang);

    document.querySelectorAll('[data-release="version"]').forEach(el => {
      el.textContent = 'v' + rel.version;
    });

    const winSetup = rel.platforms.windows.setup;
    const winPort = rel.platforms.windows.portable;
    const linPkg = rel.platforms.linux;
    const macPkg = rel.platforms.macos;

    // Hero primary button + size (always reflects selected OS or defaults to Windows Setup)
    const heroBtn = document.getElementById('heroDownloadBtn');
    const heroSize = document.getElementById('heroSizeVal');
    if (heroBtn) {
      heroBtn.setAttribute('href', winSetup.url);
      heroBtn.setAttribute('download', winSetup.fileName);
    }
    if (heroSize) {
      heroSize.textContent = isEn ? winSetup.sizeLabel : winSetup.sizeLabelAr;
    }

    // Active OS Tabs
    document.querySelectorAll('.os-tab-btn').forEach(btn => {
      btn.classList.toggle('active', btn.getAttribute('data-os') === selectedOs);
    });

    const primaryBtn = document.getElementById('osPrimaryDownloadBtn');
    const primaryLabel = document.getElementById('osPrimaryDownloadLabel');
    const primarySize = document.getElementById('osPrimarySizeBadge');
    const secondaryRow = document.getElementById('osSecondaryRow');

    if (!primaryBtn || !primaryLabel || !secondaryRow) return;

    if (selectedOs === 'windows') {
      primaryBtn.setAttribute('href', winSetup.url);
      primaryBtn.setAttribute('download', winSetup.fileName);
      primaryBtn.setAttribute('data-modal-os', 'windows');
      primaryLabel.textContent = t.download.winBtn;
      if (primarySize) primarySize.textContent = isEn ? winSetup.sizeLabel : winSetup.sizeLabelAr;
      secondaryRow.innerHTML = `
        <a href="${winPort.url}" download="${winPort.fileName}" data-trigger-modal="windows"
           class="inline-flex items-center gap-1.5 text-xs font-bold text-blue-700 hover:text-blue-900 underline decoration-blue-300 underline-offset-4 transition-colors">
          <span>${t.download.winPortable}</span>
          <span class="font-mono text-[11px] text-slate-500">(${isEn ? winPort.sizeLabel : winPort.sizeLabelAr})</span>
        </a>
      `;
    } else if (selectedOs === 'linux') {
      primaryBtn.setAttribute('href', linPkg.url);
      primaryBtn.setAttribute('download', linPkg.fileName);
      primaryBtn.setAttribute('data-modal-os', 'linux');
      primaryLabel.textContent = t.download.linuxBtn;
      if (primarySize) primarySize.textContent = isEn ? linPkg.sizeLabel : linPkg.sizeLabelAr;
      secondaryRow.innerHTML = `<span class="text-xs font-semibold text-slate-600">${t.download.linuxHint}</span>`;
    } else {
      primaryBtn.setAttribute('href', macPkg.url);
      primaryBtn.setAttribute('download', macPkg.fileName);
      primaryBtn.setAttribute('data-modal-os', 'macos');
      primaryLabel.textContent = t.download.macBtn;
      if (primarySize) primarySize.textContent = isEn ? macPkg.sizeLabel : macPkg.sizeLabelAr;
      secondaryRow.innerHTML = `<span class="text-xs font-semibold text-slate-600">${t.download.macHint}</span>`;
    }
  }

  function openDownloadModal(osKey, href, fileName) {
    const modal = document.getElementById('downloadModal');
    if (!modal) return;
    const lang = getLang();
    const t = getDict(lang);
    const rel = window.HAJEZNET_RELEASE;

    const fileEl = document.getElementById('modalFileName');
    const manualBtn = document.getElementById('modalManualBtn');
    const stepsEl = document.getElementById('modalStepsList');

    let fallbackUrl = rel.platforms.windows.setup.url;
    let fallbackFile = rel.platforms.windows.setup.fileName;
    let steps = [t.modal.winStep1, t.modal.winStep2, t.modal.winStep3];

    if (osKey === 'linux') {
      fallbackUrl = rel.platforms.linux.url;
      fallbackFile = rel.platforms.linux.fileName;
      steps = [t.modal.linuxStep1, t.modal.linuxStep2, t.modal.linuxStep3];
    } else if (osKey === 'macos') {
      fallbackUrl = rel.platforms.macos.url;
      fallbackFile = rel.platforms.macos.fileName;
      steps = [t.modal.macStep1, t.modal.macStep2, t.modal.macStep3];
    }

    if (fileEl) fileEl.textContent = fileName || fallbackFile;
    if (manualBtn) {
      manualBtn.setAttribute('href', href || fallbackUrl);
      manualBtn.setAttribute('download', fileName || fallbackFile);
    }
    if (stepsEl) {
      stepsEl.innerHTML = steps.map(s => `<li>${s}</li>`).join('');
    }

    modal.classList.add('open');
    document.body.classList.add('overflow-hidden');
  }

  function closeDownloadModal() {
    const modal = document.getElementById('downloadModal');
    if (!modal) return;
    modal.classList.remove('open');
    document.body.classList.remove('overflow-hidden');
  }

  function initFaqAccordion() {
    const items = document.querySelectorAll('.faq-item');
    items.forEach((item, index) => {
      const q = item.querySelector('.faq-question');
      const a = item.querySelector('.faq-answer');
      if (!q || !a) return;

      // Keep first FAQ expanded by default (exact reference image match)
      if (index === 0) {
        item.classList.add('active');
        a.style.maxHeight = a.scrollHeight + 40 + 'px';
      }

      q.addEventListener('click', () => {
        const wasOpen = item.classList.contains('active');
        items.forEach(other => {
          other.classList.remove('active');
          const otherAns = other.querySelector('.faq-answer');
          if (otherAns) otherAns.style.maxHeight = null;
        });
        if (!wasOpen) {
          item.classList.add('active');
          a.style.maxHeight = a.scrollHeight + 36 + 'px';
        }
      });
    });
  }

  function initMobileMenu() {
    const btn = document.getElementById('mobileMenuBtn');
    const menu = document.getElementById('mobileMenu');
    const close = document.getElementById('closeMobileMenuBtn');
    if (!btn || !menu) return;

    const closeMenu = () => {
      menu.classList.add('hidden');
      document.body.classList.remove('overflow-hidden');
    };
    btn.addEventListener('click', () => {
      menu.classList.remove('hidden');
      document.body.classList.add('overflow-hidden');
    });
    if (close) close.addEventListener('click', closeMenu);
    menu.addEventListener('click', e => {
      if (e.target === menu) closeMenu();
    });
    menu.querySelectorAll('.mobile-nav-link').forEach(link => {
      link.addEventListener('click', closeMenu);
    });
  }

  window.toggleHajezLang = function () {
    const next = getLang() === 'ar' ? 'en' : 'ar';
    if (typeof window.setLanguage === 'function') window.setLanguage(next);
  };

  window.renderHajezNetDynamic = function (lang) {
    renderDownloadState(lang);
    // Re-adjust height of currently expanded FAQ after language change
    document.querySelectorAll('.faq-item.active .faq-answer').forEach(a => {
      a.style.maxHeight = a.scrollHeight + 40 + 'px';
    });
  };

  document.addEventListener('DOMContentLoaded', () => {
    const yearEl = document.getElementById('currentYear');
    if (yearEl) yearEl.textContent = new Date().getFullYear();

    selectedOs = detectVisitorOs();
    initMobileMenu();
    initFaqAccordion();
    renderDownloadState(getLang());

    document.querySelectorAll('.os-tab-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        selectedOs = btn.getAttribute('data-os') || 'windows';
        renderDownloadState(getLang());
      });
    });

    document.addEventListener('click', e => {
      const dlLink = e.target.closest('[data-trigger-modal], #heroDownloadBtn, #osPrimaryDownloadBtn');
      if (!dlLink) return;
      const osKey = dlLink.getAttribute('data-modal-os') || dlLink.getAttribute('data-trigger-modal') || selectedOs;
      const href = dlLink.getAttribute('href');
      const fname = dlLink.getAttribute('download');
      setTimeout(() => openDownloadModal(osKey, href, fname), 250);
    });

    const closeBtn = document.getElementById('closeDownloadModalBtn');
    const closeBtn2 = document.getElementById('closeDownloadModalFooterBtn');
    const modal = document.getElementById('downloadModal');
    if (closeBtn) closeBtn.addEventListener('click', closeDownloadModal);
    if (closeBtn2) closeBtn2.addEventListener('click', closeDownloadModal);
    if (modal) {
      modal.addEventListener('click', e => {
        if (e.target === modal) closeDownloadModal();
      });
    }
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape') closeDownloadModal();
    });
  });
})();

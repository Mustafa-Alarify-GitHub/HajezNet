/**
 * ==============================================================================
 * HajezNet - Internationalization (i18n) Engine
 * Matches FireSoft's exact bilingual architecture (Arabic RTL & English LTR)
 * ==============================================================================
 */

(function () {
  const STORAGE_KEY = 'hajeznet_lang';
  const DEFAULT_LANG = 'ar';

  function getNestedTranslation(obj, path) {
    if (!obj || !path) return null;
    return path.split('.').reduce((prev, curr) => (prev ? prev[curr] : null), obj);
  }

  function getCurrentLanguage() {
    try {
      const urlParams = new URLSearchParams(window.location.search);
      const urlLang = urlParams.get('lang');
      if (urlLang === 'ar' || urlLang === 'en') {
        return urlLang;
      }
    } catch (e) {}

    try {
      const savedLang = localStorage.getItem(STORAGE_KEY) || localStorage.getItem('firesoft_lang');
      if (savedLang === 'ar' || savedLang === 'en') {
        return savedLang;
      }
    } catch (e) {}

    return DEFAULT_LANG;
  }

  function setLanguage(lang) {
    if (lang !== 'ar' && lang !== 'en') lang = DEFAULT_LANG;

    try {
      localStorage.setItem(STORAGE_KEY, lang);
    } catch (e) {}

    const isRtl = lang === 'ar';
    document.documentElement.lang = lang;
    document.documentElement.dir = isRtl ? 'rtl' : 'ltr';

    if (document.body) {
      document.body.classList.toggle('lang-ar', isRtl);
      document.body.classList.toggle('lang-en', !isRtl);
    }

    if (typeof HAJEZNET_TRANSLATIONS !== 'undefined' && HAJEZNET_TRANSLATIONS[lang]) {
      const dict = HAJEZNET_TRANSLATIONS[lang];

      if (dict.metaTitle) {
        document.title = dict.metaTitle;
      }

      document.querySelectorAll('[data-i18n]').forEach(el => {
        const key = el.getAttribute('data-i18n');
        const translation = getNestedTranslation(dict, key);
        if (translation !== null && translation !== undefined) {
          if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') {
            el.value = translation;
          } else {
            el.innerHTML = translation;
          }
        }
      });

      document.querySelectorAll('[data-i18n-placeholder]').forEach(el => {
        const key = el.getAttribute('data-i18n-placeholder');
        const translation = getNestedTranslation(dict, key);
        if (translation !== null && translation !== undefined) {
          el.setAttribute('placeholder', translation);
        }
      });

      document.querySelectorAll('[data-i18n-title]').forEach(el => {
        const key = el.getAttribute('data-i18n-title');
        const translation = getNestedTranslation(dict, key);
        if (translation !== null && translation !== undefined) {
          el.setAttribute('title', translation);
        }
      });

      document.querySelectorAll('[data-i18n-aria]').forEach(el => {
        const translation = getNestedTranslation(dict, el.dataset.i18nAria);
        if (translation) el.setAttribute('aria-label', translation);
      });
    }

    document.querySelectorAll('.lang-switcher-pill').forEach(pill => {
      pill.querySelectorAll('.lang-pill-btn').forEach(btn => {
        const btnLang = btn.getAttribute('data-lang');
        const active = btnLang === lang;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-pressed', active ? 'true' : 'false');
      });
    });

    if (typeof window.renderHajezNetDynamic === 'function') {
      window.renderHajezNetDynamic(lang);
    }

    window.dispatchEvent(new CustomEvent('hajeznet:langchange', { detail: { lang } }));
  }

  window.getCurrentLanguage = getCurrentLanguage;
  window.setLanguage = setLanguage;

  const initialLang = getCurrentLanguage();
  document.documentElement.lang = initialLang;
  document.documentElement.dir = initialLang === 'ar' ? 'rtl' : 'ltr';

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => setLanguage(initialLang));
  } else {
    setLanguage(initialLang);
  }
})();

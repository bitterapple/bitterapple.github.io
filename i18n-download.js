(() => {
  'use strict';
  const node = document.getElementById('download-locales');
  if (!node) return;
  const table = JSON.parse(node.textContent);
  const explicit = new URL(location.href).searchParams.get('lang');
  let lang = Object.prototype.hasOwnProperty.call(table, explicit) ? explicit : null;
  try {
    const ref = new URL(document.referrer);
    if (!lang && ref.origin === location.origin) {
      const first = ref.pathname.split('/')[1];
      lang = Object.prototype.hasOwnProperty.call(table, first) ? first : 'en';
    }
  } catch (_) {}
  if (!lang) {
    try { lang = sessionStorage.getItem('bitterapple.site.language.v1'); } catch (_) {}
    if (!lang) { try { lang = localStorage.getItem('bitterapple.site.language.v1'); } catch (_) {} }
  }
  if (!Object.prototype.hasOwnProperty.call(table, lang)) {
    for (const raw of (navigator.languages || [navigator.language])) {
      const tag = String(raw).toLowerCase();
      const primary = tag.split('-')[0];
      const code = primary === 'zh' ? (/(?:^|-)(hant|tw|hk|mo)(?:-|$)/.test(tag) ? 'zh-Hant' : 'zh-Hans') : primary;
      if (Object.prototype.hasOwnProperty.call(table, code)) { lang = code; break; }
    }
  }
  if (!Object.prototype.hasOwnProperty.call(table, lang)) lang = 'en';
  const t = table[lang];
  document.documentElement.lang = lang;
  const compatibilityNode = document.getElementById('download-compatibility-locales');
  const compatibilityNotice = document.getElementById('download-compatibility-notice');
  if (compatibilityNode && compatibilityNotice) {
    const notices = JSON.parse(compatibilityNode.textContent);
    compatibilityNotice.textContent = notices[lang] || notices.en;
  }
  const back = document.getElementById('download-back-link');
  if (back && lang !== 'en') {
    const target = new URL(back.href);
    if (target.origin === location.origin && target.pathname === '/') {
      target.pathname = '/' + lang + '/';
      back.href = target.href;
    }
  }
  document.querySelectorAll('[data-download-text]').forEach(el => {
    const value = t[el.dataset.downloadText];
    if (typeof value === 'string') el.textContent = value;
  });
})();

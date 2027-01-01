/* Shared catalogue motion and progressive-enhancement image viewer. */
(function () {
  'use strict';
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
  if ('IntersectionObserver' in window && !reduced.matches && !location.hash) {
    // Keep initial text stable; only the main product visual enters on load.
    // Individual headings and media avoid animating an entire long manual.
    const targets = document.querySelectorAll(
      '.catalogueFeatureFigure, .showcaseProduct, .productGroup, .catalogueSection .sectionIntro, ' +
      '.supportDocument main .section > h2, .supportDocument main .section > figure, ' +
      '.supportDocument main .pluginHeroMedia > figure, .appLandingHero > figure, ' +
      '.appFeatureGrid > article, .appSteps > li, .pocketPhones > figure, .pocketFeatureList > article'
    );
    const observer = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        if (!entry.isIntersecting) return;
        observer.unobserve(entry.target);
        if (!reduced.matches && !entry.target.contains(document.activeElement)) {
          entry.target.classList.add('motion-enter');
        }
      });
    }, { threshold: 0 });
    targets.forEach(target => {
      if (target.closest('details')) return;
      const rect = target.getBoundingClientRect();
      if (rect.top >= window.innerHeight) observer.observe(target);
      else if (rect.bottom > 0 && target.matches('.catalogueFeatureFigure, .pluginHeroMedia > figure:first-child, .appLandingHero > figure')) {
        target.classList.add('motion-enter');
      }
    });
  }

  if (!window.HTMLDialogElement || typeof HTMLDialogElement.prototype.showModal !== 'function') return;
  const labels = {
    en: ['Open original', 'Close'], ja: ['元の画像を開く', '閉じる'],
    de: ['Original öffnen', 'Schließen'], fr: ['Ouvrir l’original', 'Fermer'],
    es: ['Abrir original', 'Cerrar'], pt: ['Abrir original', 'Fechar'],
    ko: ['원본 열기', '닫기'], ru: ['Открыть оригинал', 'Закрыть'],
    'zh-Hans': ['打开原图', '关闭'], 'zh-Hant': ['開啟原圖', '關閉']
  };
  const copy = labels[document.documentElement.lang] || labels.en;
  const links = [...document.querySelectorAll('.supportDocument main a[href]')].filter(link => {
    if (!link.querySelector('img') || link.hasAttribute('download')) return false;
    try {
      const url = new URL(link.href, location.href);
      return url.origin === location.origin && /\.(?:png|jpe?g|webp|svg|gif|avif)$/i.test(url.pathname);
    } catch (_) { return false; }
  });
  if (!links.length) return;

  const viewer = document.createElement('dialog');
  viewer.className = 'imageViewer';
  const frame = document.createElement('div');
  frame.className = 'imageViewerFrame';
  const controls = document.createElement('div');
  controls.className = 'imageViewerControls';
  const original = document.createElement('a');
  original.className = 'btn';
  original.target = '_blank';
  original.rel = 'noopener';
  original.textContent = copy[0];
  const close = document.createElement('button');
  close.type = 'button';
  close.className = 'btn';
  close.textContent = copy[1];
  close.autofocus = true;
  const image = document.createElement('img');
  image.className = 'imageViewerImage';
  controls.append(original, close);
  frame.append(controls, image);
  viewer.append(frame);
  document.body.append(viewer);
  let sourceLink = null;
  close.addEventListener('click', () => viewer.close());
  viewer.addEventListener('click', event => {
    if (event.target === viewer) viewer.close();
  });
  viewer.addEventListener('close', () => {
    image.removeAttribute('src');
    if (sourceLink && sourceLink.isConnected) sourceLink.focus({ preventScroll: true });
    sourceLink = null;
  });
  links.forEach(link => {
    link.dataset.imagePreview = '';
    link.setAttribute('aria-haspopup', 'dialog');
    link.addEventListener('click', event => {
      // Preserve normal browser behavior for modified clicks and new tabs.
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey ||
          event.altKey || event.shiftKey || viewer.open) return;
      const thumbnail = link.querySelector('img');
      image.alt = thumbnail.alt;
      viewer.setAttribute('aria-label', thumbnail.alt || copy[0]);
      original.href = link.href;
      image.src = link.href;
      try { viewer.showModal(); } catch (_) { image.removeAttribute('src'); return; }
      sourceLink = link;
      event.preventDefault();
    });
  });
})();

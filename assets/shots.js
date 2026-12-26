// スクショのリンクは dialog が使えるときだけ、横にめくれる拡大表示に切り替える。
(() => {
  const viewer = document.querySelector('.shot-viewer');
  if (!viewer || !viewer.showModal) return;

  const links = [...document.querySelectorAll('.shot a')];
  const stage = viewer.querySelector('.shot-stage');
  const position = viewer.querySelector('#shot-position');
  const prev = viewer.querySelector('.shot-prev');
  const next = viewer.querySelector('.shot-next');
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  let slides = [];
  let index = 0, opener, moving;
  let closing = false;

  // 同じ大きさのまま軽い形式で取る(JPEG 約310KB → WebP 約60KB)。読めなければ元の画像。
  const larges = links.map(() => null);
  function load(i) {
    if (!links[i] || larges[i]) return;
    const large = larges[i] = new Image();
    large.className = 'shot-large';
    large.alt = '';
    large.decoding = 'async';
    large.onload = () => large.classList.add('is-ready');
    large.onerror = () => { large.onerror = null; large.src = links[i].href; };
    large.src = links[i].href.replace(/bb\.(?:jpe?g|png)$/, 'bb.webp');
  }

  // いまの1枚と両隣を先に、開いたあとは残りも順に読んでおく。
  function loadAround(i) {
    [i, i + 1, i - 1].forEach(load);
  }

  function ratio(i) {
    const thumb = links[i].querySelector('img');
    if (thumb.naturalWidth) return thumb.naturalWidth / thumb.naturalHeight;
    const size = links[i].href.match(/(\d+)x(\d+)bb\.\w+$/);
    return size ? size[1] / size[2] : 0.46;
  }

  function build() {
    slides = links.map((link, i) => {
      const slide = document.createElement('div');
      const thumb = link.querySelector('img');
      const preview = new Image();
      slide.className = 'shot-slide';
      preview.alt = thumb.alt;
      const source = thumb.currentSrc || thumb.src;
      if (source !== thumb.src) {
        preview.onerror = () => { preview.onerror = null; preview.src = thumb.src; };
      }
      preview.src = source;
      load(i === index ? i : -1);
      slide.append(preview);
      return slide;
    });
    stage.replaceChildren(...slides);
  }

  function attach() {
    slides.forEach((slide, i) => {
      if (larges[i] && larges[i].parentNode !== slide) slide.append(larges[i]);
    });
  }

  function layout() {
    const height = stage.clientHeight;
    // 狭い画面でも、隣の端が見えるだけの幅を残す。
    const width = Math.max(stage.clientWidth - 56, 120);
    slides.forEach((slide, i) => {
      const r = ratio(i);
      const w = Math.min(height * r, width);
      slide.style.width = w + 'px';
      slide.style.height = w / r + 'px';
    });
    const edge = slide => (stage.clientWidth - parseFloat(slide.style.width)) / 2 + 'px';
    slides[0].style.marginLeft = edge(slides[0]);
    slides[slides.length - 1].style.marginRight = edge(slides[slides.length - 1]);
  }

  function update() {
    position.textContent = (index + 1) + ' / ' + links.length;
    const focused = document.activeElement;
    prev.setAttribute('aria-disabled', index === 0);
    next.setAttribute('aria-disabled', index === links.length - 1);
    if ((focused === prev && index === 0) || (focused === next && index === links.length - 1)) {
      const other = focused === prev ? next : prev;
      (links.length === 1 ? viewer.querySelector('.shot-close') : other).focus();
    }
    viewer.style.setProperty('--shot-half', parseFloat(slides[index].style.width) / 2 + 'px');
    slides.forEach((slide, i) => slide.setAttribute('aria-hidden', i !== index));
    loadAround(index);
    attach();
  }

  function show(i, smooth) {
    if (!slides[i]) return;
    index = i;
    const slide = slides[i];
    clearTimeout(moving);
    moving = setTimeout(() => { moving = 0; }, smooth ? 600 : 80);
    stage.scrollTo({
      left: slide.offsetLeft - (stage.clientWidth - slide.offsetWidth) / 2,
      behavior: smooth && !calm.matches ? 'smooth' : 'instant'
    });
    update();
  }

  // 指でめくったときは、中央に来た1枚を今の1枚にする。
  stage.addEventListener('scroll', () => {
    if (moving || !slides.length) return;
    const middle = stage.scrollLeft + stage.clientWidth / 2;
    let best = 0;
    slides.forEach((slide, i) => {
      const gap = s => Math.abs(s.offsetLeft + s.offsetWidth / 2 - middle);
      if (gap(slide) < gap(slides[best])) best = i;
    });
    if (best !== index) { index = best; update(); }
  }, { passive: true });
  ['touchstart', 'wheel'].forEach(type => stage.addEventListener(type, () => {
    clearTimeout(moving);
    moving = 0;
  }, { passive: true }));

  function open(i) {
    opener = links[i];
    index = i;
    document.documentElement.classList.add('shots-open');
    viewer.showModal();
    build();
    layout();
    show(i);
    if (navigator.connection && navigator.connection.saveData) return;
    const rest = () => { if (viewer.open) { links.forEach((_, n) => load(n)); attach(); } };
    if (larges[i].complete) rest();
    else larges[i].addEventListener('load', rest, { once: true });
  }

  links.forEach((link, i) => {
    link.setAttribute('aria-haspopup', 'dialog');
    // 押す直前から読み始める。
    ['pointerenter', 'pointerdown'].forEach(type => link.addEventListener(type, () => load(i), { passive: true }));
    link.addEventListener('click', event => {
      if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      history.pushState({ shot: i }, '');
      event.preventDefault();
      open(i);
    });
    link.addEventListener('keydown', event => {
      if (event.key === ' ') {
        event.preventDefault();
        if (!event.repeat) link.click();
      }
    });
  });

  // 何枚めくっても履歴は一つ。閉じる操作も「戻る」と同じ経路に揃える。
  function close() {
    if (closing) return;
    closing = true;
    history.back();
  }

  window.addEventListener('popstate', event => {
    closing = false;
    if (viewer.open) {
      viewer.close();
      stage.replaceChildren();
      slides = [];
      document.documentElement.classList.remove('shots-open');
      opener.focus({ preventScroll: true });
    } else if (links[event.state?.shot]) {
      open(event.state.shot);
    }
  });
  window.addEventListener('resize', () => {
    if (!viewer.open) return;
    layout();
    show(index);
  });
  viewer.addEventListener('cancel', event => {
    event.preventDefault();
    close();
  });
  viewer.querySelector('.shot-close').addEventListener('click', close);
  prev.addEventListener('click', () => show(index - 1, true));
  next.addEventListener('click', () => show(index + 1, true));
  viewer.addEventListener('keydown', event => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    show(index + (event.key === 'ArrowLeft' ? -1 : 1), true);
  });

  // 隣の画像を押せばそこへ。今の画像は左右の端3割で前後へ。画像の外は閉じる。
  viewer.addEventListener('click', event => {
    if (event.target.closest('button')) return;
    const slide = event.target.closest('.shot-slide');
    if (!slide) {
      if (event.target === viewer || event.target === stage) close();
      return;
    }
    const i = slides.indexOf(slide);
    if (i !== index) return show(i, true);
    const box = slide.getBoundingClientRect();
    const x = (event.clientX - box.left) / box.width;
    if (x < 0.3) show(index - 1, true);
    else if (x > 0.7) show(index + 1, true);
  });
})();

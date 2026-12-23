// スクショのリンクは dialog が使えるときだけ拡大表示に切り替える。
(() => {
  const viewer = document.querySelector('.shot-viewer');
  if (!viewer || !viewer.showModal) return;

  const links = document.querySelectorAll('.shot a');
  const stage = viewer.querySelector('.shot-stage');
  const position = viewer.querySelector('#shot-position');
  const prev = viewer.querySelector('.shot-prev');
  const next = viewer.querySelector('.shot-next');
  let index, opener;
  let closing = false;

  function show(i) {
    if (!links[i]) return;
    index = i;
    position.textContent = (i + 1) + ' / ' + links.length;
    prev.setAttribute('aria-disabled', i === 0);
    next.setAttribute('aria-disabled', i === links.length - 1);

    const thumb = links[i].querySelector('img');
    const preview = new Image();
    preview.alt = thumb.alt;
    preview.src = thumb.src;
    stage.replaceChildren(preview);
    if (links[i].href === thumb.src) return;

    // 成功時だけ差し替える。先にめくった場合は古い preview は既に外れている。
    const large = new Image();
    large.alt = thumb.alt;
    large.onload = () => preview.replaceWith(large);
    large.src = links[i].href;
  }

  function open(i) {
    opener = links[i];
    show(i);
    document.documentElement.classList.add('shots-open');
    viewer.showModal();
  }

  links.forEach((link, i) => {
    link.setAttribute('aria-haspopup', 'dialog');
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
      document.documentElement.classList.remove('shots-open');
      opener.focus({ preventScroll: true });
    } else if (links[event.state?.shot]) {
      open(event.state.shot);
    }
  });
  viewer.addEventListener('cancel', event => {
    event.preventDefault();
    close();
  });
  viewer.querySelector('.shot-close').addEventListener('click', close);
  prev.addEventListener('click', () => show(index - 1));
  next.addEventListener('click', () => show(index + 1));
  viewer.addEventListener('keydown', event => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    show(index + (event.key === 'ArrowLeft' ? -1 : 1));
  });

  let start;
  viewer.addEventListener('touchstart', event => {
    start = event.touches.length === 1 ? event.touches[0] : null;
  }, { passive: true });
  viewer.addEventListener('touchend', event => {
    if (!start) return;
    const end = event.changedTouches[0];
    const dx = end.clientX - start.clientX;
    const dy = end.clientY - start.clientY;
    start = null;
    if (Math.abs(dx) < 40 || Math.abs(dx) <= Math.abs(dy)) return;
    event.preventDefault();
    show(index + (dx > 0 ? -1 : 1));
  });

  viewer.addEventListener('click', event => {
    if (event.target.closest('button')) return;
    const img = stage.firstElementChild;
    // object-fit: contain の余白も、画像の外側として扱う。
    const box = img.getBoundingClientRect();
    const scale = Math.min(box.width / img.naturalWidth, box.height / img.naturalHeight);
    const x = event.clientX - box.left - box.width / 2;
    const y = event.clientY - box.top - box.height / 2;
    if (Math.abs(x) <= img.naturalWidth * scale / 2 && Math.abs(y) <= img.naturalHeight * scale / 2) return;
    close();
  });
})();

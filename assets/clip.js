// Keep both files off the network until the clip enters the viewport.
for (const clip of document.querySelectorAll('video.clip[data-src]')) {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let visible = false;
  let resume = false;

  function update() {
    if (visible && !clip.poster) {
      // A lazy video without a source can also defer its reduced-motion poster.
      clip.removeAttribute('loading');
      clip.poster = clip.dataset.poster;
    }
    if (reduced.matches) {
      clip.controls = false;
      if (clip.hasAttribute('src')) {
        clip.removeAttribute('src');
        clip.load(); // Stop playback and restore the poster.
      }
      return;
    }
    if (!visible) {
      resume = !clip.paused; // Respect a pause made with the native controls.
      clip.pause();
      return;
    }
    if (!clip.hasAttribute('src')) {
      clip.muted = true;
      clip.controls = true;
      clip.src = clip.dataset.src;
      resume = true;
    }
    if (resume) clip.play().catch(() => {}); // Controls remain if autoplay is blocked.
  }

  const observer = new IntersectionObserver(entries => {
    visible = entries[entries.length - 1].isIntersecting;
    update();
  });
  observer.observe(clip);
  reduced.addEventListener('change', update);
}

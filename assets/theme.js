// head で画像の解析前に登録。WebP が取得・復号できなければ元の img に一度だけ戻す。
document.addEventListener('error', event => {
  const img = event.target;
  if (img instanceof HTMLImageElement && img.matches('picture.small-picture > img')) {
    img.parentElement.querySelector('source[type="image/webp"]')?.remove();
  }
}, true);

// 表示の明るさ: 既定は明るい表示。ヘッダーのボタンで暗い表示を選べる(選んだものはこの端末にだけ保存)。
(function () {
  var KEY = 'zec-theme';
  var root = document.documentElement;
  try { if (localStorage.getItem(KEY) === 'dark') root.setAttribute('data-theme', 'dark'); } catch (e) {}
  function isDark() { return root.getAttribute('data-theme') === 'dark'; }
  document.addEventListener('DOMContentLoaded', function () {
    var nav = document.querySelector('header nav');
    if (!nav) return;
    var ja = (root.lang || '').indexOf('ja') === 0;
    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'theme-toggle';
    function sync() {
      var dark = isDark();
      button.textContent = dark ? '☀︎' : '☾︎';
      button.setAttribute('aria-pressed', dark ? 'true' : 'false');
      var label = dark ? nav.dataset.light : nav.dataset.dark;
      button.setAttribute('aria-label', label || (ja ? (dark ? '明るい表示にする' : '暗い表示にする') : (dark ? 'Use light mode' : 'Use dark mode')));
      button.title = button.getAttribute('aria-label');
    }
    button.addEventListener('click', function () {
      var dark = !isDark();
      if (dark) root.setAttribute('data-theme', 'dark'); else root.removeAttribute('data-theme');
      try { localStorage.setItem(KEY, dark ? 'dark' : 'light'); } catch (e) {}
      sync();
    });
    sync();
    nav.appendChild(button);
  });
})();

(() => {
  const filters = document.querySelector('.shoe-filters');
  const size = filters.querySelector('#shoe-size');
  const width = filters.querySelector('#shoe-width');
  const count = filters.querySelector('.shoe-count');
  const showRange = filters.querySelector('input');
  const table = document.querySelector('#shoes');
  const formal = document.querySelector('#formal');
  const formalLink = document.querySelector('a[href="#formal"]');
  const vans = document.querySelector('#vans');
  const groups = Array.from(document.querySelectorAll('#choose tbody'), body => ({
    body,
    items: Array.from(body.rows, row => ({
      row,
      brand: row.querySelector('.brand').textContent,
      sizes: row.dataset.sizes.split(' '),
      width: row.querySelector('.width').textContent
    }))
  }));

  const items = groups.flatMap(group => group.items);
  const sizes = new Set(items.flatMap(item => item.sizes));
  for (const cm of [...sizes].sort((a, b) => a - b)) {
    size.add(new Option(cm + 'cm', cm));
  }
  for (const label of new Set(items.map(item => item.width))) {
    width.add(new Option(label, label));
  }

  // サイズを選ぶまでは、本文にある全サイズをそのまま表示する。
  for (const item of items) {
    item.selected = document.createElement('span');
    item.selected.className = 'selected-size';
    item.row.cells[2].prepend(item.selected);
  }

  function updateRanges() {
    document.querySelector('#choose').classList.toggle('selected-only', !!size.value && !showRange.checked);
  }

  function filterShoes() {
    let found = 0;
    let hasVans = false;
    for (const {body, items} of groups) {
      // 同じ幅の中で、条件に合う品番を各ブランドから一つずつ並べる。
      const rounds = [];
      const totals = new Map();
      for (const item of items) {
        item.row.hidden = (size.value !== '' && !item.sizes.includes(size.value)) ||
          (width.value !== '' && item.width !== width.value);
        if (item.row.hidden) continue;
        item.selected.textContent = size.value ? size.value + 'cm' : '';
        const round = totals.get(item.brand) || 0;
        totals.set(item.brand, round + 1);
        if (!rounds[round]) rounds[round] = [];
        rounds[round].push(item.row);
        found++;
        if (item.brand === 'VANS') hasVans = true;
      }
      body.hidden = !rounds.length;
      body.append(...rounds.flat());
    }
    table.hidden = !table.querySelector('tbody:not([hidden])');
    formal.hidden = !formal.querySelector('tbody:not([hidden])');
    formalLink.hidden = formal.hidden;
    vans.hidden = !hasVans;
    count.textContent = found ? found + '件の靴' :
      '該当する靴がありません。幅を「すべて」に戻すと、同じサイズの靴を探せます。';
    updateRanges();
    showRange.parentElement.hidden = !found || !size.value;
  }

  size.addEventListener('change', filterShoes);
  width.addEventListener('change', filterShoes);
  showRange.addEventListener('change', updateRanges);
  filters.querySelector('button').addEventListener('click', () => {
    size.value = width.value = '';
    showRange.checked = false;
    filterShoes();
  });
  filterShoes();
  filters.hidden = false;
})();

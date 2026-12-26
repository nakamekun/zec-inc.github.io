// The printed length column is the source for both ranges and single measurements.
(() => {
  const picker = document.querySelector(".length-picker");
  const select = picker.querySelector("select");
  const output = picker.querySelector("output");
  const ja = document.documentElement.lang === "ja";
  const rows = Array.from(document.querySelectorAll(".size-chart.compare tbody tr"));
  const byLength = new Map();
  for (const row of rows) {
    const [start, end = start] = row.cells[1].textContent.split("–").map(Number);
    for (let mm = start; mm <= end; mm++) {
      if (!byLength.has(mm)) byLength.set(mm, new Set());
      byLength.get(mm).add(row);
    }
  }
  for (const mm of [...byLength.keys()].sort((a, b) => a - b)) {
    const cm = (mm / 10).toFixed(1);
    select.add(new Option(ja ? `${cm}cm（${mm}mm）` : `${cm} cm (${mm} mm)`, mm, mm === 250, mm === 250));
  }

  function filter() {
    const matches = byLength.get(Number(select.value));
    for (const row of rows) row.hidden = matches ? !matches.has(row) : false;
    const count = matches ? matches.size : rows.length;
    output.textContent = ja ? `${count}件` : `${count} ${count === 1 ? "match" : "matches"}`;
  }

  select.addEventListener("change", filter);
  window.addEventListener("pageshow", filter);
  filter();
  picker.hidden = false;
})();

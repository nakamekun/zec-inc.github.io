// Use the printed JP values, keeping every row when a label appears twice.
(() => {
  const select = document.querySelector("#jp");
  const picker = select.closest(".length-picker");
  const output = picker.querySelector("output");
  const rows = Array.from(document.querySelectorAll(".size-chart tbody tr"));
  const labels = new Set(rows.map(row => row.cells[0].textContent));
  for (const label of labels) {
    const initial = label === "24.5";
    select.add(new Option(label + " cm", label, initial, initial));
  }

  function filter() {
    let count = 0;
    for (const row of rows) {
      row.hidden = select.value !== "" && row.cells[0].textContent !== select.value;
      if (!row.hidden) count++;
    }
    output.textContent = count === 1 ? "1 match" : count + " matches";
  }

  select.addEventListener("change", filter);
  window.addEventListener("pageshow", filter);
  filter();
  picker.hidden = false;
})();

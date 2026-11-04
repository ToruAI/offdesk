// Run in the browser console on a generated offline view.
// Tests every graph neighborhood, label bounds and click navigation.
(() => {
  const select = document.querySelector('#graph-focus');
  const svg = document.querySelector('#model-graph');
  const data = JSON.parse(document.querySelector('#model-data').textContent);
  const failures = [];
  const initial = select.value;
  let checked = 0;
  const intersect = (a, b) => a.x < b.x + b.width && a.x + a.width > b.x && a.y < b.y + b.height && a.y + a.height > b.y;
  for (const option of select.options) {
    select.value = option.value;
    select.dispatchEvent(new Event('change'));
    const expected = new Set([option.value]);
    const pairs = new Set();
    for (const e of data.edges) {
      if (e.source === option.value || e.target === option.value) {
        expected.add(e.source); expected.add(e.target);
        pairs.add(`${e.source}|${e.target}`);
      }
    }
    const actual = new Set([...svg.querySelectorAll('[data-node]')].map(n => n.dataset.node));
    if ([...expected].some(id => !actual.has(id)) || expected.size !== actual.size) failures.push(['neighbors', option.value]);
    const drawn = new Set([...svg.querySelectorAll('path[data-from]')].map(p => `${p.dataset.from}|${p.dataset.to}`));
    if ([...pairs].some(p => !drawn.has(p)) || pairs.size !== drawn.size) failures.push(['edges', option.value]);
    for (const node of svg.querySelectorAll('[data-node]')) {
      const rect = node.querySelector('rect').getBBox();
      const texts = [...node.querySelectorAll('text')];
      for (const [i, text] of texts.entries()) {
        const b = text.getBBox();
        if (b.x < rect.x || b.x + b.width > rect.x + rect.width || b.y < rect.y || b.y + b.height > rect.y + rect.height) failures.push(['outside-node', option.value, node.dataset.node, text.textContent]);
        for (const other of texts.slice(i + 1)) if (intersect(b, other.getBBox())) failures.push(['overlap', option.value, text.textContent]);
      }
    }
    const neighbor = [...svg.querySelectorAll('[data-node]')].find(n => n.dataset.node !== option.value);
    if (neighbor) {
      const id = neighbor.dataset.node;
      neighbor.dispatchEvent(new MouseEvent('click'));
      if (select.value !== id) failures.push(['click', id]);
    }
    checked++;
  }
  select.value = initial; select.dispatchEvent(new Event('change'));
  const ids = [...document.querySelectorAll('[id]')].map(el => el.id);
  if (ids.length !== new Set(ids).size) failures.push(['duplicate-id']);
  for (const a of document.querySelectorAll('a[href^="#"]')) if (!document.getElementById(a.getAttribute('href').slice(1))) failures.push(['broken-target', a.getAttribute('href')]);
  return {checked, failures};
})();

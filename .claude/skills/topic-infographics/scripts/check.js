() => [...document.querySelectorAll('.page')].map(page => {
  const problems = [], notes = [], add = (l, t) => { if (l.length < 8 && !l.includes(t)) l.push(t); };
  const say = e => '"' + (e.textContent || e.tagName).trim().replace(/\s+/g, ' ').slice(0, 38) + '"';
  const foot = page.querySelector('footer').getBoundingClientRect().top, P = page.getBoundingClientRect();
  const main = page.querySelector('main'), seen = new Set();
  // where words really are, not where their boxes are
  const textBox = e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); };
  const leaves = [...main.querySelectorAll('*')].filter(e => !e.closest('svg') && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()));
  leaves.forEach(e => {
    const t = textBox(e), size = parseFloat(getComputedStyle(e).fontSize);
    if (t.bottom > foot - 2) add(problems, 'runs into the footer: ' + say(e));
    if (t.right > P.right - 8 || t.left < P.left + 8) add(problems, 'runs off the side: ' + say(e));
    const c = e.closest('.card, td, th, .bar, .note, .drum, .hook, .say, .pgrid>div');
    if (c) { const b = c.getBoundingClientRect(); if (t.bottom > b.bottom + 1 || t.right > b.right + 1 || t.top < b.top - 1) add(problems, 'spills out of its box: ' + say(e)); }
    if (size < 12.5) add(problems, `too small to read (${size}px): ` + say(e));
  });
  page.querySelectorAll('svg text').forEach(e => { const k = e.getScreenCTM().a || 1, s = parseFloat(getComputedStyle(e).fontSize) * Math.hypot(e.getScreenCTM().a, e.getScreenCTM().b);
    if (s < 12.5) add(problems, `diagram text too small (${s.toFixed(0)}px): ` + say(e)); });
  // sibling blocks on top of each other
  const kids = [...main.children].filter(e => e.getBoundingClientRect().height);
  kids.forEach((a, i) => kids.slice(i + 1).forEach(b => { const x = a.getBoundingClientRect(), y = b.getBoundingClientRect();
    if (Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 3 && Math.min(x.right, y.right) - Math.max(x.left, y.left) > 3) add(problems, 'blocks overlap: ' + say(a) + ' and ' + say(b)); }));
  // a block whose content is taller than the block itself slides under the next one
  kids.forEach(k => k.querySelectorAll('.card, .shape, table').forEach(e => { const x = e.getBoundingClientRect(), y = k.getBoundingClientRect();
    if (x.bottom > y.bottom + 2) add(problems, 'too tall for its row, covers the next block: ' + say(e)); }));
  const top = e => { while (e.parentElement !== main) e = e.parentElement; return e; };
  const T = leaves.filter(e => !e.querySelector('*') || e.matches('li,p,td,th')).map(e => [e, textBox(e), top(e)]);
  T.forEach(([a, x, p], i) => T.slice(i + 1).forEach(([b, y, q]) => { if (p === q || a.contains(b)) return;
    if (Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 3 && Math.min(x.right, y.right) - Math.max(x.left, y.left) > 3) add(problems, 'words on top of words: ' + say(a) + ' and ' + say(b)); }));
  page.querySelectorAll('.shape').forEach(s => {
    const S = s.getBoundingClientRect(), L = [...s.querySelectorAll('.lab')].filter(l => l.textContent.trim());
    const holder = s.closest('.card'); if (holder) { const h = holder.getBoundingClientRect(); if (S.bottom > h.bottom + 1 || S.right > h.right + 1) add(problems, 'diagram is bigger than its box; lower w or h'); }
    if (S.bottom > foot) add(problems, 'diagram runs into the footer; lower h');
    L.forEach((a, i) => { const x = textBox(a); if (x.left < S.left - 3 || x.right > S.right + 3 || x.top < S.top - 3 || x.bottom > S.bottom + 3) add(problems, 'diagram label leaves the picture: ' + say(a));
      L.slice(i + 1).forEach(b => { const y = textBox(b); if (Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 2 && Math.min(x.right, y.right) - Math.max(x.left, y.left) > 2) add(problems, 'diagram labels overlap: ' + say(a) + ' and ' + say(b)); }); });
  });
  leaves.forEach(e => { const t = textBox(e), m = main.getBoundingClientRect(); if (t.height && t.bottom < m.top - 2) add(problems, 'has jumped above the page body: ' + say(e)); });
  const h1 = page.querySelector('h1'), hr = document.createRange(); hr.selectNodeContents(h1); const lines = new Set([...hr.getClientRects()].map(r => Math.round(r.top / 12))).size;
  if (lines > 1) add(notes, `title takes ${lines} lines; shorten it unless you meant that`);
  page.querySelectorAll('.card').forEach(c => { if (c.querySelector('.card,.write,.scale')) return;
    const pic = c.querySelector('.shape,svg.venn,.tracker,.ptable');
    if (pic) {
      const room = c.getBoundingClientRect().bottom - Math.max(...[...c.children].map(e => e.getBoundingClientRect().bottom));
      if (room > 60) add(notes, `empty space (${Math.round(room)}px) under the picture; make its h bigger` + ': ' + say(c));
      return;
    } const b = c.getBoundingClientRect(), t = textBox(c), gap = b.bottom - t.bottom;
    if (gap > 70 && gap / b.height > .34) add(notes, `empty space (${Math.round(gap)}px) under ${say(c)}`); });
  page.querySelectorAll('.nb>div').forEach((c, i) => { const k = [...c.children].map(e => e.getBoundingClientRect()), g = k.slice(1).map((x, j) => x.top - k[j].bottom);
    if (Math.min(...g) < 5) add(problems, `column ${i + 1} is too full; cut a line or a section`); if (Math.max(...g) > 34) add(notes, `column ${i + 1} is loose (${Math.round(Math.max(...g))}px gaps); add a section or enlarge a drawing`); });
  const last = kids.length ? Math.max(...kids.map(k => k.getBoundingClientRect().bottom)) : P.top;
  if (foot - last > 60) add(notes, `${Math.round(foot - last)}px empty above the footer; put class "fill" on the main block or add content`);
  [...main.children].forEach(e => { const b = e.getBoundingClientRect().bottom; if (b > foot - 4) add(problems, `box touches the footer (${Math.round(b - foot + 4)}px too low): ` + say(e)); });
  const words = main.innerText.trim().split(/\s+/).length;
  if (words > (page.querySelector('.months') ? 460 : page.querySelector('.nb') ? 420 : 380)) add(notes, 'over 380 words; cut or split into two pages');
  const form = page.querySelector('.write, .tracker, .scale, .months');
  if (words < (form ? 70 : 110)) add(notes, 'under 110 words; probably too thin, see references/depth.md');
  if (!page.querySelector('main svg, main .ptable, main .tracker, main .write, main .says, main .nums, main .story, main .months')) add(notes, 'no picture or icon on this page');
  return { words, problems, notes };
})

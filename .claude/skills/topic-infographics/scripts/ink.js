// Handwritten format. Turns dark fills pastel, puts highlighter on headings, then writes every word with a pen.
// The typed words stay in the page unseen, so the PDF can be searched and its links work.
(() => {
  const NS = 'http://www.w3.org/2000/svg', NAVY = 'rgb(27, 37, 96)';
  let rs = 11; const rnd = () => (rs = (rs * 16807) % 2147483647) / 2147483647, wob = a => (rnd() + rnd() - 1) * a, f = x => +(+x).toFixed(2);
  const el = (n, a = {}) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); return e; };
  const rgb = c => { const m = /^rgb/.test(c || '') && c.match(/[\d.]+/g); return m ? m.map(Number) : null; };
  const lum = v => .299 * v[0] + .587 * v[1] + .114 * v[2];
  const dark = c => { const v = rgb(c); return v && (v.length < 4 || v[3] > .5) && lum(v) < 165; };
  const pastel = c => { const [r, g, b] = rgb(c), hi = Math.max(r, g, b), d = hi - Math.min(r, g, b); if (d < 12) return '#E9EBF3';
    let h = hi === r ? ((g - b) / d) % 6 : hi === g ? (b - r) / d + 2 : (r - g) / d + 4; return `hsl(${Math.round(h * 60 + 360) % 360} 88% 89%)`; };

  function soften(page) {
    const svgs = [...page.querySelectorAll('main svg:not(.doo)')];
    page.querySelectorAll('main *').forEach(e => { if (!(e instanceof HTMLElement) || e.matches('.write')) return;
      const s = getComputedStyle(e); if (dark(s.backgroundColor)) { e.style.backgroundColor = e.matches('.hook,.bar') ? '#FFF6CF' : pastel(s.backgroundColor); e.dataset.soft = 1; } });
    svgs.forEach(v => { const pic = v.parentElement.matches('.shape') || v.matches('.venn');
      if (!pic) { const c = getComputedStyle(v).stroke; if (rgb(c) && lum(rgb(c)) > 200) v.setAttribute('stroke', NAVY); else v.style.color = getComputedStyle(v).color; return; }
      v.querySelectorAll('circle,rect,path,polygon,ellipse').forEach(e => { if (e.closest('defs,marker,svg svg') || e.matches('.keep')) return;
        const s = getComputedStyle(e), line = rgb(s.stroke), pale = line && lum(line) > 235; if (s.fill === 'none' || !rgb(s.fill)) return;
        const d = dark(s.fill); if (d) e.style.fill = pastel(s.fill);
        if (d || !line || pale) { if (!d && lum(rgb(s.fill)) > 250) return; e.style.stroke = NAVY; e.style.strokeWidth = 1.6; } }); });
    let i = 0; const C = ['y', 'k', 'g', 'b', 'v'];
    page.querySelectorAll('main h3').forEach(h => { if (h.querySelector('mark') || h.dataset.soft || h.closest('[data-soft]')) return;
      const c = C[i++ % 5]; [...h.childNodes].forEach(n => { if (n.nodeType === 3 && n.textContent.trim()) { const m = document.createElement('mark'); m.className = c; n.before(m); m.append(n); } }); });
  }

  const cache = {};
  const letter = c => { if (c in cache) return cache[c]; const g = PENS[c]; if (!g) return cache[c] = null; const p = el('path'), s = [];
    (g[1].match(/M[^M]*/g) || []).forEach(d => { p.setAttribute('d', d); const L = p.getTotalLength(), n = Math.max(2, Math.ceil(L / 42)), a = [];
      for (let i = 0; i <= n; i++) { const q = p.getPointAtLength(L * i / n); a.push([q.x, q.y]); } s.push(a); }); return cache[c] = { w: g[0], s }; };
  const smooth = a => { let d = 'M' + a[0].join(' '); if (a.length < 3) return d + 'L' + a[1].join(' ');
    for (let i = 1; i < a.length - 1; i++) { const e = i === a.length - 2 ? a[i + 1] : [(a[i][0] + a[i + 1][0]) / 2, (a[i][1] + a[i + 1][1]) / 2]; d += `Q${a[i].map(f).join(' ')} ${e.map(f).join(' ')}`; } return d; };

  function word(t, left, width, base, size, bold, col, to) {
    const g = [...t].map(letter); if (g.some(x => !x)) return false;
    const nat = g.reduce((a, x) => a + x.w, 0) || 1, k = size * .92 / 1000, kx = Math.min(k * 1.1, width / nat), tilt = wob(.01), lift = wob(size * .03);
    let x = left + Math.max(0, width - nat * kx) / 2, d = ''; const x0 = x;
    g.forEach(c => { const a = wob(.045), sx = kx * (1 + wob(.05)), sy = k * (1 + wob(.06)), dy = wob(size * .025), p1 = rnd() * 6, p2 = rnd() * 6, am = size * .01;   // no two letters alike
      c.s.forEach(st => d += smooth(st.map(([u, v], i) => { const px = u * sx + v * sx * a + Math.sin(i * .55 + p1) * am, py = -v * sy + Math.cos(i * .5 + p2) * am; return [f(x + px), f(base + lift + dy + py + (x - x0) * tilt)]; }))); x += c.w * kx; });
    to.append(el('path', { d, fill: 'none', stroke: col, 'stroke-width': f(Math.min(4.4, size * (bold ? .112 : .083)) * (1 + wob(.07))), 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
    return true;
  }

  function write(page) {
    const P = page.getBoundingClientRect(), svg = el('svg', { class: 'ink', width: P.width, height: P.height }), all = el('g', { transform: `translate(${-P.left} ${-P.top})` }); svg.append(all);
    const ctx = document.createElement('canvas').getContext('2d'), walk = document.createTreeWalker(page, NodeFilter.SHOW_TEXT), nodes = [], jobs = new Map(), turned = [];
    // tilted blocks: measure them straight, then tilt the ink the same way
    page.querySelectorAll('.sticky,.vsb').forEach(e => { const m = new DOMMatrix(getComputedStyle(e).transform), a = Math.atan2(m.b, m.a) * 180 / Math.PI; e.style.transform = `translate(${m.e}px,${m.f}px)`;
      const q = e.getBoundingClientRect(), g = el('g', { transform: `rotate(${a} ${q.left + q.width / 2} ${q.top + q.height / 2})` }); all.append(g); turned.push([e, g]); });
    while (walk.nextNode()) { const n = walk.currentNode; if (n.textContent.trim() && !n.parentElement.closest('.brandbar,footer,style,script')) nodes.push(n); }
    nodes.forEach(n => {
      const e = n.parentElement, s = getComputedStyle(e), st = e.closest('text'), raw = st ? s.fill : s.color, col = !rgb(raw) || lum(rgb(raw)) > 150 ? NAVY : raw, r = document.createRange(), T = n.textContent;
      ctx.font = `${s.fontWeight} 100px Pop`; const M = ctx.measureText('x'), A = M.fontBoundingBoxAscent / (M.fontBoundingBoxAscent + M.fontBoundingBoxDescent), up = s.textTransform === 'uppercase', bold = +s.fontWeight >= 600 || !!e.closest('h1');
      const m = st && e.getScreenCTM(), size = parseFloat(s.fontSize) * (m ? Math.hypot(m.a, m.b) : 1), turn = m && Math.abs(m.b) > .5, job = jobs.get(e) || { ok: true, ink: [], col, st }; jobs.set(e, job);
      const home = (turned.find(([t]) => t.contains(e)) || [0, all])[1], tmp = el('g');
      const put = (a, b) => { r.setStart(n, a); r.setEnd(n, b); const q = [...r.getClientRects()].filter(x => x.width > .2); if (!q.length) return;
        if (q.length > 1 && b - a > 1) { const y = i => { r.setStart(n, i); r.setEnd(n, i + 1); return r.getBoundingClientRect().top; }; let i = a; while (i < b) { let j = i + 1; const y0 = y(i); while (j < b && Math.abs(y(j) - y0) < 3) j++; if (j - i === b - a) break; put(i, j); i = j; } if (i > a) return; }
        const R = q[0], t = up ? T.slice(a, b).toUpperCase() : T.slice(a, b);
        if (turn) { const g = el('g', { transform: `translate(${R.left + R.width / 2} ${R.top + R.height / 2}) rotate(${m.b < 0 ? -90 : 90})` }); tmp.append(g); if (!word(t, -R.height / 2, R.height, R.width * (A - .5), size, bold, col, g)) job.ok = false; }
        else if (!word(t, R.left, R.width, R.top + R.height * A, size, bold, col, tmp)) job.ok = false; };
      for (const w of T.matchAll(/\S+/g)) put(w.index, w.index + w[0].length);
      job.ink.push([home, tmp]);
    });
    page.querySelectorAll('main ol>li').forEach(li => { const s = getComputedStyle(li); if (s.listStyleType !== 'decimal') return; const r = document.createRange(); r.selectNodeContents(li); const q = r.getClientRects()[0], z = parseFloat(s.fontSize);
      if (word([...li.parentElement.children].indexOf(li) + 1 + '.', q.left - z * 1.15, z, q.top + q.height * .68, z, false, NAVY, all)) li.style.listStyleType = 'none'; });
    // words the pen has no letters for (Hindi, Marathi) stay in the handwriting font
    jobs.forEach((j, e) => { if (j.ok) j.ink.forEach(([h, g]) => h.append(g)); e.style[j.st ? 'fill' : 'color'] = j.ok ? 'transparent' : j.col; });
    turned.forEach(([e]) => e.style.transform = ''); page.append(svg);
  }

  window.inked = Promise.all([...document.fonts].map(x => x.load().catch(() => 0))).then(() => { document.querySelectorAll('.page').forEach(p => { soften(p); write(p); }); return 1; });
})();

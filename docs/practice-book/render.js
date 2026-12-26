// node docs/practice-book/render.js [folder for page PNGs]
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1000, height: 1250 } });
  await p.goto('file://' + path.join(__dirname, 'samples.html'));
  await p.evaluate(() => document.fonts.ready);
  // Report anything that does not fit its page or box.
  console.log(await p.evaluate(() => [...document.querySelectorAll('.page')].map((s, i) => {
    const limit = s.getBoundingClientRect().bottom - 60, out = [];
    s.querySelectorAll('main *').forEach(e => {
      const r = e.getBoundingClientRect(), c = e.closest('.card');
      if (r.bottom > limit + 1) out.push('page: ' + e.tagName + ' ' + (e.textContent || '').slice(0, 30));
      if (c && c !== e && (r.bottom > c.getBoundingClientRect().bottom + 1 || r.right > c.getBoundingClientRect().right + 1)) out.push('card: ' + e.tagName + ' ' + (e.textContent || '').slice(0, 30));
    });
    return `${i + 1}: ${out.length ? out.slice(0, 5).join(' | ') : 'fits'}`;
  }).join('\n')));
  if (process.argv[2]) for (const [i, s] of (await p.$$('.page')).entries()) await s.screenshot({ path: path.join(process.argv[2], `p${i + 1}.png`) });
  await p.pdf({ path: path.join(__dirname, 'Practice-Book-Samples.pdf'), width: '1000px', height: '1250px', printBackground: true });
  await b.close();
})();

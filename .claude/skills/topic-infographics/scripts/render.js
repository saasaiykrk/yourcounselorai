const fs = require('fs'), path = require('path'), url = require('url');
const { chromium } = require('playwright');
(async () => {
  const [html, pdf, png, w, h] = process.argv.slice(2);
  const own = process.env.INFOGRAPHIC_BROWSER;
  const b = await chromium.launch().catch(e => { if (!own) throw e; return chromium.launch({ executablePath: own, args: ['--no-sandbox'] }); });
  const p = await b.newPage({ viewport: { width: +w, height: +h }, deviceScaleFactor: 2 });
  await p.goto(url.pathToFileURL(html).href);
  await p.evaluate(() => (window.inked || document.fonts.ready).then(() => 1));
  const res = await p.evaluate('(' + fs.readFileSync(path.join(__dirname, 'check.js'), 'utf8').trim() + ')()');
  let i = 0; for (const s of await p.$$('.page')) await s.screenshot({ path: `${png}-${String(++i).padStart(2, '0')}.png` });
  await p.pdf({ path: pdf, width: w + 'px', height: h + 'px', printBackground: true });
  await b.close(); process.stdout.write(JSON.stringify(res));
})().catch(e => { console.error(e.message); process.exit(1); });

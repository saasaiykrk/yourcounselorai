#!/usr/bin/env python3
"""Pages file -> checked PDF, PNGs and one self-contained HTML file, in two formats: Clean and Handwritten.

  build.py pages.html --out DIR [--brand yourcounselor|neutral|path.json] [--size 4x5|a4|letter|square]
           [--style both|clean|handwritten] [--book "Title in the footer"] [--name file-name] [--lang en] [--first 1]
Handwritten uses NAME-handwritten.html beside NAME.html when it exists, else it converts NAME.html.
  build.py --icons "money save"        find icon names by word
Exit code 1 = the layout check found problems (files are still written so you can look)."""
import argparse, base64, json, os, re, shutil, subprocess, sys, tempfile
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import shapes  # noqa: E402
from shapes import SHAPES  # noqa: E402
from doodles import DOODLES, doodle  # noqa: E402

SIZES = {"4x5": (1000, 1250), "a4": (1000, 1414), "letter": (1000, 1294), "square": (1000, 1000)}
FONTS = [("Pop", "Poppins-Regular", 400), ("Pop", "Poppins-SemiBold", 600), ("Pop", "Poppins-ExtraBold", 800),
         ("Fra", "Fraunces-Bold", 400), ("Deva", "NotoSerifDevanagari-Bold", 400)]
HAND = [("Pop", "Kalam-Regular", 400), ("Pop", "Kalam-Bold", 600), ("Pop", "Kalam-Bold", 800), ("Fra", "Kalam-Bold", 400), ("Deva", "Kalam-Bold", 400),
        ("Brand", "Poppins-Regular", 400), ("Brand", "Poppins-SemiBold", 600), ("Brand", "Poppins-ExtraBold", 800)]
PIN = '<svg width="22" viewBox="0 0 24 28" fill="none" stroke="#1B2560" stroke-width="2.2" stroke-linecap="round"><path d="M12 15v11"/><circle cx="12" cy="9" r="7" fill="#F0525B"/><path d="M9 6q2-2 4-1" stroke="#fff"/></svg>'
TICK = '<svg width="17" viewBox="0 0 20 18" fill="none" stroke="#1F9D55" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10l5 5L18 3"/></svg>'
ARROW = '<svg width="22" viewBox="0 0 24 14" fill="none" stroke="#1B2560" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><path d="M2 7h19M15 2l6 5-6 5"/></svg>'
CLOUD = '<svg viewBox="0 0 196 84" fill="#fff" stroke="#1B2560" stroke-width="1.8"><path d="M30 72C8 74 1 54 14 44 4 28 20 12 38 17 48 2 74 1 86 11 102 0 128 1 138 13c20-6 38 6 33 22 22 7 21 34-4 36-10 12-32 12-42 4-14 9-36 9-48 0-14 8-38 8-47-3Z"/></svg>'
ICONS = json.loads((ROOT / "assets/icons.json").read_text())


def uri(path, mime):
    return f"data:{mime};base64," + base64.b64encode(Path(path).read_bytes()).decode()


def attrs(s):
    return dict(re.findall(r'([\w-]+)="([^"]*)"', s))


def icon(m):
    a = attrs(m.group(1))
    n = a.get("name", "")
    if n not in ICONS:
        sys.exit(f'No icon called "{n}". Try: build.py --icons "{n.replace("-", " ")}"')
    s = a.get("size", "30")
    return f'<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="{a.get("color", "currentColor")}" ' \
           f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{ICONS[n][0]}</svg>'


def draw(name, size, css=""):
    if name not in DOODLES:
        sys.exit(f'No doodle "{name}". Use one of: {", ".join(DOODLES)}')
    return doodle(name, size, css)


def shape(m):
    a = attrs(m.group(1))
    if a.get("type") not in SHAPES:
        sys.exit(f'No shape "{a.get("type")}". Use one of: {", ".join(SHAPES)}')
    try:
        data = json.loads(m.group(2))
    except ValueError as e:
        sys.exit(f'<shape type="{a["type"]}"> does not hold valid JSON: {e}')
    try:
        return SHAPES[a["type"]](data, int(a.get("w", 460)), int(a.get("h", 420)))
    except (KeyError, IndexError, TypeError, ValueError, FileNotFoundError) as e:
        sys.exit(f'<shape type="{a["type"]}"> is missing something: {e}. See references/components.md')


def contrast(a, b):
    def lum(c):
        v = [int(c.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + .05) / (y + .05)


def load_brand(name):
    p = ROOT / "assets/brands" / f"{name}.json"
    p = p if p.exists() else Path(name)
    if not p.exists():
        sys.exit(f"Brand not found: {name}")
    b = json.loads((ROOT / "assets/brands/neutral.json").read_text()) | json.loads(p.read_text())
    if b["logo"]:
        lp = p.parent / b["logo"]
        if not lp.exists():
            sys.exit(f"Logo not found: {lp}")
        b["logo"] = uri(lp, {"svg": "image/svg+xml", "jpg": "image/jpeg", "jpeg": "image/jpeg"}.get(lp.suffix[1:].lower(), "image/png"))
    for k in ("dark", "deep", "primary", "accent"):
        if contrast(b[k], "#FFFFFF") < 4.5:
            print(f'! brand colour "{k}" {b[k]} is too light for white text. Pick a darker one.')
    return b


def compose(src, a, hand=False):
    b, (w, h) = load_brand(a.brand), SIZES[a.size]
    src = re.sub(r"<!--.*?-->", "", src, flags=re.S)
    src = re.sub(r"<shape\b([^>]*)>(.*?)</shape>", shape, src, flags=re.S)
    src = re.sub(r"<icon\b([^>]*?)/?>(?:\s*</icon>)?", icon, src)
    src = re.sub(r"<doodle\b([^>]*?)/?>(?:\s*</doodle>)?", lambda m: (lambda t: draw(t.get("name", ""), t.get("size", "50"), t.get("style", "")))(attrs(m.group(1))), src)
    src = src.replace("<pin/>", PIN).replace("<tick/>", TICK).replace("<arrow/>", ARROW)
    found = re.findall(r"<page\b([^>]*)>(.*?)</page>", src, flags=re.S)
    if not found:
        sys.exit('No <page title="..." sub="...">...</page> found.')
    plain = "" if b["name"] or b["logo"] or b["footer"] or a.book or len(found) > 1 or a.first > 1 else ' class="plain"'
    logo = f'<img src="{b["logo"]}" alt="">' if b["logo"] else ""
    top = f'<div class="brandbar">{logo}<b>{escape(b["name"])}</b><span>{escape(b["tagline"])}</span></div>' if b["name"] and b["tagline"] else ""
    link = re.sub(r"^https?://(www\.)?", "", b["cta_url"]).rstrip("/")
    cta = f'<a class="demo" href="{escape(b["cta_url"])}"><b>{escape(b["cta"])}</b>{escape(link)}</a>' if b["cta"] and b["cta_url"] else ""
    side = a.book or ("" if cta else b["footer"])
    out = []
    for i, (at, body) in enumerate(found, a.first):
        t = attrs(at)
        num = f"<i>{i}</i>" if len(found) > 1 or a.first > 1 else ""
        head = f'<header><h1>{t.get("title", "")}</h1><p>{t.get("sub", "")}</p></header>'
        if hand and (t.get("doodle") or t.get("say")):
            say = f'<div class="cloud">{CLOUD}{t["say"].replace("|", "<br>")}</div>' if t.get("say") else "<i></i>"
            head = f'<header class="hh">{draw(t["doodle"], 62) if t.get("doodle") else "<i></i>"}<h1>{t.get("title", "")}</h1>{say}</header>'
        out.append(f'<section class="page{" topped" if top else ""}">{top}{head}<main>{body}</main>'
                   f'<footer{plain}>{logo}<b>{escape(b["name"])}</b><span>{escape(side)}</span>{cta}{num}</footer></section>')
    faces = "".join(f'@font-face{{font-family:{f};font-weight:{wt};src:url({uri(ROOT / "assets/fonts" / (n + ".ttf"), "font/ttf")})}}' for f, n, wt in (HAND if hand else FONTS))
    colours = ";".join(f"--{k}:{v}" for k, v in b.items() if k not in ("name", "logo", "footer", "tagline", "cta", "cta_url"))
    css = f'{faces}@page{{size:{w}px {h}px;margin:0}}:root{{--w:{w}px;--h:{h}px;{colours}}}' + (ROOT / "assets/theme.css").read_text()
    pen = ""
    if hand:
        css += (ROOT / "assets/handwritten.css").read_text()
        pen = f'<script>const PENS={(ROOT / "assets/pen/EMSPancakes.json").read_text(encoding="utf-8")}</script><script>{(ROOT / "scripts/ink.js").read_text(encoding="utf-8")}</script>'
    title = re.sub("<[^>]+>", "", a.book or attrs(found[0][0]).get("title", "Infographic"))
    return f'<!doctype html><html lang="{a.lang}"><meta charset="utf-8"><meta name="viewport" content="width={w}"><title>{escape(title)}</title><style>{css}</style><body>{"".join(out)}{pen}</body></html>', (w, h)


def system_browser():
    """A Chrome or Chromium already on this machine, for places where Playwright came without its own."""
    names = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome", "microsoft-edge")
    return os.environ.get("INFOGRAPHIC_BROWSER") or next((shutil.which(n) for n in names if shutil.which(n)), "")


def render(html, pdf, pngs, size):
    """Python Playwright when it is installed, else Node Playwright. Returns None when there is no browser to draw with."""
    own = system_browser()
    check = (ROOT / "scripts/check.js").read_text()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        node = shutil.which("node")
        if not node:
            return None
        r = subprocess.run([node, str(ROOT / "scripts/render.js"), str(html), str(pdf), str(pngs), str(size[0]), str(size[1])], capture_output=True, text=True, env={**os.environ, "INFOGRAPHIC_BROWSER": own})
        if r.returncode:
            print(f"The PDF step failed: {r.stderr[-600:]}", file=sys.stderr)
            return None
        return json.loads(r.stdout)
    with sync_playwright() as p:
        try:
            br = p.chromium.launch()
        except Exception as first:
            try:
                br = p.chromium.launch(executable_path=own, args=["--no-sandbox"]) if own else None
            except Exception as second:
                first, br = second, None
            if not br:
                print(f"The PDF step failed: {str(first)[:600]}", file=sys.stderr)
                return None
        pg = br.new_page(viewport={"width": size[0], "height": size[1]}, device_scale_factor=2)
        pg.goto(Path(html).as_uri())
        pg.evaluate("(window.inked||document.fonts.ready).then(()=>1)")
        res = pg.evaluate(check)
        for i, s in enumerate(pg.query_selector_all(".page"), 1):
            s.screenshot(path=f"{pngs}-{i:02d}.png")
        pg.pdf(path=str(pdf), width=f"{size[0]}px", height=f"{size[1]}px", print_background=True)
        br.close()
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pages", nargs="?")
    ap.add_argument("--icons")
    ap.add_argument("--out", default="."), ap.add_argument("--brand", default="neutral"), ap.add_argument("--size", default="4x5", choices=SIZES)
    ap.add_argument("--style", default="both", choices=["both", "clean", "handwritten"])
    ap.add_argument("--book", default=""), ap.add_argument("--name"), ap.add_argument("--lang", default="en"), ap.add_argument("--first", type=int, default=1)
    a = ap.parse_args()
    if a.icons:
        words = a.icons.lower().split()
        hits = sorted(((sum(max((w in n.split("-")) * 3, (w in t.split()) * 2, w in n) + 5 * (w in n or w in t.split()) for w in words), n) for n, (_, t) in ICONS.items()), key=lambda x: (-x[0], x[1]))
        print("\n".join(n for s, n in hits[:25] if s) or "Nothing found. Try a simpler word.")
        return
    if not a.pages:
        ap.error("give a pages file")
    here = Path(a.pages).resolve().parent
    kinds = {"svg": "image/svg+xml", "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
    shapes.IMAGE = lambda p: uri(here / p, kinds.get(p.rsplit(".", 1)[-1].lower(), "image/png"))
    shapes.ICON = lambda n: ICONS[n][0]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    page, bad = Path(a.pages), 0
    base = re.sub("-handwritten$", "", page.stem)
    if base != page.stem and a.style == "both":
        a.style = "handwritten"  # this file holds only the handwritten page
    twin = page.with_name(f"{base}-handwritten{page.suffix}")
    for style in ("clean", "handwritten") if a.style == "both" else (a.style,):
        hand = style == "handwritten"
        source = twin if hand and twin.exists() else page
        stem = out / ((a.name or base) + ("-handwritten" if hand else ""))
        html, size = compose(source.read_text(encoding="utf-8"), a, hand)
        hp = Path(f"{stem}-share.html").resolve()
        hp.write_text(html, encoding="utf-8")
        print(f"{style.upper()} (from {source.name})")
        result = render(hp, f"{stem}.pdf", stem, size)
        if result is None:
            bad += 1
            print(f"Wrote {hp.name}. NO BROWSER here, so no PDF or PNG was made and the page was NOT checked.")
            continue
        for i, p in enumerate(result, a.first):
            bad += len(p["problems"])
            print(f'Page {i}: {p["words"]} words' + ("" if p["problems"] or p["notes"] else ", clean"))
            for x in p["problems"]:
                print("  FIX  ", x)
            for x in p["notes"]:
                print("  LOOK ", x)
        print(f"Wrote {stem}.pdf, {stem}-NN.png, {hp.name}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()

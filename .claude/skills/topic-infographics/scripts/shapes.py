"""Diagrams for <shape type="..." w="" h="">{json}</shape>. Text sits in HTML labels, so it wraps and can be checked."""
import math

TINT = ["#F9C6DA", "#D9C2F3", "#FFE3A6", "#BFE6CB", "#FFD2AD", "#B9E0E8", "#E3DCEC", "#F6B8B8"]
SOLID = ["#6A11BA", "#C31B6A", "#1F6B3A", "#8A4B08", "#136A7A", "#7A2E8E", "#A23B2A", "#3B4F8A"]
FONT = "font-family='Pop,DevaBody'"


def lab(x, y, title="", text="", w=None, cls=""):
    st = f"left:{x:.1f}px;top:{y:.1f}px" + (f";width:{w:.0f}px" if w else "")
    return f'<div class="lab {cls}" style="{st}">' + (f"<b>{title}</b>" if title else "") + f"{text or ''}</div>"


def wrap(w, h, svg, labels, cls=""):
    return f'<div class="shape {cls}" style="width:{w}px;height:{h}px"><svg viewBox="0 0 {w} {h}">' \
           f'<defs><marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="4.2" markerHeight="4.2" orient="auto-start-reverse">' \
           f'<path d="M0 0L10 5L0 10z" style="fill:var(--deep)"/></marker></defs>{svg}</svg>{"".join(labels)}</div>'


def pt(cx, cy, r, deg):
    a = math.radians(deg - 90)
    return cx + r * math.cos(a), cy + r * math.sin(a)


def venn(d, w, h):
    it = d["items"]
    two = len(it) == 2
    r = min(w / 3.25, h / 2.1) if two else min(w / 3.2, h / 3.05)
    cx, cy = w / 2, h / 2
    cs = [(cx - r * .62, cy), (cx + r * .62, cy)] if two else [(cx - r * .6, cy - r * .5), (cx + r * .6, cy - r * .5), (cx, cy + r * .5)]
    svg = "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{d.get("colors", TINT)[i]}" style="mix-blend-mode:multiply"/>' for i, (x, y) in enumerate(cs))
    pos = [(cx - r * 1.08, cy), (cx + r * 1.08, cy)] if two else [(cx - r * .98, cy - r * .78), (cx + r * .98, cy - r * .78), (cx, cy + r * 1.03)]
    ls = [lab(*pos[i], t.get("title"), t.get("text"), r * (.86 if two else .92)) for i, t in enumerate(it)]
    ls.append(lab(cx, cy if two else cy - r * .17, d.get("center"), d.get("center_text"), r * (.64 if two else .6), "core"))
    return wrap(w, h, svg, ls)


def rings(d, w, h):
    """layers: outer first; each {title, chips}. The last one is the core."""
    L, R, cx, cy = d["layers"], min(w, h) / 2 - 2, w / 2, h / 2
    n, core = len(L), .36
    rad = [R * (1 - (1 - core) * i / (n - 1)) for i in range(n)]
    svg = "".join(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{TINT[i % 8]}" stroke="#fff" stroke-width="3"/>' for i, r in enumerate(rad))
    ls = []
    for i, l in enumerate(L):
        chips = l.get("chips", [])
        if i == n - 1:
            ls.append(lab(cx, cy, l["title"], "<br>".join(chips), rad[i] * 1.5, "core"))
            continue
        mid = (rad[i] + rad[i + 1]) / 2
        ls.append(lab(cx, cy - mid, l["title"], "", mid * 1.1))
        a0, a1 = 52 if i else 40, 308 if i else 320
        for k, c in enumerate(chips):
            deg = (a0 + a1) / 2 if len(chips) == 1 else a0 + (a1 - a0) * k / (len(chips) - 1)
            ls.append(lab(*pt(cx, cy, mid, deg), "", c, min(118, 20 + 8 * len(c)), "chip"))
    return wrap(w, h, svg, ls)


def wheel(d, w, h):
    it, cx, cy, R = d["items"], w / 2, h / 2, min(w, h) / 2 - 3
    n, r0, svg, ls = len(it), min(w, h) * .15, "", []
    for i, t in enumerate(it):
        a, b = 360 * i / n, 360 * (i + 1) / n
        (x1, y1), (x2, y2), (x3, y3), (x4, y4) = pt(cx, cy, R, a), pt(cx, cy, R, b), pt(cx, cy, r0, b), pt(cx, cy, r0, a)
        big = 1 if b - a > 180 else 0
        svg += f'<path d="M{x1} {y1}A{R} {R} 0 {big} 1 {x2} {y2}L{x3} {y3}A{r0} {r0} 0 {big} 0 {x4} {y4}Z" fill="{TINT[i % 8]}" stroke="#fff" stroke-width="5"/>'
        rm = R * .68
        ls.append(lab(*pt(cx, cy, rm, (a + b) / 2), t["title"], t.get("text"), min(R * .56, 2 * rm * math.sin(math.pi / n) * .84)))
    svg += f'<circle cx="{cx}" cy="{cy}" r="{r0 - 6}" style="fill:var(--dark)"/>'
    ls.append(lab(cx, cy, d.get("center"), "", r0 * 1.6, "on core"))
    return wrap(w, h, svg, ls)


def hub(d, w, h, ring=False):
    """hub: centre joined to every item. cycle: arrows run item to item."""
    it, cx, cy, n = d["items"], w / 2, h / 2, len(d["items"])
    nw, nh = d.get("node_w", 170), d.get("node_h", 84)
    rx, ry = w / 2 - nw / 2 - 2, h / 2 - nh / 2 - 2
    P = [(cx + rx * math.cos(math.radians(360 * i / n - 90)), cy + ry * math.sin(math.radians(360 * i / n - 90))) for i in range(n)]
    line, ls = 'style="stroke:var(--soft)" stroke-width="4" fill="none"', []
    svg = ""

    def edge(a, b, gap=8):   # from box a to box b, stopping at the box borders
        dx, dy = b[0] - a[0], b[1] - a[1]
        k = min((nw / 2 + gap) / abs(dx) if dx else 9, (nh / 2 + gap) / abs(dy) if dy else 9)
        return a[0] + dx * k, a[1] + dy * k
    for i, p in enumerate(P):
        if ring:
            q = P[(i + 1) % n]
            (x1, y1), (x2, y2) = edge(p, q), edge(q, p)
            svg += f'<path d="M{x1} {y1}L{x2} {y2}" {line} marker-end="url(#ah)"/>'
        else:
            svg += f'<path d="M{cx} {cy}L{p[0]} {p[1]}" {line}/>'
    for i, (x, y) in enumerate(P):
        svg += f'<rect x="{x - nw / 2}" y="{y - nh / 2}" width="{nw}" height="{nh}" rx="16" fill="{TINT[i % 8]}"/>'
        ls.append(lab(x, y, it[i]["title"], it[i].get("text"), nw - 16))
    if d.get("center"):
        r = d.get("center_r", max(44, min(min(w, h) * .15, w / 2 - nw - 16)))
        svg += f'<circle cx="{cx}" cy="{cy}" r="{r}" style="fill:var(--dark)"/>'
        long = max(len(x) for x in d["center"].split())
        ls.append(lab(cx, cy, f'<span style="font-size:{min(21, r * 2.7 / max(long, 4)):.1f}px">{d["center"]}</span>', "", r * 1.75, "on core"))
    return wrap(w, h, svg, ls)


def pyramid(d, w, h):
    """levels: top first. The widest level is the base."""
    L, n = d["levels"], len(d["levels"])
    pw, lh, svg, ls = w * .5, h / n, "", []
    for i, l in enumerate(L):
        a, b = pw / 2 * i / n, pw / 2 * (i + 1) / n
        y, y2, m = i * lh + 3, (i + 1) * lh - 3, pw / 2
        svg += f'<path d="M{m - a} {y}L{m + a} {y}L{m + b} {y2}L{m - b} {y2}Z" fill="{SOLID[i % 8]}"/>'
        svg += f'<path d="M{m + (a + b) / 2 + 6} {(y + y2) / 2}H{pw + 12}" style="stroke:var(--soft)" stroke-width="3" stroke-dasharray="3 6"/>'
        svg += f'<text x="{m}" y="{y + (y2 - y) * .5 + (12 if i == 0 else 8)}" text-anchor="middle" {FONT} font-weight="800" font-size="{20 if i == 0 else 25}" fill="#fff">{n - i}</text>'
        ls.append(lab(pw + 20, (y + y2) / 2, l["title"], l.get("text"), w - pw - 22, "left"))
    return wrap(w, h, svg, ls)


def matrix(d, w, h):
    """cells: top-left, top-right, bottom-left, bottom-right. x/y: [low, name, high]."""
    m, b = 46, 40
    cw, ch = (w - m) / 2, (h - b) / 2
    svg, ls = "", []
    for i, c in enumerate(d["cells"]):
        x, y = m + (i % 2) * cw, (i // 2) * ch
        svg += f'<rect x="{x + 5}" y="{y + 5}" width="{cw - 10}" height="{ch - 10}" rx="14" fill="{TINT[[2, 3, 0, 1][i]]}"/>'
        ls.append(lab(x + cw / 2, y + ch / 2, c["title"], c.get("text"), cw - 40))
    svg += f'<path d="M{w - 6} {h - b + 2}H{m}V6" style="stroke:var(--dark)" stroke-width="4" fill="none" marker-start="url(#ah)" marker-end="url(#ah)"/>'
    X, Y = d["x"], d["y"]
    for t, x, a in ((X[0], m + 14, "start"), (X[1], m + cw, "middle"), (X[2], w - 8, "end")):
        svg += f'<text x="{x}" y="{h - 10}" text-anchor="{a}" {FONT} font-size="17" font-weight="{800 if a == "middle" else 400}">{t}</text>'
    for t, y, a in ((Y[0], h - b - 12, "start"), (Y[1], ch, "middle"), (Y[2], 12, "end")):
        svg += f'<text transform="translate(26 {y}) rotate(-90)" text-anchor="{a}" {FONT} font-size="17" font-weight="{800 if a == "middle" else 400}">{t}</text>'
    return wrap(w, h, svg, ls)


def curve(d, w, h):
    """A rising road with a stop for each item (steps to a goal, or the letters of an acronym)."""
    it, n, r = d["items"], len(d["items"]), 27
    X = [w * (i + .5) / n for i in range(n)]
    Y = [h - r - 8 - (h * .36) * (i / max(1, n - 1)) ** 1.6 for i in range(n)]
    path = f"M{X[0]} {Y[0]}" + "".join(f"C{(X[i] + X[i + 1]) / 2} {Y[i]} {(X[i] + X[i + 1]) / 2} {Y[i + 1]} {X[i + 1]} {Y[i + 1]}" for i in range(n - 1))
    svg, ls = f'<path d="{path}" fill="none" style="stroke:var(--soft)" stroke-width="13" stroke-linecap="round"/>', []
    for i, t in enumerate(it):
        svg += f'<circle cx="{X[i]}" cy="{Y[i]}" r="{r}" fill="{SOLID[i % 8]}" stroke="#fff" stroke-width="4"/>' \
               f'<text x="{X[i]}" y="{Y[i] + 9}" text-anchor="middle" {FONT} font-weight="800" font-size="25" fill="#fff">{t.get("mark", i + 1)}</text>'
        ls.append(f'<div class="lab" style="left:{X[i]:.0f}px;top:{Y[i] - r - 8:.0f}px;width:{w / n - 12:.0f}px;transform:translate(-50%,-100%)"><b>{t["title"]}</b>{t.get("text", "")}</div>')
    return wrap(w, h, svg, ls)


SHAPES = {"venn": venn, "rings": rings, "wheel": wheel, "hub": hub, "cycle": lambda d, w, h: hub(d, w, h, True),
          "pyramid": pyramid, "matrix": matrix, "curve": curve}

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
           f'<defs><marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">' \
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
    svg = "".join(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{TINT[i % 8]}" stroke="#fff" stroke-width="2"/>' for i, r in enumerate(rad))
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
        svg += f'<path d="M{x1} {y1}A{R} {R} 0 {big} 1 {x2} {y2}L{x3} {y3}A{r0} {r0} 0 {big} 0 {x4} {y4}Z" fill="{TINT[i % 8]}" stroke="#fff" stroke-width="3"/>'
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
    line, ls = 'style="stroke:var(--soft)" stroke-width="2.5" fill="none"', []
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
        svg += f'<path d="M{m + (a + b) / 2 + 6} {(y + y2) / 2}H{pw + 12}" style="stroke:var(--soft)" stroke-width="2" stroke-dasharray="3 6"/>'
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
    svg += f'<path d="M{w - 6} {h - b + 2}H{m}V6" style="stroke:var(--dark)" stroke-width="2.5" fill="none" marker-start="url(#ah)" marker-end="url(#ah)"/>'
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
    svg, ls = f'<path d="{path}" fill="none" style="stroke:var(--soft)" stroke-width="6" stroke-linecap="round"/>', []
    for i, t in enumerate(it):
        svg += f'<circle cx="{X[i]}" cy="{Y[i]}" r="{r}" fill="{SOLID[i % 8]}" stroke="#fff" stroke-width="2.5"/>' \
               f'<text x="{X[i]}" y="{Y[i] + 9}" text-anchor="middle" {FONT} font-weight="800" font-size="25" fill="#fff">{t.get("mark", i + 1)}</text>'
        ls.append(f'<div class="lab" style="left:{X[i]:.0f}px;top:{Y[i] - r - 8:.0f}px;width:{w / n - 12:.0f}px;transform:translate(-50%,-100%)"><b>{t["title"]}</b>{t.get("text", "")}</div>')
    return wrap(w, h, svg, ls)


def bullets(items):
    return "<br>".join(items or [])


def iceberg(d, w, h):
    """above / below: {title, items}. What shows, and what sits underneath."""
    y, cx, A, B = h * .33, w / 2, d["above"], d["below"]
    svg = f'<rect width="{w}" height="{y}" fill="#EAF5FA"/><rect y="{y}" width="{w}" height="{h - y}" fill="#8EBFDB"/>' \
          f'<path d="M{cx - w * .17} {y}L{cx - w * .1} {y * .42}L{cx - w * .02} {y * .1}L{cx + w * .06} {y * .3}L{cx + w * .17} {y}Z" fill="#fff" stroke="#8EBFDB" stroke-width="2"/>' \
          f'<path d="M{w * .09} {y}H{w * .91}L{w * .95} {y + (h - y) * .34}L{w * .8} {y + (h - y) * .78}L{cx + w * .05} {h - 8}L{w * .25} {y + (h - y) * .82}L{w * .05} {y + (h - y) * .4}Z" fill="#E4F1F8"/>' \
          f'<path d="M0 {y}H{w}" stroke="#3F7FA3" stroke-width="2.5"/>'
    ls = [lab(cx, y * .72, A["title"], "", w * .23)]
    for i, t in enumerate(A["items"][:6]):
        side, row = i % 2, i // 2
        ls.append(lab(w * (.17 if side == 0 else .83), y * (.2 + .3 * row), "", t, w * .29, "chip"))
    ls.append(lab(cx, y + (h - y) * .11, B["title"], "", w * .7, "core"))
    items = B["items"][:9]
    rows = [items[k:k + 3] for k in range(0, len(items), 3)] if len(items) > 4 else [items[k:k + 2] for k in range(0, len(items), 2)]
    for r, row in enumerate(rows):
        span = .84 - .16 * r
        for k, t in enumerate(row):
            ls.append(lab(cx + w * span * ((k + .5) / len(row) - .5), y + (h - y) * (.29 + .21 * r), "", t, w * span / len(row) - 12, "chip"))
    return wrap(w, h, svg, ls)


def labelled(d, w, h):
    """A picture with names pointing to its parts. preset "body", icon or image; points: [{x, y, title, text}] with x, y in % of the picture."""
    size = d.get("size", min(w * .42, h * .9))
    x0, y0 = (w - size) / 2, (h - size) / 2
    if d.get("preset") == "body":
        pic = f'<svg x="{x0}" y="{y0}" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke-linecap="round" stroke-linejoin="round" style="stroke:var(--soft)"><circle cx="12" cy="2.9" r="2.3" style="fill:var(--soft)" stroke="none"/><path d="M12 5V7" stroke-width="1.6"/><path d="M8.3 8.1L6.5 12.6L6.2 16M15.7 8.1L17.5 12.6L17.8 16" stroke-width="1.7"/><path d="M8.6 7H15.4L14.6 14.6H9.4Z" stroke-width="1.6" style="fill:var(--soft)"/><path d="M10.2 14.8L9.7 22.6M13.8 14.8L14.3 22.6" stroke-width="2.3"/></svg>'
    elif d.get("image"):
        pic = f'<image href="{IMAGE(d["image"])}" x="{x0}" y="{y0}" width="{size}" height="{size}"/>'
    else:
        pic = f'<svg x="{x0}" y="{y0}" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width=".7" style="stroke:var(--deep)">{ICON(d["icon"])}</svg>'
    svg, ls = pic, []
    sides = {0: [], 1: []}
    for p in d["points"]:
        sides[int(p["x"] >= 50)].append(p)
    for sd, ps in sides.items():
        ps.sort(key=lambda p: p["y"])
        for i, p in enumerate(ps):
            px, py = x0 + size * p["x"] / 100, y0 + size * p["y"] / 100
            ly, lw = h * (i + .5) / len(ps), (w - size) / 2 - 18
            ex = w - lw - 8 if sd else lw + 8
            svg += f'<path d="M{px} {py}L{ex} {ly}" style="stroke:var(--accent)" stroke-width="2.5"/><circle cx="{px}" cy="{py}" r="7" style="fill:var(--accent)" stroke="#fff" stroke-width="2"/>'
            ls.append(lab(w - lw if sd else lw, ly, p["title"], p.get("text"), lw, "left" if sd else "right"))
    return wrap(w, h, svg, ls)


def spectrum(d, w, h):
    """stops from one end to the other: [{title, text}]; left and right name the ends."""
    it, n, y = d["stops"], len(d["stops"]), 62
    cols = d.get("colors", ["#7CC596", "#F2C94C", "#EE8A4A", "#C2413B"])
    svg = '<defs><linearGradient id="sp">' + "".join(f'<stop offset="{i / (len(cols) - 1)}" stop-color="{c}"/>' for i, c in enumerate(cols)) + '</linearGradient></defs>'
    svg += f'<rect y="{y - 17}" width="{w}" height="34" rx="17" fill="url(#sp)"/>'
    ls = [lab(0, 20, d.get("left"), "", w * .45, "left"), lab(w, 20, d.get("right"), "", w * .45, "right")]
    for i, t in enumerate(it):
        x = w * (i + .5) / n
        svg += f'<path d="M{x} {y + 14}V{y + 40}" style="stroke:var(--deep)" stroke-width="2"/><circle cx="{x}" cy="{y}" r="13" fill="#fff" style="stroke:var(--deep)" stroke-width="3"/>'
        ls.append(f'<div class="lab" style="left:{x:.0f}px;top:{y + 46}px;width:{w / n - 14:.0f}px;transform:translate(-50%,0)"><b>{t["title"]}</b>{t.get("text", "")}</div>')
    return wrap(w, h, svg, ls)


def timeline(d, w, h):
    """items: [{when, title, text}]. Goes down the page, sides alternating; "across": true runs left to right (up to 6)."""
    it, n, svg, ls = d["items"], len(d["items"]), "", []
    if d.get("across"):
        y = h / 2
        svg = f'<path d="M0 {y}H{w}" style="stroke:var(--soft)" stroke-width="4" stroke-linecap="round"/>'
        for i, t in enumerate(it):
            x, up = w * (i + .5) / n, i % 2 == 0
            svg += f'<path d="M{x} {y}V{y + (-34 if up else 34)}" style="stroke:var(--soft)" stroke-width="2"/><circle cx="{x}" cy="{y}" r="13" fill="{SOLID[i % 8]}" stroke="#fff" stroke-width="2.5"/>'
            pos = f"top:{y - 38:.0f}px;transform:translate(-50%,-100%)" if up else f"top:{y + 38:.0f}px;transform:translate(-50%,0)"
            ls.append(f'<div class="lab" style="left:{x:.0f}px;{pos};width:{min(w / n * 1.7, 230):.0f}px"><span class="when">{t["when"]}</span><b>{t["title"]}</b>{t.get("text", "")}</div>')
        return wrap(w, h, svg, ls)
    cx, s = w / 2, h / n
    svg = f'<path d="M{cx} 8V{h - 8}" style="stroke:var(--soft)" stroke-width="4" stroke-linecap="round"/>'
    for i, t in enumerate(it):
        y, right = s * (i + .5), i % 2
        svg += f'<rect x="{cx - 52}" y="{y - 17}" width="104" height="34" rx="17" fill="{SOLID[i % 8]}" stroke="#fff" stroke-width="2.5"/>'
        ls += [lab(cx, y, "", f'<span style="font-weight:600">{t["when"]}</span>', 104, "on"),
               lab(cx + 66 if right else cx - 66, y, t["title"], t.get("text"), cx - 72, "left" if right else "right")]
    return wrap(w, h, svg, ls)


def tree(d, w, h):
    """A decision tree. A question: {q, branches: [[label, node], ...]}. An answer: {a, text, tone: good|care|stop}."""
    def leaves(n):
        return sum(leaves(c) for _, c in n["branches"]) if "q" in n else 1

    def depth(n):
        return 1 + max(depth(c) for _, c in n["branches"]) if "q" in n else 1
    lw, rows, svg, ls = w / leaves(d), depth(d), [], []
    rh, tone = h / rows, {"good": "#BFE6CB", "care": "#FFE3A6", "stop": "#F6B8B8"}

    def put(n, x0, level, up=None, word=""):
        k = leaves(n)
        x, y = x0 + lw * k / 2, rh * (level + .5)
        bw, bh = min(lw * k - 10, 250), min(d.get("box_h", 92), rh - 42)
        if up:
            m = (up[1] + y - bh / 2) / 2
            svg.insert(0, f'<path d="M{up[0]} {up[1]}V{m}H{x}V{y - bh / 2 - 3}" fill="none" style="stroke:var(--soft)" stroke-width="2.5"/>')
            ls.append(lab(x, (m + y - bh / 2) / 2 + 1, "", f"<span class='way'>{word}</span>", 90))
        if "q" in n:
            svg.append(f'<rect x="{x - bw / 2}" y="{y - bh / 2}" width="{bw}" height="{bh}" rx="14" style="fill:var(--dark)"/>')
            ls.append(lab(x, y, "", f'<span style="font-weight:600">{n["q"]}</span>', bw - 18, "on"))
            for word2, c in n["branches"]:
                put(c, x0, level + 1, (x, y + bh / 2), word2)
                x0 += lw * leaves(c)
        else:
            svg.append(f'<rect x="{x - bw / 2}" y="{y - bh / 2}" width="{bw}" height="{bh}" rx="14" fill="{tone.get(n.get("tone"), "#E3DCEC")}"/>')
            ls.append(lab(x, y, n["a"], n.get("text"), bw - 14))
    put(d, 0, 0)
    return wrap(w, h, "".join(svg), ls)


def funnel(d, w, h):
    """stages: widest first [{title, text, num}]."""
    L, n, pw, svg, ls = d["stages"], len(d["stages"]), w * .52, "", []
    sh = h / n
    for i, t in enumerate(L):
        a, b = pw / 2 * (1 - .62 * i / n), pw / 2 * (1 - .62 * (i + 1) / n)
        y, m = i * sh + 3, pw / 2
        svg += f'<path d="M{m - a} {y}H{m + a}L{m + b} {y + sh - 6}H{m - b}Z" fill="{SOLID[i % 8]}"/><path d="M{m + (a + b) / 2 + 6} {y + sh / 2 - 3}H{pw + 12}" style="stroke:var(--soft)" stroke-width="2" stroke-dasharray="3 6"/>'
        ls += [lab(m, y + sh / 2 - 3, str(t.get("num", "")) + (" " if t.get("num") else "") + t["title"], "", 2 * b - 14, "on"),
               lab(pw + 20, y + sh / 2 - 3, "", t.get("text"), w - pw - 22, "left")]
    return wrap(w, h, svg, ls)


def bridge(d, w, h):
    """from, to, gap: {title, items}; planks: 2-4 short steps that carry people across."""
    cw, y, n = w * .28, max(h * .28, 140), len(d["planks"])
    bw = w - 2 * cw
    svg = f'<rect x="{cw}" y="{h * .8}" width="{bw}" height="{h * .2}" fill="#8EBFDB"/>' \
          f'<rect y="{y}" width="{cw}" height="{h - y}" rx="10" fill="{TINT[0]}"/><rect x="{w - cw}" y="{y}" width="{cw}" height="{h - y}" rx="10" fill="{TINT[3]}"/>' \
          f'<path d="M{cw - 8} {y + 8}Q{w / 2} {y - 36} {w - cw + 8} {y + 8}" fill="none" style="stroke:var(--deep)" stroke-width="6" stroke-linecap="round"/>'
    ls = []
    for i, p in enumerate(d["planks"]):
        x = cw + bw * (i + .5) / n
        u = (x - cw) / bw
        yy = y + 8 - 44 * 2 * u * (1 - u)
        svg += f'<circle cx="{x}" cy="{yy}" r="19" style="fill:var(--accent)" stroke="#fff" stroke-width="2.5"/><text x="{x}" y="{yy + 7}" text-anchor="middle" {FONT} font-weight="800" font-size="19" fill="#fff">{i + 1}</text>'
        ls.append(f'<div class="lab" style="left:{x:.0f}px;top:{yy - 26:.0f}px;width:{bw / n - 10:.0f}px;transform:translate(-50%,-100%)"><b>{p["title"]}</b>{p.get("text", "")}</div>')
    for k, x, ww in (("from", cw / 2, cw - 24), ("to", w - cw / 2, cw - 24)):
        ls.append(lab(x, y + (h - y) / 2, d[k]["title"], bullets(d[k].get("items")), ww))
    ls.append(lab(w / 2, y + (h * .8 - y) / 2 + 12, d["gap"]["title"], bullets(d["gap"].get("items")), bw - 30))
    return wrap(w, h, svg, ls)


def fishbone(d, w, h):
    """Causes behind one effect. causes: 4 or 6 of {title, items}."""
    C, hw, mid = d["causes"], w * .19, h / 2
    cols = (len(C) + 1) // 2
    cw = (w - hw) / cols
    svg = f'<path d="M4 {mid}H{w - hw}" style="stroke:var(--deep)" stroke-width="5" stroke-linecap="round"/><path d="M{w - hw - 4} {mid - 76}L{w - 4} {mid}L{w - hw - 4} {mid + 76}Q{w - hw + 26} {mid} {w - hw - 4} {mid - 76}Z" style="fill:var(--dark)"/>'
    ls = [lab(w - hw * .56, mid, "", f'<span style="font-weight:600">{d["effect"]}</span>', hw * .62, "on")]
    for i, c in enumerate(C):
        x, top = (i // 2) * cw, i % 2 == 0
        ye, bone = (20 if top else h - 20), cw * .3
        svg += f'<path d="M{x + 24} {ye}L{x + 24 + bone} {mid}" style="stroke:var(--soft)" stroke-width="3"/><rect x="{x + 2}" y="{ye - 18}" width="{cw - 26}" height="36" rx="10" fill="{SOLID[i % 8]}"/>'
        ls.append(lab(x + cw / 2 - 11, ye, "", f'<span style="font-weight:600;font-size:16.5px">{c["title"]}</span>', cw - 32, "on"))
        yi = (ye + 18 + mid) / 2 if top else (ye - 18 + mid) / 2
        ls.append(lab(x + 24 + bone * (.78 if top else .78) + 6, yi, "", bullets(c.get("items")), cw - bone * .78 - 34, "left"))
    return wrap(w, h, svg, ls)


def map_right(d, w, h):
    """Reads left to right: centre, branches, then one line per item."""
    B, cw, bx, bw, ix = d["branches"], w * .2, w * .28, w * .24, w * .59
    n = sum(max(1, len(b.get("items", []))) for b in B)
    gap = 14
    rh = (h - gap * (len(B) - 1)) / n
    y, cy, svg, ls = 0, h / 2, "", []
    for i, b in enumerate(B):
        it, c = b.get("items", []) or [""], SOLID[i % 8]
        by = y + rh * len(it) / 2
        svg += f'<path d="M{cw - 8} {cy}C{cw + 34} {cy} {bx - 40} {by} {bx} {by}" fill="none" stroke="{c}" stroke-width="3"/><rect x="{bx}" y="{by - 27}" width="{bw}" height="54" rx="14" fill="{c}"/>'
        ls.append(lab(bx + bw / 2, by, "", f'<span style="font-weight:600">{b["title"]}</span>', bw - 18, "on"))
        for t in it:
            if t:
                iy = y + rh / 2
                svg += f'<path d="M{bx + bw} {by}C{bx + bw + 34} {by} {ix - 36} {iy} {ix} {iy}" fill="none" stroke="{c}" stroke-width="2.5"/><rect x="{ix}" y="{iy - min(rh, 46) / 2 + 2}" width="{w - ix}" height="{min(rh, 46) - 4}" rx="9" fill="{TINT[(i + 1) % 8]}" opacity=".6"/>'
                ls.append(lab(ix + 12, iy, "", t, w - ix - 20, "left"))
            y += rh
        y += gap
    svg += f'<rect x="0" y="{cy - 62}" width="{cw}" height="124" rx="22" style="fill:var(--dark)"/>'
    ls.append(lab(cw / 2, cy, d["center"], "", cw - 20, "on core"))
    return wrap(w, h, svg, ls)


def map_bubble(d, w, h):
    """A big idea with 4-8 bubbles around it."""
    B, cx, cy = d["branches"], w / 2, h / 2
    n = len(B)
    r = d.get("r", min(h * .165, w * .135))
    r0, svg, ls = r * 1.05, "", []
    for i, b in enumerate(B):
        a = math.radians(360 * i / n - 90)
        x, y = cx + (w / 2 - r - 6) * math.cos(a), cy + (h / 2 - r - 4) * math.sin(a)
        svg += f'<path d="M{cx} {cy}L{x} {y}" stroke="{SOLID[i % 8]}" stroke-width="2.5" opacity=".5"/><circle cx="{x}" cy="{y}" r="{r}" fill="{TINT[i % 8]}" stroke="{SOLID[i % 8]}" stroke-width="2.5"/>'
        ls.append(lab(x, y, b["title"], bullets(b.get("items")), r * 1.62))
    svg += f'<circle cx="{cx}" cy="{cy}" r="{r0}" style="fill:var(--dark)"/>'
    ls.append(lab(cx, cy, d["center"], "", r0 * 1.6, "on core"))
    return wrap(w, h, svg, ls)


def map_down(d, w, h):
    """Top to bottom: one root, 2-5 branches, each with a stack of items."""
    B, svg, ls = d["branches"], "", []
    n, cx, top, by = len(B), w / 2, 66, 108
    cw, rows = w / n, max(len(b.get("items", [])) for b in B)
    y0 = by + 74
    rh = (h - y0) / rows
    for i, b in enumerate(B):
        x, c, bw = cw * (i + .5), SOLID[i % 8], cw - 16
        svg += f'<path d="M{cx} {top}V{(top + by) / 2}H{x}V{by}" fill="none" style="stroke:var(--soft)" stroke-width="2.5"/>'
        for k, t in enumerate(b.get("items", [])):
            y = y0 + rh * k
            svg += f'<path d="M{x} {y - 12}V{y + 6}" stroke="{c}" stroke-width="2"/><rect x="{x - bw / 2}" y="{y + 6}" width="{bw}" height="{rh - 16}" rx="10" fill="{TINT[(i + 1) % 8]}" opacity=".65"/>'
            ls.append(lab(x, y + rh / 2 - 2, "", t, bw - 20))
        svg += f'<rect x="{x - bw / 2}" y="{by}" width="{bw}" height="62" rx="14" fill="{c}"/>'
        ls.append(lab(x, by + 31, "", f'<span style="font-weight:600">{b["title"]}</span>', bw - 14, "on"))
    svg = f'<rect x="{cx - 190}" y="0" width="380" height="{top}" rx="18" style="fill:var(--dark)"/>' + svg
    ls.append(lab(cx, top / 2, d["center"], "", 360, "on core"))
    return wrap(w, h, svg, ls)


def mindmap(d, w, h):
    """center, branches: [{title, items}]; style: sides (default), right, bubble, down."""
    st = d.get("style", "sides")
    if st != "sides":
        return {"right": map_right, "bubble": map_bubble, "down": map_down}[st](d, w, h)
    B, cx, cy, svg, ls = d["branches"], w / 2, h / 2, "", []
    half = (len(B) + 1) // 2
    pw, r = d.get("node_w", w * .19), min(w * .085, h * .14)
    for i, b in enumerate(B):
        right = i < half
        k, m = (i, half) if right else (i - half, len(B) - half)
        y, sx = h * (k + .5) / m, 1 if right else -1
        px, c = cx + sx * w * .215, SOLID[i % 8]
        svg += f'<path d="M{cx} {cy}C{cx + sx * w * .1} {cy} {px - sx * w * .14} {y} {px - sx * pw / 2} {y}" fill="none" stroke="{c}" stroke-width="3"/>'
        svg += f'<rect x="{px - pw / 2}" y="{y - 26}" width="{pw}" height="52" rx="26" fill="{c}"/>'
        ex = px + sx * (pw / 2 + 12)
        ls += [lab(px, y, "", f'<span style="font-weight:600;font-size:16px">{b["title"]}</span>', pw - 20, "on"),
               lab(ex, y, "", bullets(b.get("items")), (w - ex if right else ex) - 2, "left" if right else "right")]
    svg += f'<circle cx="{cx}" cy="{cy}" r="{r}" style="fill:var(--dark)"/>'
    ls.append(lab(cx, cy, d["center"], "", r * 1.75, "on core"))
    return wrap(w, h, svg, ls)


def chart(d, w, h):
    """kind bar | line | split; data: [[label, number], ...]; unit; mark = index to bring out. One series, labels on the marks."""
    D, unit, n = d["data"], d.get("unit", ""), len(d["data"])
    kind, top, mark, ls, svg = d.get("kind", "bar"), max(v for _, v in d["data"]), d.get("mark"), [], ""

    def val(v):
        return f"{unit}{v}" if unit in "₹$€£" and unit else f"{v}{unit}"
    if kind == "bar":
        lw, rh = d.get("label_w", w * .32), h / n
        for i, (t, v) in enumerate(D):
            y, L = i * rh + rh / 2, (w - lw - 84) * v / top
            fill = "var(--primary)" if mark is None or mark == i else "var(--soft)"
            svg += f'<path d="M{lw} {y - 14}H{lw + L - 4}q4 0 4 4V{y + 10}q0 4 -4 4H{lw}Z" style="fill:{fill}"/><text x="{lw + L + 9}" y="{y + 6}" {FONT} font-weight="600" font-size="18" style="fill:var(--ink)">{val(v)}</text>'
            ls.append(lab(lw - 10, y, "", t, lw - 12, "right"))
        svg += f'<path d="M{lw} 0V{h}" style="stroke:var(--muted)" stroke-width="1.5"/>'
    elif kind == "line":
        b, tp = h - 34, 34
        P = [(28 + (w - 56) * i / (n - 1), b - (b - tp) * v / top) for i, (_, v) in enumerate(D)]
        svg += f'<path d="M0 {b}H{w}" style="stroke:var(--muted)" stroke-width="1.5"/><path d="M' + "L".join(f"{x} {y}" for x, y in P) + '" fill="none" style="stroke:var(--primary)" stroke-width="2" stroke-linejoin="round"/>'
        for i, ((x, y), (t, v)) in enumerate(zip(P, D)):
            svg += f'<circle cx="{x}" cy="{y}" r="6" style="fill:var(--primary)" stroke="#fff" stroke-width="2"/><text x="{x}" y="{h - 10}" text-anchor="middle" {FONT} font-size="15" style="fill:var(--muted)">{t}</text>'
            if i in (0, n - 1) or i == mark:
                svg += f'<text x="{x}" y="{y - 14}" text-anchor="middle" {FONT} font-weight="600" font-size="18" style="fill:var(--ink)">{val(v)}</text>'
    elif kind == "split":
        tot, x = sum(v for _, v in D), 0
        for i, (t, v) in enumerate(D):
            L = w * v / tot
            svg += f'<rect x="{x}" y="0" width="{L - 2}" height="44" rx="4" fill="{SERIES[i]}"/>'
            ls.append(f'<div class="lab" style="left:{x:.0f}px;top:50px;width:{L - 4:.0f}px;transform:none;text-align:left"><b>{val(v)}</b>{t}</div>')
            x += L
    else:
        raise KeyError(f'chart kind "{kind}" (use bar, line or split)')
    return wrap(w, h, svg, ls)


# Square tiles, one per state or union territory: position is approximate and no borders are drawn.
INDIA = dict(zip("JK LA PB CH HP UK RJ HR DL UP BR SK AS AR GJ MP CG JH WB ML NL DN MH TG OD TR MN GA KA AP MZ LD KL TN PY AN".split(),
                 [(2, 0), (3, 0), (1, 1), (2, 1), (3, 1), (4, 1), (1, 2), (2, 2), (3, 2), (4, 2), (5, 2), (6, 2), (7, 2), (8, 2), (1, 3), (2, 3), (3, 3), (4, 3), (5, 3), (6, 3),
                  (8, 3), (1, 4), (2, 4), (3, 4), (4, 4), (6, 4), (8, 4), (1, 5), (2, 5), (3, 5), (7, 5), (0, 6), (2, 6), (3, 6), (4, 6), (6, 6)]))


def tilemap(d, w, h):
    """preset "india" or tiles [[code, col, row], ...]; groups: [{title, codes, color}]. Tiles in no group stay grey."""
    T = INDIA if d.get("preset") == "india" else {c: (x, y) for c, x, y in d["tiles"]}
    G = d["groups"]
    for g in G:
        for c in g["codes"]:
            if c not in T:
                raise KeyError(f"map code {c}")
    lw = d.get("legend_w", w * .33)
    nx, ny = max(x for x, _ in T.values()) + 1, max(y for _, y in T.values()) + 1
    s = min((w - lw) / nx, h / ny)
    col = {c: g.get("color", MAPC[i % 8]) for i, g in enumerate(G) for c in g["codes"]}
    svg, ls = "", []
    for c, (x, y) in T.items():
        svg += f'<rect x="{x * s + 2}" y="{y * s + 2}" width="{s - 4}" height="{s - 4}" rx="7" fill="{col.get(c, "#E9E7EC")}"/><text x="{(x + .5) * s}" y="{(y + .5) * s + 6}" text-anchor="middle" {FONT} font-weight="600" font-size="17" fill="#1E1030">{c}</text>'
    gh = h / len(G)
    for i, g in enumerate(G):
        y = gh * (i + .5)
        svg += f'<rect x="{w - lw + 14}" y="{y - 14}" width="28" height="28" rx="6" fill="{g.get("color", MAPC[i % 8])}"/>'
        ls.append(lab(w - lw + 52, y, g["title"], g.get("text"), lw - 54, "left"))
    return wrap(w, h, svg, ls)


def periodic(d, w, h):
    """cells: [[symbol, name, group number]]; groups: [names]; cols."""
    cols, G = d.get("cols", 6), d["groups"]
    key = "".join(f'<span><i style="background:{TINT[i % 8]}"></i>{g}</span>' for i, g in enumerate(G))
    cells = "".join(f'<div style="background:{TINT[(g - 1) % 8]}"><small>{i}</small><b>{s}</b><span>{n}</span></div>' for i, (s, n, g) in enumerate(d["cells"], 1))
    return f'<div class="ptable" style="width:{w}px;height:{h}px"><div class="pkey">{key}</div><div class="pgrid" style="grid-template-columns:repeat({cols},1fr)">{cells}</div></div>'


def tracker(d, w, h):
    """rows: habits; cols: a list of headings, or a number of days. Prints empty boxes to tick."""
    C = d["cols"] if isinstance(d["cols"], list) else list(range(1, d["cols"] + 1))
    first = d.get("label_w", 230)
    head = "".join(f"<th>{c}</th>" for c in C)
    body = "".join(f'<tr><td>{r}</td>{"<td><i></i></td>" * len(C)}</tr>' for r in d["rows"])
    return f'<table class="tracker" style="width:{w}px;height:{h}px"><colgroup><col style="width:{first}px"></colgroup><tr><th>{d.get("title", "")}</th>{head}</tr>{body}</table>'


MAPC = ["#F7A8C4", "#A78BE0", "#F6CF5B", "#8FD0A4", "#F3A05F", "#7CC7DA", "#B9C24A", "#C99A7B"]  # stronger than TINT, so neighbours differ
IMAGE = ICON = None  # set by build.py
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]  # fixed order; neighbours stay apart for colour-blind readers

def large(f):
    """Larger labels for pictures that fill most of a page."""
    return lambda d, w, h: f'<div class="lg">{f(d, w, h)}</div>' if w >= 850 and h >= 480 else f(d, w, h)


PASTEL = ["#FFD9E3", "#FFF0B3", "#CFE8FF", "#DDD2FA", "#D5F2DA"]
NAVY = "#1B2560"


def tx(x, y, t, size, bold=False):
    return f'<text x="{x:.0f}" y="{y:.0f}" text-anchor="middle" {FONT} font-size="{size}" font-weight="{800 if bold else 400}" fill="{NAVY}">{t or ""}</text>'


def arrows():
    return f'<defs><marker id="pa" markerWidth="9" markerHeight="9" refX="6" refY="4" orient="auto"><path class="keep" d="M1 1l5 3-5 3" fill="none" stroke="{NAVY}" stroke-width="1.5" stroke-linecap="round"/></marker></defs>'


def line(path):
    return f'<path d="{path}" fill="none" stroke="{NAVY}" stroke-width="2" stroke-linecap="round" marker-end="url(#pa)"/>'


def flowloop(d, w, h):
    """4 items: three boxes across, the fourth underneath, arrows back to the start."""
    it, bw, g, bh, m = d["items"], (w - 58) / 3, 25, 48, 4
    if len(it) != 4:
        raise ValueError("flowloop needs exactly 4 items")
    xs, y2 = [m + i * (bw + g) for i in range(3)] + [(w - bw) / 2], h - bh - 3
    svg = arrows()
    for i, t in enumerate(it):
        x, y = xs[i], y2 if i == 3 else 3
        svg += f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh}" rx="9" fill="{PASTEL[i]}" stroke="{NAVY}" stroke-width="1.7"/>' + tx(x + bw / 2, y + 20, t["title"], 15.5, True) + tx(x + bw / 2, y + 38, t.get("text"), 14)
    a, b, my = xs[0] + bw / 2, xs[2] + bw / 2, y2 + bh / 2
    svg += line(f"M{xs[0] + bw + 3} 27h{g - 9}") + line(f"M{xs[1] + bw + 3} 27h{g - 9}")
    svg += line(f"M{b} {bh + 7}Q{b} {my} {xs[3] + bw + 8} {my}") + line(f"M{xs[3] - 5} {my}Q{a} {my} {a} {bh + 11}")
    return wrap(w, h, svg, [])


def hump(d, w, h):
    """3 items: too little, just enough, too much. x and y name the axes."""
    it, x0, base, x1, top = d["items"], 36, h - 26, w - 12, 18
    if len(it) != 3:
        raise ValueError("hump needs exactly 3 items")
    span, mid = x1 - x0 - 8, (x0 + x1) / 2
    c = f"M{x0 + 4} {base - 4}C{x0 + span * .29} {base - 8} {mid - span * .18} {top} {mid} {top}S{x1 - span * .29 - 4} {base - 8} {x1 - 8} {base - 5}"
    svg = arrows() + f'<path class="keep" d="{c}L{x1 - 8} {base - 1}H{x0 + 4}Z" fill="#E4F6E6"/><path class="keep" d="{c}" fill="none" stroke="#2E9E5B" stroke-width="3" stroke-linecap="round"/>'
    svg += line(f"M{x0} {base}V10") + line(f"M{x0} {base}H{x1}") + f'<circle cx="{mid}" cy="{top}" r="6" fill="#FFD84D" stroke="{NAVY}" stroke-width="1.7"/>'
    q = lambda a, b, c, e, t=.31: (1 - t) ** 3 * a + 3 * t * (1 - t) ** 2 * b + 3 * t * t * (1 - t) * c + t ** 3 * e
    lx, ly = q(x0 + 4, x0 + span * .29, mid - span * .18, mid), q(base - 4, base - 8, top, top)
    for x, col in ((lx, "#8CC4FA"), (2 * mid - lx, "#F2788F")):
        svg += f'<circle class="keep" cx="{x:.1f}" cy="{ly:.1f}" r="5" fill="{col}" stroke="{NAVY}" stroke-width="1.7"/>'
    for t, x, y in zip(it, (x0 + span * .13, mid, x1 - span * .12), (h * .42, h * .46, h * .38)):
        svg += tx(x, y, t["title"], 15, True) + tx(x, y + 18, t.get("text"), 14)
    svg += tx(mid, h - 7, d.get("x"), 14) + f'<text transform="translate(22 {(base + 10) / 2:.0f}) rotate(-90)" text-anchor="middle" {FONT} font-size="14" fill="{NAVY}">{d.get("y", "")}</text>'
    return wrap(w, h, svg, [])


def stairs(d, w, h):
    """3 to 5 items, easiest first."""
    it = d["items"]
    n, low = len(it), 46
    sw, rise = (w - 4) / n, (h - 38 - low) / max(1, n - 1)
    svg = ""
    for i, t in enumerate(it):
        x, y = 2 + i * sw, h - 3 - low - i * rise
        svg += f'<path d="M{x:.1f} {h - 3}V{y + 4:.1f}q0-4 4-4H{x + sw - 4:.1f}q4 0 4 4V{h - 3}Z" fill="{["#CFE8FF", "#D5F2DA", "#FFF0B3", "#FFD9E3", "#DDD2FA"][i % 5]}" stroke="{NAVY}" stroke-width="1.7" stroke-linejoin="round"/>'
        svg += tx(x + sw / 2, y + 20, f'{i + 1}. {t["title"]}', 15, True) + tx(x + sw / 2, y + 38, t.get("text"), 13.6)
    fx, fy = w - 28, h - 3 - low - (n - 1) * rise
    svg += f'<path class="keep" d="M{fx} {fy}V{fy - 33}l-22 7 22 8" fill="#F0525B" stroke="{NAVY}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
    return wrap(w, h, svg, [])


SHAPES = {"flowloop": flowloop, "hump": hump, "stairs": stairs, "venn": venn, "rings": rings, "wheel": wheel, "hub": hub, "cycle": lambda d, w, h: hub(d, w, h, True),
          "pyramid": pyramid, "matrix": matrix, "curve": curve, "iceberg": large(iceberg), "labelled": labelled,
          "spectrum": spectrum, "timeline": large(timeline), "tree": tree, "funnel": funnel, "bridge": large(bridge),
          "fishbone": large(fishbone), "mindmap": large(mindmap), "chart": chart, "map": tilemap, "periodic": periodic, "tracker": tracker}

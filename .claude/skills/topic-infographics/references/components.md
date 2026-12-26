# Components

Contents: Page frame · Colours · Icons · Shapes · Blocks · Layout recipes · When it does not fit

`assets/examples/practice-book.html` holds seven full approved pages. Copy from it; it is the fastest way to a good page. (1 book on one page · 2 card grid · 3 versus · 4 talk topic · 5 staged plan · 6 toolkit with journey and table · 7 A/B comparison table)

Also: `burnout.html` (problem page with a cycle) and `cash-flow-hindi.html` (Hindi, outside psychology, `--lang hi`).

## Page frame
`<page title="" sub="">` gives the header and footer. The space between is about 948 × 1010 px at `4x5`, stacked top to bottom with 13 px gaps. Put `fill` on the one block that should stretch. Add `even` to a grid whose rows should be equal.

## Colours
Card classes: `p` purple, `k` pink, `g` green, `o` orange, `y` yellow, `t` teal, none = white. Give colour a meaning (one per group or stage), not decoration. Brand colours are the variables `--dark --deep --primary --accent --soft --ink --muted`.

## Icons
`<icon name="sprout" size="30"></icon>` takes the text colour, or `color="#fff"`. Find names with `build.py --icons "word"`.

## Shapes
JSON inside a tag. `w`/`h` in px: a half-width card holds up to 440, full width up to 940. Text wraps by itself; keep `title` to 1–3 words and `text` under 6.

```html
<shape type="venn" w="430" h="380">{"items":[{"title":"PUSH","text":"What am I moving from?"},{"title":"PULL","text":"..."},{"title":"FEAR","text":"..."}],"center":"A clear choice"}</shape>
```

| type | shows | data | size and limits |
|---|---|---|---|
| `venn` | overlap, balance | `items` 2 or 3, `center`, `center_text` | 430×330 for 2, 430×380 for 3 |
| `cycle` | a loop that feeds itself | `items` 3–6, `center`, optional `node_w` `node_h` | 460×430 and up; 5+ items need 600 wide |
| `hub` | parts of one thing, no order | same as cycle | same |
| `rings` | layers, inside to outside | `layers` outer first, each `title`, `chips`; last = core | at least 640×640; 3–5 layers, 6 chips a ring at most |
| `wheel` | equal principles | `items` 3–8, `center` | 470 for 5 items, 800 for 8 with text |
| `pyramid` | levels, base matters most | `levels` top first | 460×360; 3–6 levels |
| `matrix` | two forces, four cases | `x`,`y` = [low, name, high]; `cells` TL, TR, BL, BR | 900×480, or 460×420 |
| `curve` | steps upward, or an acronym | `items` with `mark`, `title`, `text` | 900×300; 3–7 stops |

Need another picture? Draw an inline `<svg>` with text at 14 px or more, or build it from HTML blocks.

## Blocks

```html
<!-- hook -->            <div class="hook"><small>OPEN WITH</small>“...?”</div>
<!-- card -->            <div class="card p"><h3>Heading</h3><ul><li>...</li></ul></div>
<!-- card with icon -->  <div class="card g"><div class="head"><icon name="users"></icon><h3>Heading</h3></div><p>...</p></div>
<!-- grids -->           <div class="g2"> <div class="g3"> <div class="g4"> · uneven: g2w (wide left), g2n (narrow left)
<!-- stacked cards -->   <div class="col">two or three cards</div>
<!-- larger text -->     add class "big" to a card with few words
<!-- don't / do -->      <table class="dd"><tr><th class="bad">Don’t say</th><th class="good">Say</th></tr><tr><td>..</td><td>..</td></tr></table>
<!-- tick list -->       <ul class="checks"><li>Check ...</li></ul>
<!-- best for -->        <p><span class="best">Best for</span>...</p>
<!-- numbered steps -->  <div class="steps"><div><span>1</span><p>..</p></div>×4</div>   (five steps: class="steps five")
<!-- framed steps -->    <div class="join"><h3>Use them together</h3><div class="steps">...</div></div>
<!-- journey strip -->   <div class="journey"><div><span><icon name="search" size="34" color="#fff"></icon></span><b>Finds you</b></div>…5–7</div>
<!-- stage drum -->      <div class="phase c1"><div class="card w"><h4>Do this</h4>…</div><div class="drum"><small>Days 1–30</small><b>SET UP</b><span>…</span></div><div class="card w"><h4>Done when</h4>…</div></div>   (c1 pink, c2 yellow, c3 green; two to four in a stack)
<!-- label card -->      <div class="g3 ways"><div class="card p"><div class="wh"><icon name="mic" size="34"></icon><h3>1. Name</h3></div><dl><dt>WHO PAYS</dt><dd>..</dd></dl></div>…</div>
<!-- versus -->          <div class="g2 vsrow"><div class="card g vs">…</div><div class="vsb">VS</div><div class="card o vs">…</div></div>
<!-- data table -->      <table class="tools"> with rows class r0–r3; <table class="cmp"> for a comparison
<!-- book parts -->      <div class="g2 master"><div class="card p"><div class="num">1</div><div><h3>..</h3><p class="idea">key idea</p><ul>…</ul></div><div class="bigic"><icon name="compass" size="50"></icon></div></div>…</div>
<!-- number -->          <div class="card stat"><b>7–9 h</b>what it means</div>
<!-- small heading -->   <h3 class="mid">One topic, four ways to use it</h3>
<!-- caution -->         <div class="note"><b>Look deeper if you hear:</b> …</div>   (class "note red" for a firm never)
<!-- closing line -->    <div class="bar">Plain words, <b>then the point.</b></div>
<!-- source -->          <p class="src">Source: …, checked December 2026</p>
```

## Layout recipes (4x5)
- **Talk or life topic:** hook → `g2 fill` (picture card | `col` with points and questions) → `g2` (where it helps | don't/say) → heading → `g4` uses → note.
- **Problem or condition:** hook → `g2 fill` (cycle | signs) → `g3` (what keeps it going, helps, doesn't) → steps → note.
- **Model:** big shape full width → `g4` one card per part → `join` how to use it → limits note.
- **Comparison:** `vsrow fill` → `join` → note.
- **Plan:** 3 `phase` → `g2` (rhythm | formula) → bar.
- **Options:** `g3 ways` ×9–12 → choose bar → note.

## When it does not fit
Too full: cut the weakest bullet in each box, shorten to one line, drop a block, then split the page. Too empty: put `fill` on the main block, add `big`, enlarge the shape, or add the missing slot from the content sheet. A half-empty box next to a full one: swap `g2` for `g2w`/`g2n`.

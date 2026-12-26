# Components

Contents: Page frame · Colours · Icons · Shapes · Blocks · Layout recipes · When it does not fit

`assets/examples/practice-book.html` holds seven full approved pages. Copy from it; it is the fastest way to a good page. (1 book on one page · 2 card grid · 3 versus · 4 talk topic · 5 staged plan · 6 toolkit with journey and table · 7 A/B comparison table)

`new-formats.html` holds one full page for each of 17 more formats (order listed in `formats.md`).

`more-formats.html`: 1 product page · 2 which one first · 3 awareness day · 4 mind map right · 5 bubbles · 6 top down.

`combination.html`: one topic, six panels, six different pictures.

Also: `burnout.html` (problem page with a cycle) and `cash-flow-hindi.html` (Hindi, outside psychology, `--lang hi`).

## Page frame
`<page title="" sub="">` gives the header and footer. The space between is about 948 × 1010 px at `4x5`, stacked top to bottom with 11 to 13 px gaps. With a brand that has a tagline, a bar sits on top as well, so plan for about 948 × 985. Put `fill` on the one block that should stretch. Add `even` to a grid whose rows should be equal.

## Colours
Card classes: `p` purple, `k` pink, `g` green, `o` orange, `y` yellow, `t` teal, none = white. Give colour a meaning (one per group or stage), not decoration. **Lines stay thin and pale:** boxes have a 1 px border and drawings use 2 to 3 px strokes. Never add thick or bright outlines; they look gaudy. Brand colours are the variables `--dark --deep --primary --accent --soft --ink --muted`.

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
| `iceberg` | visible and hidden | `above`, `below`: `title`, `items` (up to 6 and 9) | 946×560 and up |
| `labelled` | names on a picture | `preset` "body", or `icon`, or `image` (file beside the pages file); `points`: `x`,`y` in % of the picture, `title`, `text`; `size` | 900×500 and up |
| `spectrum` | degrees | `left`, `right`, `stops` 3–5; `colors` | 900×190 |
| `tree` | yes/no choices | `{"q":"..","branches":[["Yes",{..}],["No",{..}]]}`; an answer is `{"a":"..","text":"..","tone":"good/care/stop"}`; `box_h` | 946×600; up to 5 answers |
| `timeline` | dates | `items`: `when`, `title`, `text`; `"across":true` for a strip of up to 6 | 900×(80 per item); strip 900×300 |
| `funnel` | drop-off | `stages` widest first: `num`, `title`, `text` | 490×500 and up |
| `bridge` | from, gap, to | `from`, `gap`, `to`: `title`, `items`; `planks` 2–4: `title`, `text` | 946×480 and up |
| `fishbone` | causes | `effect`; `causes` 4 or 6: `title`, `items` (2) | 904×440 and up |
| `mindmap` | a subject | `center`, `branches` 4–8: `title`, `items`; `style`: sides, `right`, `bubble`, `down` | 904×560 and up; right needs 45 px a line |
| `chart` | real numbers | `kind` bar, line or split; `data` [["Label",12],...]; `unit`, `mark` (index to stress), `label_w` | bar 900×(50 per bar); line 436×230; split 900×100 |
| `map` | places | `preset` "india" or `tiles` [["CODE",col,row],...]; `groups`: `title`, `text`, `codes`; `legend_w` | 900×545 |
| `periodic` | many short items | `groups` names; `cells` [["Sy","Name",group number],...]; `cols` | 946×640 and up |
| `tracker` | days to tick | `title`, `rows`, `cols` (a number or a list), `label_w` | 946×(65 per row) |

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
<!-- strong last line --><p class="close">One line worth quoting.</p>
<!-- side remark -->     <div class="note"><b>Good to know:</b> …</div>   (sources, prices, rules; not for warnings)
<!-- closing line -->    <div class="bar">Plain words, <b>then the point.</b></div>
<!-- worksheet box -->   <div class="card k ask"><h3>1. Question?</h3><p>Hint</p><div class="write" style="--n:4"></div></div>   (--n = lines at least)
<!-- 1–10 scale -->      <div class="scale"><i>1</i>…<i>10</i></div><div class="ends"><span>low end</span><span>high end</span></div>
<!-- what to say -->     <div class="says fill"><div class="say p"><small>The moment</small><p>“The words”</p><em>Tip</em></div>…</div>
<!-- big numbers -->     <div class="nums fill"><div class="card p"><b class="n">1 in 7</b><p>what it means</p><p class="src">Source, year</p></div>…</div>
<!-- case story -->      <div class="story fill"><div class="card k big"><small>BEFORE</small><h3>..</h3>…</div><i></i><div class="card y big">…</div><i></i><div class="card g big">…</div></div>
<!-- combination -->     <div class="mix"><div class="card wide pan"><h3><i>1</i>Heading</h3>…picture…<p class="last">One closing line.</p></div><div class="card k pan">…</div>…4–6</div>
<!-- letters, acronym --><div class="letters"><div><i>S</i><span><b>Stop.</b> What it means</span></div>…3–6</div>   (goes across in a wide panel)
<!-- section tab -->     <div class="card k tabbed"><span class="tab">THE PROBLEM</span>…</div>   (k, g or p)
<!-- icon row -->        <div class="irow"><div><icon name="clock" size="38"></icon><b>Title</b><p>line</p></div>…3–5</div>
<!-- feature tiles -->   <div class="tiles"><div><icon name="mail" size="32"></icon>Name</div>…5 or 10</div>
<!-- drawn screen -->    <div class="app"><aside><b>Name</b><span class="on">Menu</span>…</aside><div><div class="kpis"><div>Label<b>14</b></div>…4</div>…a chart shape, w 640…</div></div>
<!-- call to action -->  <div class="cta"><div><b>One line.</b></div><span>address</span></div>
<!-- which first -->     <div class="first fill"><div class="rank"><div style="--c:#B3261E"><icon name="shield-alert" size="38"></icon><div><small>NOW</small><b>Item</b><p>detail</p></div><i>Tag</i></div>…4</div><div class="mid"><icon name="arrow-right" size="46"></icon></div><div class="answer"><span class="tag1">START HERE</span><h3>..</h3><ul>…</ul><div class="act"><b>What to do today</b><br>…</div></div></div>
<!-- 12 months -->       <div class="months fill"><div class="mon"><h3>January<small>theme</small></h3><p class="top"><b>12</b><span>main item</span></p><p><b>24</b><span>item</span></p></div>…12</div>
<!-- awareness day -->   <div class="day"><div class="date"><b>10</b>OCTOBER</div><div><small>NAME OF THE DAY</small>“One question”</div></div>
<!-- source -->          <p class="src">Source: …, checked December 2026</p>
```

## Handwritten page
For `NAME-handwritten.html`. Copy `assets/examples/performance-anxiety-handwritten.html`; it uses everything below. These blocks belong only in the handwritten file.

| Tag | What it makes |
|---|---|
| `<page title="..." doodle="mic" say="“Line one.\|Line two.”">` | Drawing on the left, highlighted title (up to 28 letters), thought cloud on the right (2 lines, 16 letters each). Leave both out to get a normal title with `sub` |
| `<div class="nb"><div>…</div><div>…</div></div>` | Two columns. Odd numbers go left, even right. 4 or 5 `<section>` in each |
| `<section class="box k">` | Boxed section; add `k g y v` for the line colour. No class: no box |
| `<h3><i class="n y">1</i><mark class="y">Title</mark></h3>` | Number circle and highlighter. Colours `y b k g v`; change it for each section |
| `<mark class="g">words</mark>` | Highlighter on 1 to 3 key words, once or twice in a section |
| `<div class="pair"><section class="box key">…</section><div class="sticky"><pin/>…</div></div>` | Key idea and a pinned sticky note (up to 6 words) |
| `<table class="nt">` | Small table, coloured first column, up to 5 rows |
| `<div class="flow"><div><b>5 min</b>Breathe</div><arrow/>…</div>` | 3 or 4 steps in a row |
| `<div class="ticks"><p><tick/><span>…</span></p></div>` | Tick list |
| `<div class="swap"><p><s>old</s><arrow/><mark class="g">new</mark></p></div>` | Change this sentence to that one (up to 24 letters each side) |
| `<div class="take">` | Key Takeaways strip, after `nb`: 4 lines |
| `<doodle name="bulb" size="44" style="..."/>` | Drawing. Names: `bulb target mic mountain brain heart person water book clock star chat laptop plant moon coins people warning` |

Three drawings for these pages (they also work in Clean): `flowloop` (exactly 4 items, a loop), `hump` (exactly 3 items, with `x` and `y` axis names), `stairs` (3 to 5 items, easiest first). Keep a title to 12 letters and its text to 18.

Pen letters cover English, numbers, ₹ and common signs. Hindi and Marathi use the Kalam handwriting font.

## Layout recipes (4x5)
- **Talk or life topic:** hook → `g2 fill` (picture card | `col` with points and questions) → `g2` (where it helps | don't/say) → heading → `g4` uses → close.
- **Problem or condition:** hook → `g2 fill` (cycle | signs) → `g3` (what keeps it going, helps, doesn't) → steps → close.
- **Combination:** `mix` (wide panel | 2 | 2 | wide strip) → close. Shapes in a half panel: about 432×230; cycle with `"node_w":148,"node_h":60,"center_r":46`, four items; pyramid up to four levels; spectrum wide 900×142. Text on a mixed page: 220–320 words.
- **Model:** big shape full width → `g4` one card per part → `join` how to use it → limits note.
- **Comparison:** `vsrow fill` → `join` → note.
- **Plan:** 3 `phase` → `g2` (rhythm | formula) → bar.
- **Options:** `g3 ways` ×9–12 → choose bar → note.

## When it does not fit
Too full: cut the weakest bullet in each box, shorten to one line, drop a block, then split the page. Too empty: put `fill` on the main block, add `big`, enlarge the shape, or add the missing slot from the content sheet. A half-empty box next to a full one: swap `g2` for `g2w`/`g2n`.

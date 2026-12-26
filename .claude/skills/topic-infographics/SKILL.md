---
name: topic-infographics
description: Turns any topic into a deep, concise poster-style infographic (one page, a set, or a whole book with a one-page summary) as print-ready PDF and share-ready PNGs. Asks only for what is missing, plans the content, picks the right picture for the idea, builds it and checks the layout. Use whenever someone asks for an infographic, a one-pager, a cheat sheet, a visual summary, a "book in one page", a poster that explains something, a carousel-style explainer, a worksheet, tracker, decision tree, timeline, mind map or iceberg page, product one-pager or yearly roadmap, asks which infographic formats exist, wants a psychology or mental health days calendar or asks which awareness day is coming up and what to post, or says "make one like the Job Change page" or just gives a topic (Job Change, Sleep, Cash Flow, CBT) and wants it explained visually. Works for any subject and for English, Hindi or Marathi. Not for slide decks, ad creatives, or analysing or charting someone's own data.
---

# Topic infographics

One page that a busy person can read in two minutes and use the same day. The benchmark is the approved "Job Change" page (`assets/examples/practice-book.html`, page 4): it is not a list of facts about job change. It hands the reader a line to open with, a picture to draw, points to make, questions to ask, words to avoid, ways to use it and the limit of the advice. Match that depth on every topic.

## Steps

0. **Check the days ahead.** For anyone working in psychology or wellbeing, run `python3 <skill>/scripts/days.py` first. If a mental health day falls in the next 7 days, open your reply with it and offer a page (`references/days.md` has the wording, the sensitive-day rules and the year calendar).
1. **Ask** what is missing (below).
2. **Research** what you are not sure of.
3. **Fill the content sheet** (`references/depth.md`), before any design.
4. **Choose the format and layout** (`references/formats.md`, `references/components.md`).
5. **Write the pages file and build it.**
6. **Fix, look, fix.** Then deliver.

## 1. Ask

The topic alone is never enough to know the reader, and the reader decides everything on the page. So first look at what the person has already told you (this chat, files, earlier pages in the same set), then ask only for the rest, **in one short message, with your suggested answer beside each question**, so that "go" is a complete reply.

| Ask | Why it matters | Suggest if they don't mind |
|---|---|---|
| **Who will read it, and what should they do after?** | Job Change for a psychologist is "how to speak about it"; for an employee it is "how to decide". Different page. | The reader that best fits the topic, said plainly |
| **One page, or a set?** | A broad topic ("psychology", "marketing") on one page turns shallow | One page if it is one idea. For a broad topic, propose a list of pages plus a one-page summary |
| **Whose name, logo and colours?** | It is printed on every page | `yourcounselor` for their own work, else `neutral` |
| **Anything that must be in it?** | Their own method, offer, link, numbers, language, country | "Nothing extra", English, their country |

Also offer the **2 or 3 formats that suit the topic best**, one line each, your pick first (`references/formats.md` has all 44 and how to choose). "Go" means your pick.

Then add **at most one question that belongs to this topic**, only if its answer would change the page (a health topic: "for the public or for professionals?"; a price topic: "which city?"). Never ask about fonts, layout or size: those are your calls. Default size is 4:5 (`4x5`), good for phones and print; use `a4` if they mention printing or a book.

If everything is already known, or they said "just make it", don't ask. State your assumptions in one line and build. Pages in a running set inherit the earlier answers.

When the topic is broad, agree the page list first, and build 1 to 3 sample pages before the rest. Changing the look on 3 pages is cheap; on 60 it is not.

## 2. Research

- Look up anything that dates: prices, laws, statistics, product features, helplines. Prefer the official page. Write "about" and the month for prices, and a source line (`.src`) for statistics.
- If you could not check something, leave it out or tell the person in your reply. Don't put a guess in print: a poster gets shared without its caveats.
- Credit named models and their makers ("Eisenhower Matrix", "Kübler-Ross"). Say when a popular model is weakly supported.
- Use other people's infographics to learn structure only. Never reuse their wording, drawings, photos or brand.
- **Health, mind, law, money or safety topics** need a "look deeper / get help if" note. No promises of results, no diagnosing the reader, no doses, no client stories or testimonials. Crisis numbers only from an official or project-approved register (in the YourCounselor repo: `skill/clinical-assist/references/crisis-resources.md`); if none can be checked, write "contact your local emergency service".
- If the page recommends the publisher's own product, name real alternatives and say what the product does not do. It reads as a guide, not an advert.

## 3. Content sheet

Read `references/depth.md`. Decide the page type, then fill its slots with real sentences. If a slot would only hold filler, the topic is too broad or you need more research. This step is what separates a deep page from a pretty one, so don't skip it even for a quick request.

## 4. Picture and layout

Read `references/formats.md` to settle the format, then `references/components.md` for the tags. Pick **the picture that carries the idea** first: overlap → venn, loop → cycle, layers → rings, stages → drums or curve, two forces → matrix, two options → versus, hidden causes → iceberg, yes/no choices → tree, degrees → spectrum, a gap to cross → bridge. Then arrange the other blocks around it. In a set, vary the shape from page to page, but keep the header, footer, colours and box labels the same.

## 5. Build

Write `pages.html` with one `<page>` per page, in a working folder outside this skill:

```html
<page title="Job Change" sub="How to speak about it, so people come before the crisis">
  ...blocks from references/components.md...
</page>
```

```bash
python3 <skill>/scripts/build.py pages.html --out out --brand yourcounselor --size 4x5
```

- `--icons "money save"` finds icon names (about 2,500 available).
- `--book "Book title"` prints in the footer; `--first 12` sets the first page number; `--lang hi` for Hindi, `mr` for Marathi.
- New brand: copy `assets/brands/neutral.json` next to your pages file, change name, logo (a file beside it) and colours, and pass its path. Dark, deep, primary and accent all carry white text; the script warns if one is too light.
- It needs Playwright with Chromium (Python or Node). Without it you still get the HTML file; say so rather than claiming a PDF.

## 6. Fix, look, fix

The script prints `FIX` (overflow, overlap, tiny text) and `LOOK` (empty space, long title, too thin, too full). Clear every FIX. Judge each LOOK.

Then **open every PNG and look at it**. The checker cannot see whether a page is dull, wrong or confusing. Ask:

- Can I say the page's one idea after five seconds?
- Could the reader use something from it today, without searching further?
- Is each line specific to this topic? Swap the topic name for another; if the line still works, rewrite it.
- Any fact I didn't check? Any promise, jargon or unkind phrase?
- Is there a clear path for the eye, with no crowded corner or hollow box?

When a page doesn't fit, cut words before shrinking type. When it looks hollow, add substance or merge boxes; never pad.

## Deliver

Send the PDF, and the PNGs if they will post it. The `-share.html` file works offline and is only needed on request. In the reply give: what each page shows (briefly), the assumptions you made, and anything they should check before publishing (prices, laws, expert review). Keep `pages.html`: edits start from it.

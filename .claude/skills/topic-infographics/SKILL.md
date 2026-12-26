---
name: topic-infographics
description: Turns any topic into a deep, concise poster-style infographic (one page, a set, or a whole book with a one-page summary) as print-ready PDF and share-ready PNGs. Confirms the points first, picks the best format or combination of formats, builds it, and has the content reviewed before delivery. Use whenever someone asks for an infographic, one-pager, cheat sheet, visual summary, "book in one page", explainer poster or carousel, worksheet, tracker, decision tree, timeline, mind map, product one-pager or yearly roadmap, asks which infographic format suits a topic, wants an infographic reviewed or fact-checked, wants a psychology or mental health days calendar or asks which awareness day is coming up, or says "make one like the Job Change page" or just gives a topic (Job Change, Sleep, Cash Flow, CBT) and wants it explained visually. Works for any subject and for English, Hindi or Marathi. Not for slide decks, ad creatives, or analysing or charting someone's own data.
---

# Topic infographics

One page that a busy person can read in two minutes and use the same day. The benchmark is the approved "Job Change" page (`assets/examples/practice-book.html`, page 4): it is not a list of facts about job change. It hands the reader a line to open with, a picture to draw, points to make, questions to ask, words to avoid, ways to use it and the limit of the advice. Match that depth on every topic.

## Steps

0. **Check the days ahead.** For anyone working in psychology or wellbeing, run `python3 <skill>/scripts/days.py` first. If a mental health day falls in the next 7 days, open your reply with it and offer a page (`references/days.md` has the wording, the sensitive-day rules and the year calendar).
1. **Choose the format** (one, or a combination) with the format chooser.
2. **Confirm**: one short message with the points, the format and what is missing.
3. **Research** what you are not sure of.
4. **Fill the content sheet** (`references/depth.md`), before any design.
5. **Build**, then fix, look, fix.
6. **Review** with the content reviewer, correct, then deliver.

## The helpers
| Helper | File | When |
|---|---|---|
| **Format chooser** | `agents/format-chooser.md` | Before the confirm message. Splits the topic into parts and decides: one format, a combination on one page, or a set |
| **Content reviewer** | `agents/content-reviewer.md` | After the page builds with no FIX, before the person sees it |

**How to run them.** If you can start separate agents, run the reviewer as one: it has not seen your reasoning, so it catches what you no longer notice. Tell it to read its file, and give it exactly the inputs listed at the top of that file, with full paths. The chooser is quick, so do it yourself by following its file; use a separate agent only for a large set. If you cannot start agents, do both yourself, one after the other, and for the review read the PNG and text afresh as if someone else made them.

**On their own.** "Which format suits this topic?" → run only the chooser and answer in plain words. "Check this infographic" → run only the reviewer on what they gave you, and report; change the page only if they ask.

## Confirm

The topic alone doesn't tell you the reader, and the reader decides everything on the page. Look first at what the person has already said (this chat, files, earlier pages in the set). Then send **one short message**, under 120 words, so that "go" is a complete reply:

> **I'll cover:** 1. When stress helps and when it freezes · 2. Why the mind goes blank · 3. What holds marks up · 4. What to say instead · 5. What to do in the hall · 6. The night before
> **Format:** a combination, six small pictures on one page, because each part has a different shape. Backup: one big loop.
> **One question:** Is this for parents or students? I suggest parents.
> Say "go", or tell me what to change.

- **Points:** 3 to 6, each specific to this topic. They are a promise; the reviewer checks them.
- **Format:** the chooser's pick with its reason in plain words, and one backup. Never a list of format names.
- **Questions:** two at most, each with your suggested answer, and only when the answer changes the page. Choose from: who reads it and what they should do after · one page or a set · something that must be in it (their method, offer, link, city, language). If nothing is unclear, write "Anything to add?" instead.
- State name, logo and colours as an assumption (`yourcounselor` for their own work, else `neutral`), in a few words. Never ask about fonts, layout or size: those are your calls. Size is `4x5`; use `a4` for printing or a book.
- If you truly don't know the topic (their own method, a local scheme), say so and ask for a link, file or three lines about it. Don't guess.

**Don't stop to confirm** when they said "just make it", already gave points and reader, or the page belongs to an agreed set. State your assumptions in one line and build.

When the topic is broad, agree the page list first, and build 1 to 3 sample pages before the rest. Changing the look on 3 pages is cheap; on 60 it is not.

## Research

- Look up anything that dates: prices, laws, statistics, product features, helplines. Prefer the official page. Write "about" and the month for prices, and a source line (`.src`) for statistics.
- If you could not check something, leave it out or tell the person in your reply. Don't put a guess in print: a poster gets shared without its caveats.
- Credit named models and their makers ("Eisenhower Matrix", "Kübler-Ross"). Say when a popular model is weakly supported.
- Use other people's infographics to learn structure only. Never reuse their wording, drawings, photos or brand.
- **Health, mind, law, money or safety topics** need a "look deeper / get help if" note. No promises of results, no diagnosing the reader, no doses, no client stories or testimonials. Crisis numbers only from an official or project-approved register (in the YourCounselor repo: `skill/clinical-assist/references/crisis-resources.md`); if none can be checked, write "contact your local emergency service".
- If the page recommends the publisher's own product, name real alternatives and say what the product does not do. It reads as a guide, not an advert.

## Content sheet

Read `references/depth.md`. Decide the page type, then fill its slots with real sentences. If a slot would only hold filler, the topic is too broad or you need more research. This step is what separates a deep page from a pretty one, so don't skip it even for a quick request.

## Picture and layout

Follow the chooser's plan; `references/components.md` has the tags. **Single format:** start from the picture that carries the idea: overlap → venn, loop → cycle, layers → rings, stages → drums or curve, two forces → matrix, two options → versus, hidden causes → iceberg, yes/no choices → tree, degrees → spectrum, a gap to cross → bridge. Then arrange the other blocks around it. **Combination:** a `mix` of 4 to 6 numbered panels with a different picture in each; start from `assets/examples/combination.html`. In a set, vary the shape from page to page, but keep the header, footer, colours and box labels the same.

## Build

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

## Fix, look, fix

The script prints `FIX` (overflow, overlap, tiny text) and `LOOK` (empty space, long title, too thin, too full). Clear every FIX. Judge each LOOK.

Then **open every PNG and look at it**. The checker cannot see whether a page is dull, wrong or confusing. Ask:

- Can I say the page's one idea after five seconds?
- Could the reader use something from it today, without searching further?
- Is each line specific to this topic? Swap the topic name for another; if the line still works, rewrite it.
- Any fact I didn't check? Any promise, jargon or unkind phrase?
- Is there a clear path for the eye, with no crowded corner or hollow box?

Then run the **content reviewer** (see The helpers). Give it the agreed points and what you looked up.

- Correct every FIX, take the BETTER lines you agree with, rebuild, and look again.
- If you changed facts or safety wording, have it check once more. Two rounds is the limit; tell the person about anything still open.
- If you think a finding is wrong, check the source rather than obeying or ignoring it.

When a page doesn't fit, cut words before shrinking type. When it looks hollow, add substance or merge boxes; never pad.

## Deliver

Send the PDF, and the PNGs if they will post it. The `-share.html` file works offline and is only needed on request. In the reply give: what each page shows (briefly), the assumptions you made, what the reviewer corrected (one line), and what is still open: facts not checked, prices, laws, and which expert should see it. Never write "reviewed by an expert": the reviewer is an AI. Keep `pages.html`: edits start from it.

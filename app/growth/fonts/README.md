Fonts for the free-guide PDFs (`app/growth/guide_render.py`). All are free to use, embed and redistribute under the
SIL Open Font License 1.1, downloaded from Google Fonts (the Nunito files are the same ones the app bundles in
`mobile/assets/fonts`, licence in `mobile/assets/fonts/OFL.txt`).

| Files | Family | Used by |
|---|---|---|
| `Inter-*.ttf` | Inter (rsms/inter) | Clean look, body text |
| `Poppins-*.ttf` | Poppins (Indian Type Foundry; Latin + Devanagari) | Clean and Bold looks |
| `Kalam-*.ttf` | Kalam (Indian Type Foundry; Latin + Devanagari) | Notebook look, handwritten parts |
| `Fraunces-Bold.ttf` | Fraunces | Bold look, headings |
| `Nunito-ExtraBold.ttf`, `NunitoSans-*.ttf` | Nunito, Nunito Sans | Calm look |
| `NotoSansDevanagari-*.ttf`, `NotoSerifDevanagari-Bold.ttf` | Noto (Google) | Hindi text in every look |
| `NotoSans{Tamil,Telugu,Kannada,Malayalam,Gujarati,Gurmukhi,Bengali,Oriya,Arabic}-{Regular,Bold}.ttf` | Noto (Google; Debian `fonts-noto-core` 20201225) | Reel captions in those languages (Urdu and Arabic use Noto Sans Arabic) |

The regional fonts (added 25 December 2026 for the 16 script languages) are used by reel captions (libass reads this
folder). Free guides in those languages are not switched on yet (see `LANGUAGES` in `app/growth/guide_render.py`).

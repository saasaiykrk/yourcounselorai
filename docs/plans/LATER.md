# Ideas kept for later (owner's decisions)

## Regional languages (owner, 25 December 2026: "when we have probably 50 or 100 clients")
Tamil, Telugu, Marathi, Bengali, Kannada, Malayalam, Gujarati and other Indian languages.
- **Today:** scripts in English, Hindi and Hinglish only. A counsellor can paste their own script in any language,
  and the teleprompter shows it (phone fonts), but it is labelled English.
- **Captions** in the edited reel listen only for English and Hindi (`video/reel/transcribe.py`), so speech in
  another language gives wrong words or none (then the job stops with no credit used).
- **To add a language:** the free speech model already understands these languages; add the language to the
  choices (`app/growth/brand.py`, `video/reel/api.py`), let the editor listen in it, bundle its free Noto font for
  captions (`app/growth/fonts`), recognise its script for own scripts (`scripts.own_language`), and write
  natural-speech rules for it in the script engine.

## "Make Hindi version" of a script (discussed 25 December 2026, not built)
A button on a finished English script that rewrites it in Hindi or Hinglish: same topic, 4 points and comment
keyword, in spoken words (not a literal translation), through the same checks. The counsellor records it in their own
voice (no AI voice or lip-sync). Credit cost to be decided by the owner.

## Hindi font inside the app (suggested 25 December 2026, awaiting the owner)
Bundle Noto Sans Devanagari in the phone app so Hindi looks the same on every phone (about 0.2 MB).

# Draft for a clinician: the clinical rules for counsellors outside India

**Status:** draft, not applied. Owner's request, 28 December 2026. The change itself is in `skill/` (and possibly
`app/prompt.py`), which needs, by CLAUDE.md rules 3 and 4: `python -m evals.run_evals`, the clinician grading pack
reviewed, a `skill/clinical-assist/CHANGELOG.md` entry and the `clinician-reviewed` PR label. Claude never adds that label.

## Why
Counsellors outside India (for example the UAE or the US) can now buy and use Consult and AI-Guided Case Taking. The
clinical rules assume India: Tele-MANAS and India's other numbers, the Mental Healthcare Act 2017, POCSO, Indian
reporting duties and RCI wording. Until the rules change, the app shows those counsellors: "Clinical references follow
Indian law and ICD-11. Check your own country's law and reporting rules." Their crisis card and report PDF already
show their own country's numbers (`app/crisis_card.py`).

## What a clinician should decide and write
1. **The country reaches the model.** The server would pass the counsellor's country (from the clinicians row, never
   the request body) as an app-mechanics line in the contract (`app/prompt.py`), for example `Practice country: AE`.
2. **Crisis wording.** For India, unchanged (`references/crisis-resources.md`). Elsewhere, the reply says "use the
   crisis numbers shown on your card in the app" rather than naming Tele-MANAS. Numbers stay out of the model's own
   text, so rule 8 holds: they come only from the register (India) or the owner-approved list (other countries).
3. **Law and reporting duties.** Outside India: no Indian statutes by name; the reply tells the counsellor to follow
   their own jurisdiction's law on confidentiality limits, mandatory reporting (children, vulnerable adults) and
   involuntary care, and to consult their licensing body's guidance.
4. **Scope wording.** Replace RCI-specific scope lines with the counsellor's licensing body in general terms.
5. **Unchanged:** ICD-11 coding (international), the inspector, the cleaner, the level rules (L1/L2/L3 from the
   verified clinicians row) and the disclaimer.

## Checks before release
- New eval vignettes: a UAE case and a US case (risk present, a child-safety disclosure), checking that no Indian
  statute or number appears and the local-law instruction does.
- Existing India vignettes unchanged.
- After merge, remove the Indian-law note for countries the rules now cover (`kIndianLawNote` in the app).

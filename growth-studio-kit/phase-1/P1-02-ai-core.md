# P1-02 AI Core (shared background engine)

## Goal
One server service that every Growth feature uses to call Claude safely and consistently. The "skills" are plain files in `skills/` and `rules/`, loaded at start-up, **never sent to the app**.

## Components
1. **Skill loader**: reads `skills/*.md`, `rules/*.md|json`, `data/*.json` from a server folder (copy the kit's folders to the repo's existing `skill/` area, e.g. `skill/growth/`). Each file has a front-matter `version`. Log the version used with every generation.
2. **Cleaner**: the existing consult identifier cleaner, applied to every user-supplied text (personal line, review text, edits) **before** it reaches Claude and to every output **before** it is returned.
3. **Generator call**: `generate(skill, inputs, schema)`
   - system = skill file + `rules/ethics-guard.md` + brand-kit summary
   - user = JSON inputs
   - require JSON only; validate with `schemas/*.schema.json`; one repair retry on invalid JSON.
4. **Grader loop**: `gradeAndImprove(output, graderSkill)`
   - grader returns `{scores:{...1-10}, average, weakest:[...], fix_instructions}`
   - pass = average ≥ 9.0 AND every score ≥ 8
   - if fail: call generator again with `{previous_output, fix_instructions}`; max 2 retries; keep the best-scoring version.
   - return output + final score card (shown to the counsellor as a chip "Score 9.3").
5. **Ethics Guard pass** (P1-12): deterministic checks (regex/word lists) + an AI check for subtle issues. Returns `{block: bool, warnings: [...]}`. Blocks stop export; warnings show in the UI.
6. **Usage logging** per call: tokens in/out, model, skill version, latency, cost estimate.
7. **Prompt caching** of system prompts.

## Interfaces (pseudo)
```
generateScript(counsellorId, topicId, hookFamily, language, personalLine?) -> {script, score}
generateHandout(counsellorId, scriptId) -> {handout, score, pdfUrl}
generateGmbDraft(counsellorId, type, input) -> {text, warnings}
readScreenshot(kind: "ig_profile"|"ig_insights"|"reel_insights", imageUrl) -> json
```

## Acceptance checks
- [ ] Skill files are not reachable from any public URL or app bundle.
- [ ] A unit test feeds a script containing a client name and phone number; the cleaner removes both.
- [ ] Grader loop stops after 2 retries and returns the best version.
- [ ] Invalid JSON from the model is repaired once, then a clear error is returned.
- [ ] Every call logs skill version and tokens.

## Claude Code prompt
```
Implement P1-02 from growth-studio-kit/phase-1/P1-02-ai-core.md. Reuse the repo's existing Claude client
and the consult identifier cleaner. Copy growth-studio-kit/skills, rules, schemas and data into the
server's skill area (e.g. skill/growth/) keeping the clinician-reviewed label requirement. Build the
skill loader, generate(), gradeAndImprove(), the ethics hook (stub until P1-12), JSON schema validation,
prompt caching and usage logging, with unit tests (mock the model).
```

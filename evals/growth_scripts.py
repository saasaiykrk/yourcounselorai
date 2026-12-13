"""
Growth Studio script evaluation (growth-studio-kit/phase-1/P1-04 acceptance): writes 20 sample scripts across 4
specialties with the real model, through the same AI core the app uses (Ethics Guard + grader loop), and prints each
score. Pass: every sample valid and average >= 9.0. Real model; needs keys:

    ANTHROPIC_API_KEY=… CLAUDE_MODEL=… python -m evals.growth_scripts            (or --provider gemini)

Nothing is stored. The sample counsellor is fictional.
"""
from __future__ import annotations

import argparse
import statistics
import time

from app.growth import core, scripts, topics as topic_bank
from evals.models import model_from_env

BRAND = {"display_name": "Asha Verma, Counselling Psychologist", "qualification": "M.A. Counselling Psychology",
         "city": "Pune", "languages": ["en", "hinglish"], "tone": "warm", "offer": "Free 15-minute discovery call",
         "whatsapp": "+919800000000"}
SPECIALTIES = ("relationship", "counselling", "career", "child_adolescent")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="anthropic", choices=("anthropic", "gemini"))
    ap.add_argument("--per-specialty", type=int, default=5)
    args = ap.parse_args()
    ai = core.GrowthAI(model_from_env(args.provider))
    bank = list(topic_bank.bank().values())
    averages, failures = [], 0
    for spec in SPECIALTIES:
        for t in [t for t in bank if t.specialty_id == spec][: args.per_specialty]:
            hook = t.hook_families[0]
            inputs = scripts.generation_inputs(t, hook_family=hook, language="en", length_seconds=40,
                                               personal_line=None, taken_keywords=[])
            started = time.monotonic()
            try:
                gen = ai.produce("script-engine", "script-grader", inputs, "script", kind="script",
                                 guard_fields=scripts.guard_fields, brand=BRAND, sensitive=t.sensitive,
                                 hook_family=hook, language="en",
                                 extra_check=lambda s, t=t, hook=hook: scripts.extra_problems(s, t, [], hook, "en"))
            except core.GrowthAIError as e:
                failures += 1
                print(f"{t.id:8} FAILED  {e.message}")
                continue
            avg = core._average(gen.score)
            averages.append(avg)
            print(f"{t.id:8} {avg:4.1f}  tries {gen.attempts}  {time.monotonic() - started:5.1f}s  "
                  f"{gen.output['keyword']:10} {t.title[:50]}")
    mean = statistics.mean(averages) if averages else 0
    print(f"\n{len(averages)} scored, {failures} failed, mean {mean:.2f} (target >= 9.0)")
    return 0 if not failures and mean >= core.PASS_AVERAGE else 1


if __name__ == "__main__":
    raise SystemExit(main())

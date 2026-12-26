"""Own AI keys (BYOK Scale): a Google Gemini key only (owner, 26 Dec 2026). Stdlib only."""
import unittest

from app import ai_models, byok


class GeminiError(RuntimeError):
    """Same name and shape as app.gemini_client.GeminiError (that module needs httpx; this file is stdlib only)."""

    def __init__(self, status, reason):
        super().__init__(f"Gemini {status}: {reason}"[:300])
        self.status = status

GEMINI_KEY = "AIza" + "S" * 35
ANTHROPIC_KEY = "sk-ant-api03-" + "x" * 80 + "AbCd"


class ProviderTests(unittest.TestCase):
    def test_the_key_says_which_provider_it_is_for(self):
        self.assertEqual(byok.provider_of(GEMINI_KEY), "gemini")
        self.assertEqual(byok.provider_of(ANTHROPIC_KEY), "anthropic")
        self.assertIsNone(byok.provider_of("hello"))
        self.assertIsNone(byok.provider_of("AIza short"))

    def test_only_a_gemini_key_looks_right(self):
        self.assertTrue(byok.looks_like_key(GEMINI_KEY))
        self.assertFalse(byok.looks_like_key(ANTHROPIC_KEY), "Gemini keys only (owner, 26 Dec 2026)")
        for bad in ("", "AIza", "sk-ant-", "AIza" + "S" * 20 + " " + "S" * 14, "sk-" + "x" * 50, "AIza" + "é" * 35):
            self.assertFalse(byok.looks_like_key(bad), bad)

    def test_a_gemini_key_writes_with_the_approved_gemini_model(self):
        gemini = next(m["id"] for m in ai_models.APPROVED if m["provider"] == "gemini")
        self.assertEqual(byok.model_for(GEMINI_KEY, "claude-pinned"), gemini)
        self.assertIn(byok.model_for(GEMINI_KEY, "x"), {m["id"] for m in ai_models.APPROVED},
                      "only a model on the approved list (CLAUDE.md rule 3)")

    def test_gemini_errors_become_clear_reasons_that_name_google(self):
        for status, reason, code in ((400, "API key not valid. Please pass a valid API key.", "invalid_key"),
                                     (401, "unauthenticated", "invalid_key"),
                                     (403, "permission denied", "no_access"),
                                     (404, "model not found", "no_access"),
                                     (429, "Resource has been exhausted (e.g. check quota).", "rate_limited"),
                                     (400, "Billing is not enabled for this project", "insufficient_balance"),
                                     (503, "unavailable", "provider_error")):
            e = byok.map_error(GeminiError(status, reason))
            self.assertEqual(e.code, code, (status, reason))
            self.assertNotIn("Anthropic", e.message, code)
            self.assertNotIn(GEMINI_KEY, e.message)

    def test_messages_name_google(self):
        self.assertIn("Google", byok.ByokError("invalid_key").message)
        self.assertIn("aistudio.google.com", byok.ByokError("insufficient_balance").message)
        for code in byok.ByokError.MESSAGES:
            self.assertTrue(byok.ByokError(code).message)

    def test_a_gemini_key_is_checked_with_google_without_tokens(self):
        seen = []

        class FakeClient:
            def __init__(self, key, model):
                seen.append((key, model))

            def check(self):
                raise GeminiError(400, "API key not valid.")
        orig = byok._gemini_client
        byok._gemini_client = FakeClient
        try:
            with self.assertRaises(byok.ByokError) as ctx:
                byok.check_key(GEMINI_KEY, "claude-pinned")
        finally:
            byok._gemini_client = orig
        self.assertEqual(ctx.exception.code, "invalid_key")
        self.assertEqual(seen, [(GEMINI_KEY, byok.model_for(GEMINI_KEY, "claude-pinned"))])

    def test_the_safety_tip_is_in_the_default_instructions(self):
        from app import billing
        text = billing.DEFAULT_CONFIG["plans"]["byok_scale"]["instructions"]
        self.assertIn("aistudio.google.com", text)
        self.assertIn("spend", text.lower())
        self.assertNotIn("anthropic", text.lower())

    def test_settings_saved_with_the_old_anthropic_only_text_get_the_new_text(self):
        from app import billing
        old = ("Create a key at console.anthropic.com → API keys, then paste it here. Your key is checked, "
               "stored encrypted and never shown again.")
        out = billing.validate({"plans": {"byok_scale": {"instructions": old}}})
        self.assertEqual(out["plans"]["byok_scale"]["instructions"],
                         billing.DEFAULT_CONFIG["plans"]["byok_scale"]["instructions"])
        mine = billing.validate({"plans": {"byok_scale": {"instructions": "My own words."}}})
        self.assertEqual(mine["plans"]["byok_scale"]["instructions"], "My own words.", "an admin's own text stays")


if __name__ == "__main__":
    unittest.main()

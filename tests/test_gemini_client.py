"""The optional Gemini client against a fake Gemini server (httpx MockTransport): the tool loop,
blocked replies, cut-offs, structured JSON, usage names, errors that never carry the key, and that
the app still defaults to Anthropic."""
import importlib.util
import json
import os
import unittest
from pathlib import Path
from unittest import mock

HAVE = importlib.util.find_spec("httpx") is not None
if HAVE:
    import httpx

    from app.gemini_client import GeminiClient, GeminiError, ServiceIdentityAuth, _schema
    from app.pipeline import TOOLS

KEY = "AIza-test-" + "k" * 30


def reply(parts, finish="STOP", usage=None):
    return {"candidates": [{"content": {"role": "model", "parts": parts}, "finishReason": finish}],
            "usageMetadata": usage or {"promptTokenCount": 100, "candidatesTokenCount": 20}}


class FakeGemini:
    def __init__(self, responses, status=200):
        self.responses, self.status, self.requests = list(responses), status, []

    def handler(self, request):
        self.requests.append(request)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "API key not valid."}})
        return httpx.Response(200, json=self.responses.pop(0))

    def body(self, i):
        return json.loads(self.requests[i].content)


@unittest.skipUnless(HAVE, "httpx not installed")
class GeminiClientTests(unittest.TestCase):
    def client(self, fake):
        return GeminiClient(KEY, "gemini-test", transport=httpx.MockTransport(fake.handler), sleep=lambda s: None)

    def test_tool_loop_sends_the_model_turn_back_and_returns_only_the_final_text(self):
        signed = {"functionCall": {"name": "icd11_lookup", "args": {"query": "panic disorder"}},
                  "thoughtSignature": "sig-abc"}
        fake = FakeGemini([reply([{"text": "Let me check. "}, signed]),
                           reply([{"text": "thinking…", "thought": True}, {"text": "MODE: C | Final"}])])
        seen = []
        r = self.client(fake).run(["SKILL", "ADDENDUM"], [{"role": "user", "content": "34F panic"}], TOOLS,
                                  lambda name, args: seen.append((name, args)) or "6B01 — Panic disorder")
        self.assertEqual(r.text, "MODE: C | Final", "preamble and thoughts are not part of the reply")
        self.assertEqual(seen, [("icd11_lookup", {"query": "panic disorder"})])
        self.assertEqual(r.tool_calls, [{"name": "icd11_lookup", "input": {"query": "panic disorder"}}])
        first, second = fake.body(0), fake.body(1)
        self.assertEqual([p["text"] for p in first["systemInstruction"]["parts"]], ["SKILL", "ADDENDUM"])
        self.assertEqual({d["name"] for d in first["tools"][0]["functionDeclarations"]}, {"get_card", "icd11_lookup"})
        self.assertIn(signed, second["contents"][1]["parts"], "the signed model turn goes back unchanged")
        self.assertEqual(second["contents"][2]["parts"][0]["functionResponse"],
                         {"name": "icd11_lookup", "response": {"result": "6B01 — Panic disorder"}})
        self.assertEqual(r.usage["input_tokens"], 200)

    def test_the_key_goes_in_a_header_never_the_url(self):
        fake = FakeGemini([reply([{"text": "ok"}])])
        self.client(fake).run("S", [{"role": "user", "content": "x"}], [], lambda *a: "")
        req = fake.requests[0]
        self.assertEqual(req.headers["x-goog-api-key"], KEY)
        self.assertNotIn(KEY, str(req.url))
        self.assertTrue(str(req.url).endswith("/models/gemini-test:generateContent"))

    def test_history_roles_map_to_gemini_roles(self):
        fake = FakeGemini([reply([{"text": "ok"}])])
        self.client(fake).run("S", [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"},
                                    {"role": "user", "content": "c"}], [], lambda *a: "")
        self.assertEqual([c["role"] for c in fake.body(0)["contents"]], ["user", "model", "user"])

    def test_a_blocked_reply_delivers_nothing(self):
        for resp in (reply([], finish="SAFETY"), {"promptFeedback": {"blockReason": "SAFETY"}}, {"candidates": []}):
            fake = FakeGemini([resp])
            r = self.client(fake).run("S", [{"role": "user", "content": "x"}], TOOLS, lambda *a: "")
            self.assertEqual(r.text, "", resp)

    def test_a_cut_off_reply_is_counted(self):
        fake = FakeGemini([reply([{"text": "half a tab"}], finish="MAX_TOKENS")])
        r = self.client(fake).run("S", [{"role": "user", "content": "x"}], [], lambda *a: "")
        self.assertEqual(r.usage["max_tokens_stops"], 1)

    def test_usage_uses_the_same_names_as_the_claude_client(self):
        fake = FakeGemini([reply([{"text": "ok"}], usage={"promptTokenCount": 1000, "cachedContentTokenCount": 800,
                                                          "candidatesTokenCount": 50, "thoughtsTokenCount": 150})])
        r = self.client(fake).run("S", [{"role": "user", "content": "x"}], [], lambda *a: "")
        self.assertEqual((r.usage["input_tokens"], r.usage["cache_read_input_tokens"], r.usage["output_tokens"]),
                         (200, 800, 200))

    def test_structured_json(self):
        schema = {"type": "object", "additionalProperties": False,
                  "properties": {"status": {"type": "string", "enum": ["ask", "ready"]},
                                 "items": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                                      "properties": {"f": {"type": "string"}}}}},
                  "required": ["status"]}
        fake = FakeGemini([reply([{"text": '{"status": "ready"}'}]), reply([{"text": "not json"}]),
                           reply([], finish="SAFETY")])
        c = self.client(fake)
        self.assertEqual(c.run_structured("S", "u", schema)[0], {"status": "ready"})
        sent = fake.body(0)["generationConfig"]
        self.assertEqual(sent["responseMimeType"], "application/json")
        self.assertNotIn("additionalProperties", json.dumps(sent["responseSchema"]), "Gemini rejects it")
        self.assertEqual(sent["responseSchema"]["properties"]["status"]["enum"], ["ask", "ready"])
        self.assertIsNone(c.run_structured("S", "u", schema)[0])
        self.assertIsNone(c.run_structured("S", "u", schema)[0])

    def test_errors_are_raised_without_the_key_and_busy_is_retried(self):
        fake = FakeGemini([], status=400)
        with self.assertRaises(GeminiError) as cm:
            self.client(fake).run("S", [{"role": "user", "content": "x"}], [], lambda *a: "")
        self.assertNotIn(KEY, str(cm.exception))
        self.assertIn("400", str(cm.exception))
        busy = FakeGemini([reply([{"text": "ok"}])])
        calls = {"n": 0}

        def flaky(request):
            calls["n"] += 1
            return httpx.Response(503, json={}) if calls["n"] == 1 else busy.handler(request)
        waits = []
        c = GeminiClient(KEY, "gemini-test", transport=httpx.MockTransport(flaky), sleep=waits.append)
        self.assertEqual(c.run("S", [{"role": "user", "content": "x"}], [], lambda *a: "").text, "ok")
        self.assertEqual(waits, [5], "waits before trying again")

    def test_quota_errors_are_retried_with_googles_wait_then_given_up(self):
        calls, waits = {"n": 0}, []

        def limited(request):
            calls["n"] += 1
            return httpx.Response(429, headers={"retry-after": "7"}, json={"error": {"message": "quota"}})
        c = GeminiClient(KEY, "gemini-test", transport=httpx.MockTransport(limited), sleep=waits.append)
        with self.assertRaises(GeminiError) as cm:
            c.run("S", [{"role": "user", "content": "x"}], [], lambda *a: "")
        self.assertEqual((cm.exception.status, calls["n"], waits), (429, 4, [7.0, 7.0, 7.0]))

    def test_key_check_reads_the_model_without_using_tokens(self):
        from app.ai_settings import AiSettingsError, check_key
        seen = []

        def ok(request):
            seen.append((request.method, request.url.path))
            return httpx.Response(200, json={"name": "models/gemini-3.8-flash"})
        check_key("gemini", KEY, transport=httpx.MockTransport(ok))
        self.assertEqual(seen, [("GET", "/v1beta/models/gemini-3.8-flash")])
        for status, code in ((400, "key_rejected"), (403, "key_rejected"), (503, "provider_error")):
            with self.assertRaises(AiSettingsError) as cm:
                check_key("gemini", KEY, transport=httpx.MockTransport(lambda r, s=status: httpx.Response(s, json={})))
            self.assertEqual(cm.exception.code, code)
            self.assertNotIn(KEY, cm.exception.message)

    def test_schema_cleaning_keeps_everything_else(self):
        self.assertEqual(_schema({"type": "object", "additionalProperties": False, "$schema": "x",
                                  "properties": {"a": {"type": "string", "default": "z"}}}),
                         {"type": "object", "properties": {"a": {"type": "string"}}})

    # --- keyless: Vertex AI as the server's own Google identity -----------------------------------
    def keyless(self, fake, fetch=None, clock=None):
        tokens = iter(["tok-1", "tok-2", "tok-3"])
        ident = ServiceIdentityAuth(fetch=fetch or (lambda: (next(tokens), 3600)), clock=clock or (lambda: 0.0))
        return GeminiClient(None, "gemini-3.8-flash", transport=httpx.MockTransport(fake.handler),
                            sleep=lambda s: None, vertex=("yc-ai", "global"), identity=ident)

    def test_keyless_calls_vertex_with_a_short_lived_token_and_no_key(self):
        fake = FakeGemini([reply([{"text": '{"a": 1}'}])])
        out, _ = self.keyless(fake).run_structured("SYS", "USER", {"type": "object"})
        self.assertEqual(out, {"a": 1})
        req = fake.requests[0]
        self.assertEqual(str(req.url), "https://aiplatform.googleapis.com/v1/projects/yc-ai/locations/global"
                                       "/publishers/google/models/gemini-3.8-flash:generateContent")
        self.assertEqual(req.headers["authorization"], "Bearer tok-1")
        self.assertNotIn("x-goog-api-key", req.headers, "no API key exists in keyless mode")

    def test_a_regional_location_uses_the_regional_host(self):
        fake = FakeGemini([reply([{"text": "{}"}])])
        ident = ServiceIdentityAuth(fetch=lambda: ("t", 3600))
        GeminiClient(None, "m", transport=httpx.MockTransport(fake.handler), vertex=("p", "asia-south1"),
                     identity=ident).run_structured("s", "u", {"type": "object"})
        self.assertTrue(str(fake.requests[0].url).startswith(
            "https://asia-south1-aiplatform.googleapis.com/v1/projects/p/locations/asia-south1/"))

    def test_the_token_is_reused_until_shortly_before_it_expires(self):
        now = [0.0]
        fake = FakeGemini([reply([{"text": "{}"}]) for _ in range(3)])
        c = self.keyless(fake, clock=lambda: now[0])
        for t in (0, 3000, 3500):
            now[0] = t
            c.run_structured("s", "u", {"type": "object"})
        self.assertEqual([r.headers["authorization"] for r in fake.requests],
                         ["Bearer tok-1", "Bearer tok-1", "Bearer tok-2"], "renewed 2 minutes before the hour")

    def test_the_token_comes_from_the_metadata_server_without_a_proxy(self):
        seen = []

        def meta(request):
            seen.append(request)
            return httpx.Response(200, json={"access_token": "ya29.meta", "expires_in": 3599, "token_type": "Bearer"})
        ident = ServiceIdentityAuth(transport=httpx.MockTransport(meta))
        self.assertEqual(ident.token(), "ya29.meta")
        self.assertEqual(seen[0].headers["metadata-flavor"], "Google")
        self.assertEqual(seen[0].url.host, "metadata.google.internal")

    def test_no_identity_is_a_clear_error_and_never_a_key(self):
        bad = ServiceIdentityAuth(transport=httpx.MockTransport(lambda r: httpx.Response(404)))
        with self.assertRaises(GeminiError) as cm:
            bad.token()
        self.assertIn("Google identity", str(cm.exception))
        with self.assertRaises(GeminiError):
            self.keyless(FakeGemini([])).check()

    def test_schema_uses_gemini_forms_for_null_and_choices(self):
        # Gemini's responseSchema takes one type (null → "nullable") and enums only on strings; the Growth
        # Studio script schema has both, and Google refused every script request with a 400.
        self.assertEqual(_schema({"type": ["string", "null"]}), {"type": "string", "nullable": True})
        self.assertEqual(_schema({"enum": ["en", "hi"]}), {"type": "string", "enum": ["en", "hi"]})
        self.assertEqual(_schema({"type": "string", "enum": ["a"]}), {"type": "string", "enum": ["a"]})

    def test_every_growth_schema_is_in_gemini_form(self):
        from app.growth import core

        def walk(s):
            if isinstance(s, dict):
                self.assertNotIsInstance(s.get("type"), list)
                if "enum" in s:
                    self.assertEqual(s.get("type"), "string")
                for v in s.values():
                    walk(v)
            elif isinstance(s, list):
                for x in s:
                    walk(x)

        for f in sorted(Path("app/growth/rules/schemas").glob("*.schema.json")):
            with self.subTest(schema=f.name):
                walk(_schema(core.api_schema(core.schema(f.name.removesuffix(".schema.json")))))


class ProviderConfigTests(unittest.TestCase):
    BASE = {"DATABASE_URL": "postgresql://u:p@h/db", "SUPABASE_JWKS_URL": "https://x/jwks", "DEV_MODE": "0"}

    def load(self, env):
        from app.secrets import load_config
        with mock.patch.dict(os.environ, env, clear=True):
            return load_config()

    def test_anthropic_stays_the_default(self):
        cfg = self.load({**self.BASE, "ANTHROPIC_API_KEY": "sk", "CLAUDE_MODEL": "claude-opus-5-5"})
        self.assertEqual((cfg.model_provider, cfg.platform_model), ("anthropic", "claude-opus-5-5"))
        self.assertFalse(cfg.public()["gemini_configured"])

    def test_gemini_needs_its_own_key_and_model_and_never_shows_the_key(self):
        with self.assertRaises(RuntimeError) as cm:
            self.load({**self.BASE, "MODEL_PROVIDER": "gemini", "GEMINI_API_KEY": KEY})
        self.assertIn("GEMINI_MODEL", str(cm.exception))
        cfg = self.load({**self.BASE, "MODEL_PROVIDER": "gemini", "GEMINI_API_KEY": KEY, "GEMINI_MODEL": "gemini-x"})
        self.assertEqual((cfg.model_provider, cfg.platform_model), ("gemini", "gemini-x"))
        self.assertTrue(cfg.public()["gemini_configured"])
        self.assertNotIn(KEY, json.dumps(cfg.public()))
        with self.assertRaises(RuntimeError):
            self.load({**self.BASE, "MODEL_PROVIDER": "openai"})

    def test_keyless_gemini_needs_only_the_project_and_model(self):
        cfg = self.load({**self.BASE, "MODEL_PROVIDER": "gemini", "GEMINI_MODEL": "gemini-x",
                         "GEMINI_VERTEX_PROJECT": "yc-ai"})
        self.assertEqual(cfg.gemini_vertex, ("yc-ai", "global"))
        self.assertTrue(cfg.public()["gemini_configured"] and cfg.public()["gemini_keyless"])
        cfg = self.load({**self.BASE, "ANTHROPIC_API_KEY": "sk", "CLAUDE_MODEL": "claude-opus-5-5",
                         "GEMINI_VERTEX_PROJECT": "yc-ai", "GEMINI_VERTEX_LOCATION": "asia-south1"})
        self.assertEqual(cfg.gemini_vertex, ("yc-ai", "asia-south1"), "keyless also with Claude as the default")
        self.assertIsNone(self.load({**self.BASE, "ANTHROPIC_API_KEY": "sk", "CLAUDE_MODEL": "c"}).gemini_vertex)


if __name__ == "__main__":
    unittest.main()

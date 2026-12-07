"""The counsellors' web panel at /web/ (app/web_panel.py): the Flutter build is served from this origin with a
strict CSP, nothing outside the build can be read, and the education pages it frames only talk to it."""
import importlib.util
import pathlib
import tempfile
import unittest

from app import booking, education, web_panel


class WebPanelHeaderTests(unittest.TestCase):
    def test_csp_allows_only_what_the_panel_needs(self):
        csp = web_panel.headers("https://abc.supabase.co")["Content-Security-Policy"]
        self.assertIn("script-src 'self' 'wasm-unsafe-eval' https://checkout.razorpay.com;", csp)
        self.assertNotIn("'unsafe-eval'", csp.replace("'wasm-unsafe-eval'", ""))
        self.assertIn("https://abc.supabase.co wss://abc.supabase.co", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("object-src 'none'", csp)

    def test_web_is_not_a_booking_link_name(self):
        self.assertIn("web", booking.RESERVED_SLUGS)

    def test_education_pages_bridge_only_to_the_panel_and_only_when_locked(self):
        page = education.ADDON_JS
        self.assertIn('top.pathname.indexOf("/web/") === 0', page)
        self.assertIn("if (!CAN_PRINT && !window.YCApp && window.parent !== window)", page)
        self.assertIn("window.parent.postMessage({ yc: String(m), page: location.href }, location.origin)", page)
        self.assertIn("frame-ancestors 'self'", education.PAGE_HEADERS["Content-Security-Policy"])


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("fastapi", "httpx")), "app deps missing")
class WebPanelRouteTests(unittest.TestCase):
    def setUp(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        self.tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.tmp.name)
        build = root / "build"
        (build / "assets").mkdir(parents=True)
        (build / "index.html").write_text("<!doctype html><title>YourCounselor</title>")
        (build / "main.dart.js").write_text("console.log(1)")
        (build / "assets" / "notes.unknown").write_text("x")
        (root / "secret.txt").write_text("outside the build")
        app = FastAPI()
        web_panel.install(app, lambda: "https://abc.supabase.co", web_dir=build)
        self.client = TestClient(app)

    def tearDown(self):
        self.tmp.cleanup()

    def test_index_and_files_are_served_with_the_csp(self):
        r = self.client.get("/web/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("YourCounselor", r.text)
        self.assertIn("wasm-unsafe-eval", r.headers["content-security-policy"])
        self.assertEqual(r.headers["cache-control"], "no-cache")
        js = self.client.get("/web/main.dart.js")
        self.assertEqual(js.status_code, 200)
        self.assertTrue(js.headers["content-type"].startswith("text/javascript"))

    def test_bare_path_redirects(self):
        r = self.client.get("/web", follow_redirects=False)
        self.assertEqual((r.status_code, r.headers["location"]), (308, "/web/"))

    def test_nothing_outside_the_build_or_of_unknown_type(self):
        for path in ("/web/../secret.txt", "/web/%2e%2e/secret.txt", "/web/missing.js", "/web/assets/notes.unknown"):
            self.assertEqual(self.client.get(path).status_code, 404, path)


if __name__ == "__main__":
    unittest.main()

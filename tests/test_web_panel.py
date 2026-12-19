"""The counsellors' web panel at /yc-app/ (app/web_panel.py): the Flutter build is served from this origin with a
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

    def test_csp_lets_reel_studio_read_upload_and_preview_the_video(self):
        csp = web_panel.headers("https://abc.supabase.co")["Content-Security-Policy"]
        connect = next(p for p in csp.split(";") if p.strip().startswith("connect-src"))
        self.assertIn("blob:", connect, "reading the picked video")
        self.assertIn("https://storage.googleapis.com", connect, "uploading it with the signed link")
        self.assertIn("media-src 'self' blob: https://storage.googleapis.com", csp, "previewing the reel")

    def test_web_is_not_a_booking_link_name(self):
        self.assertIn("web", booking.RESERVED_SLUGS)
        self.assertIn("yc-app", booking.RESERVED_SLUGS)

    def test_education_pages_bridge_only_to_the_panel_and_only_when_locked(self):
        page = education.ADDON_JS
        self.assertIn('top.pathname.indexOf("/yc-app/") === 0', page)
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
        app.state.web_root = str(build)
        self.client = TestClient(app)

    def tearDown(self):
        self.tmp.cleanup()

    def test_index_and_files_are_served_with_the_csp(self):
        r = self.client.get("/yc-app/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("YourCounselor", r.text)
        self.assertIn("wasm-unsafe-eval", r.headers["content-security-policy"])
        self.assertEqual(r.headers["cache-control"], "no-cache")
        js = self.client.get("/yc-app/main.dart.js")
        self.assertEqual(js.status_code, 200)
        self.assertTrue(js.headers["content-type"].startswith("text/javascript"))

    def test_app_pictures_are_served(self):
        # Reel Studio's vibe cards are JPEGs (mobile/assets/reel_vibes/*.jpg); they were answered 404.
        pics = pathlib.Path(self.client.app.state.web_root) / "assets" / "assets" / "reel_vibes"
        pics.mkdir(parents=True)
        for name, kind in (("clean.jpg", "image/jpeg"), ("hype.jpeg", "image/jpeg"), ("noor.webp", "image/webp")):
            (pics / name).write_bytes(b"\xff\xd8pic")
            r = self.client.get(f"/yc-app/assets/assets/reel_vibes/{name}")
            self.assertEqual((r.status_code, r.headers.get("content-type")), (200, kind), name)

    def test_bare_path_redirects(self):
        r = self.client.get("/yc-app", follow_redirects=False)
        self.assertEqual((r.status_code, r.headers["location"]), (308, "/yc-app/"))

    def test_the_first_address_redirects_to_the_new_one(self):
        for path in ("/web", "/web/", "/web/main.dart.js"):
            r = self.client.get(path, follow_redirects=False)
            self.assertEqual((r.status_code, r.headers["location"]), (308, "/yc-app/"), path)

    def test_nothing_outside_the_build_or_of_unknown_type(self):
        for path in ("/yc-app/../secret.txt", "/yc-app/%2e%2e/secret.txt", "/yc-app/missing.js", "/yc-app/assets/notes.unknown"):
            self.assertEqual(self.client.get(path).status_code, 404, path)


if __name__ == "__main__":
    unittest.main()

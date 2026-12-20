"""Social post scheduler (app/social/): what must hold.

- tokens are stored only sealed, bound to their account, and never returned by any endpoint;
- the sign-in state is signed, tied to its flow and expires;
- only admins reach the endpoints; publishing needs the cron token; with the feature off only a status answers;
- a post goes out once per account: repeated or overlapping runs never post twice;
- network trouble is retried a few times, then reported; expired or disconnected accounts fail clearly;
- posts that a network can't take are refused before they are scheduled (length, media rules);
- bulk import spreads posts over the chosen days and times, in the scheduler's time zone;
- the providers build the right API calls (LinkedIn REST posts + uploads, Facebook Page, Instagram containers)."""
import base64
import importlib.util
import json
import os
import unittest
from datetime import datetime, timedelta, timezone

HAVE = all(importlib.util.find_spec(m) for m in ("fastapi", "httpx", "cryptography"))

if HAVE:
    import httpx
    from fastapi import Depends, FastAPI, Header, HTTPException
    from fastapi.testclient import TestClient

    from app import byok
    from app.social import api as social_api
    from app.social.providers import (Connected, LinkedIn, Media, Meta, Networks, ProviderError, Published,
                                      StillProcessing, check_post)
    from app.social.service import SocialError, SocialService
    from app.social.storage import MemoryStorage
    from app.social.store import MemoryStore

UTC = timezone.utc
T0 = datetime(2027, 1, 4, 3, 0, tzinfo=UTC)       # Monday 08:30 in Asia/Kolkata


def _vault():
    return byok.Vault.from_secrets(base64.b64encode(os.urandom(32)).decode())


class FakeClient:
    def __init__(self, found):
        self.found = found
        self.ready = True

    def auth_url(self, state, redirect_uri):
        return f"https://example.test/auth?state={state}&redirect_uri={redirect_uri}"

    def connect(self, code, redirect_uri):
        if code == "bad":
            raise ProviderError("LinkedIn sign-in: invalid code")
        return self.found


class FakeNetworks:
    def __init__(self):
        self.calls = []
        self.fail: dict = {}          # provider -> exception to raise
        self.li = FakeClient([Connected("linkedin", "p1", "Sam Example", "li-secret-token",
                                        T0 + timedelta(days=60))])
        self.meta = FakeClient([Connected("facebook", "page1", "My Page", "page-token"),
                                Connected("instagram", "ig1", "@me", "page-token")])

    def ready(self):
        return {"linkedin": True, "meta": True}

    def client(self, flow):
        return {"linkedin": self.li, "meta": self.meta}[flow]

    def publish(self, account, token, text, media, state):
        self.calls.append((account["provider"], token, text, len(media)))
        e = self.fail.get(account["provider"])
        if e:
            raise e
        return Published("ext-" + account["provider"], "https://example.test/" + account["provider"])


@unittest.skipUnless(HAVE, "needs fastapi, httpx, cryptography")
class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.now = T0
        self.store, self.storage, self.net = MemoryStore(lambda: self.now), MemoryStorage(), FakeNetworks()
        self.svc = SocialService(self.store, self.storage, self.net, _vault(), b"secret", clock=lambda: self.now)
        self.svc.connect("linkedin", "code", "https://x/cb", "admin-1")
        self.svc.connect("meta", "code", "https://x/cb", "admin-1")
        self.acc = {a["provider"]: a for a in self.store.accounts()}

    def add(self, accounts, run_at=None, text="Hello", media=()):
        return self.store.create_posts([{"text": text, "account_ids": [self.acc[p]["id"] for p in accounts],
                                         "media_ids": list(media), "run_at": run_at or self.now}], "admin-1")[0]

    def test_tokens_are_sealed_and_bound_to_their_account(self):
        a = self.acc["linkedin"]
        self.assertNotIn(b"li-secret-token", bytes(a["ciphertext"]))
        self.assertEqual(self.svc.token(a), "li-secret-token")
        moved = {**a, "external_id": "someone-else"}
        with self.assertRaises(Exception):
            self.svc.token(moved)

    def test_reconnecting_updates_the_same_account(self):
        self.svc.connect("linkedin", "code", "https://x/cb", "admin-2")
        self.assertEqual(sum(a["provider"] == "linkedin" for a in self.store.accounts()), 1)

    def test_state_is_signed_flow_bound_and_expires(self):
        s = self.svc.state_for("linkedin", "admin-1")
        self.assertEqual(self.svc.read_state(s, "linkedin"), "admin-1")
        with self.assertRaises(SocialError):
            self.svc.read_state(s, "meta")
        body, sig = s.split(".")
        with self.assertRaises(SocialError):
            self.svc.read_state(body + "x." + sig, "linkedin")
        with self.assertRaises(SocialError):
            self.svc.read_state("garbage", "linkedin")
        import app.social.service as service
        old = service.STATE_TTL
        service.STATE_TTL = -1
        try:
            expired = self.svc.state_for("linkedin", "admin-1")
        finally:
            service.STATE_TTL = old
        with self.assertRaises(SocialError):
            self.svc.read_state(expired, "linkedin")

    def test_due_posts_go_out_once_per_account(self):
        pid = self.add(["linkedin", "facebook"])
        later = self.add(["linkedin"], run_at=self.now + timedelta(hours=1))
        out = self.svc.publish_due()
        self.assertEqual(out["posts"], 1)
        p = self.store.post(pid)
        self.assertEqual(p["status"], "done")
        self.assertEqual(p["results"][self.acc["linkedin"]["id"]]["url"], "https://example.test/linkedin")
        self.assertEqual(self.svc.publish_due()["posts"], 0)
        self.assertEqual(len(self.net.calls), 2)
        self.assertEqual(self.net.calls[0][1], "li-secret-token")
        self.assertEqual(self.store.post(later)["status"], "scheduled")

    def test_a_stale_run_is_picked_up_without_posting_twice(self):
        pid = self.add(["linkedin", "facebook"])
        self.net.fail["facebook"] = ProviderError("Facebook post: busy", retry=True)
        self.svc.publish_due()
        self.assertEqual(self.store.post(pid)["status"], "scheduled")       # facebook will be retried
        self.net.fail.clear()
        self.svc.publish_due()
        self.assertEqual(self.store.post(pid)["status"], "done")
        self.assertEqual([c[0] for c in self.net.calls], ["linkedin", "facebook", "facebook"])
        # a run that died while "publishing" is picked up after 15 minutes; done accounts are skipped
        self.store.update_post(pid, status="publishing")
        self.assertEqual(self.store.claim_due(self.now, 10), [])
        self.now += timedelta(minutes=16)
        claimed = self.store.claim_due(self.now, 10)
        self.assertEqual([c["id"] for c in claimed], [pid])
        self.svc.publish_post(claimed[0])
        self.assertEqual(len(self.net.calls), 3)

    def test_two_runs_at_once_never_claim_the_same_post(self):
        self.add(["linkedin"])
        a = self.store.claim_due(self.now, 10)
        b = self.store.claim_due(self.now, 10)
        self.assertEqual((len(a), len(b)), (1, 0))

    def test_network_trouble_is_retried_then_reported(self):
        pid = self.add(["linkedin"])
        self.net.fail["linkedin"] = ProviderError("LinkedIn post: HTTP 503", retry=True)
        for _ in range(3):
            self.svc.publish_due()
        p = self.store.post(pid)
        self.assertEqual(p["status"], "failed")
        self.assertEqual(len(self.net.calls), 3)
        self.assertIn("503", p["results"][self.acc["linkedin"]["id"]]["error"])
        # Retry clears the failure and goes again on the next run
        self.net.fail.clear()
        self.svc.retry(pid)
        self.svc.publish_due()
        self.assertEqual(self.store.post(pid)["status"], "done")

    def test_a_refused_post_is_not_retried(self):
        pid = self.add(["linkedin"])
        self.net.fail["linkedin"] = ProviderError("LinkedIn post: duplicate content")
        self.svc.publish_due()
        self.svc.publish_due()
        self.assertEqual(self.store.post(pid)["status"], "failed")
        self.assertEqual(len(self.net.calls), 1)

    def test_partial_when_one_account_fails(self):
        pid = self.add(["linkedin", "facebook"])
        self.net.fail["facebook"] = ProviderError("bad", reconnect=True)
        self.svc.publish_due()
        p = self.store.post(pid)
        self.assertEqual(p["status"], "partial")
        self.assertIn("Reconnect", p["results"][self.acc["facebook"]["id"]]["error"])

    def test_expired_and_disconnected_accounts_fail_clearly(self):
        pid = self.add(["linkedin", "facebook"])
        self.store.delete_account(self.acc["facebook"]["id"])
        self.now = T0 + timedelta(days=61)
        self.svc.publish_due()
        p = self.store.post(pid)
        self.assertEqual(p["status"], "failed")
        self.assertIn("expired", p["results"][self.acc["linkedin"]["id"]]["error"])
        self.assertIn("disconnected", p["results"][self.acc["facebook"]["id"]]["error"])
        self.assertEqual(self.net.calls, [])

    def test_instagram_video_processing_finishes_on_a_later_run(self):
        m = self.store.add_media("social/v.mp4", "video/mp4", "video", "v.mp4", "admin-1")
        pid = self.add(["instagram"], media=[m["id"]])
        self.net.fail["instagram"] = StillProcessing("container-9")
        self.svc.publish_due()
        p = self.store.post(pid)
        self.assertEqual(p["status"], "scheduled")
        self.assertEqual(p["results"][self.acc["instagram"]["id"]]["container"], "container-9")
        self.net.fail.clear()
        self.svc.publish_due()
        self.assertEqual(self.store.post(pid)["status"], "done")

    def test_posts_a_network_cant_take_are_refused(self):
        li, ig = self.acc["linkedin"]["id"], self.acc["instagram"]["id"]
        self.assertEqual(self.svc.validate("Hi", [li], []), [])
        self.assertTrue(self.svc.validate("Hi", [ig], []))                    # Instagram needs media
        self.assertTrue(self.svc.validate("x" * 3001, [li], []))             # LinkedIn 3000 characters
        self.assertTrue(self.svc.validate("Hi", [], []))
        self.assertTrue(self.svc.validate("Hi", ["no-such-account"], []))
        img = self.store.add_media("social/a.jpg", "image/jpeg", "image", "a.jpg", "admin-1")
        vid = self.store.add_media("social/b.mp4", "video/mp4", "video", "b.mp4", "admin-1")
        self.assertEqual(self.svc.validate("Hi", [ig], [img["id"]]), [])
        self.assertTrue(self.svc.validate("Hi", [li], [img["id"], vid["id"]]))   # not both
        self.assertTrue(self.svc.validate("Hi", [li], ["missing"]))

    def test_check_post_limits(self):
        self.assertIsNone(check_post("facebook", "x" * 5000, []))
        self.assertTrue(check_post("instagram", "x" * 2201, [{"kind": "image"}]))
        self.assertTrue(check_post("linkedin", "", []))
        self.assertTrue(check_post("facebook", "a", [{"kind": "image"}] * 11))

    def test_plan_spreads_posts_over_days_and_times_in_local_time(self):
        slots = self.svc.plan(5, "2027-01-04", ["18:30", "09:30"], skip_days=[5, 6])
        local = [s.astimezone(self.svc.tz).strftime("%a %Y-%m-%d %H:%M") for s in slots]
        # 09:30 on Monday 4 Jan is after "now" (08:30 IST), so it is used
        self.assertEqual(local, ["Mon 2027-01-04 09:30", "Mon 2027-01-04 18:30", "Tue 2027-01-05 09:30",
                                 "Tue 2027-01-05 18:30", "Wed 2027-01-06 09:30"])
        sat = self.svc.plan(1, "2027-01-09", ["10:00"], skip_days=[5, 6])
        self.assertEqual(sat[0].astimezone(self.svc.tz).strftime("%a"), "Mon")
        with self.assertRaises(SocialError):
            self.svc.plan(1, "2027-01-04", [])
        with self.assertRaises(SocialError):
            self.svc.plan(1, "2027-01-04", ["10:00"], skip_days=list(range(7)))

    def test_uploads_are_checked(self):
        with self.assertRaises(SocialError):
            self.svc.new_upload("application/pdf", "x.pdf", "admin-1")
        up = self.svc.new_upload("image/png", "a.png", "admin-1")
        self.assertTrue(up["upload_url"].startswith("memory://upload/social/"))
        with self.assertRaises(SocialError):
            self.svc.check_upload(up["media"]["id"])                         # nothing arrived yet
        key = self.store.media([up["media"]["id"]])[0]["storage_key"]
        self.storage.files[key] = b"x" * 10
        self.assertEqual(self.svc.check_upload(up["media"]["id"])["kind"], "image")
        self.storage.files[key] = b"x" * (9 * 1024 * 1024)
        with self.assertRaises(SocialError):
            self.svc.check_upload(up["media"]["id"])


@unittest.skipUnless(HAVE, "needs fastapi, httpx, cryptography")
class ApiTest(unittest.TestCase):
    def setUp(self):
        self.now = T0
        self.store, self.net = MemoryStore(lambda: self.now), FakeNetworks()
        self.svc = SocialService(self.store, MemoryStorage(), self.net, _vault(), b"secret", clock=lambda: self.now)
        self.client = TestClient(self._app(self.svc), follow_redirects=False)
        self.H = {"Authorization": "admin"}

    @staticmethod
    def _app(svc):
        app = FastAPI()

        def admin(authorization: str = Header("")):
            if authorization != "admin":
                raise HTTPException(403, "admin only")
            return {"id": "admin-1"}
        social_api.install(app, svc, admin, "cron-secret")
        return app

    def connect_all(self):
        for flow in ("linkedin", "meta"):
            url = self.client.get(f"/v1/admin/social/connect/{flow}", headers=self.H).json()["url"]
            state = url.split("state=")[1].split("&")[0]
            r = self.client.get(f"/social/callback/{flow}", params={"code": "c", "state": state})
            self.assertEqual(r.status_code, 303)
            self.assertIn("social=ok", r.headers["location"])
        return {a["provider"]: a["id"] for a in self.client.get("/v1/admin/social", headers=self.H).json()["accounts"]}

    def test_admin_only_and_tokens_never_returned(self):
        self.assertEqual(self.client.get("/v1/admin/social").status_code, 403)
        self.assertEqual(self.client.get("/v1/admin/social/posts", headers={"Authorization": "x"}).status_code, 403)
        acc = self.connect_all()
        home = self.client.get("/v1/admin/social", headers=self.H)
        self.assertTrue(home.json()["enabled"])
        self.assertEqual(set(acc), {"linkedin", "facebook", "instagram"})
        self.assertEqual(home.json()["redirect_uris"]["linkedin"], "http://testserver/social/callback/linkedin")
        for secret in ("li-secret-token", "page-token", "ciphertext", "nonce"):
            self.assertNotIn(secret, home.text)

    def test_callback_refuses_a_forged_state_and_reports_errors(self):
        r = self.client.get("/social/callback/linkedin", params={"code": "c", "state": "forged.sig"})
        self.assertIn("social=error", r.headers["location"])
        r = self.client.get("/social/callback/linkedin", params={"error": "access_denied"})
        self.assertIn("social=error", r.headers["location"])
        self.assertEqual(self.store.accounts(), [])
        self.assertEqual(self.client.get("/social/callback/twitter").status_code, 404)

    def test_schedule_edit_cancel_and_publish(self):
        acc = self.connect_all()
        body = {"text": "First post", "account_ids": [acc["linkedin"]], "date": "2027-01-04", "time": "10:00"}
        r = self.client.post("/v1/admin/social/posts", json=body, headers=self.H)
        self.assertEqual(r.status_code, 200, r.text)
        post = r.json()
        self.assertEqual(post["local"], "2027-01-04 10:00")
        self.assertEqual(post["run_at"], "2027-01-04T04:30:00+00:00")
        # in the past → refused; Instagram without media → refused with the reason
        self.assertEqual(self.client.post("/v1/admin/social/posts", json={**body, "time": "08:00"},
                                          headers=self.H).status_code, 422)
        r = self.client.post("/v1/admin/social/posts", json={**body, "account_ids": [acc["instagram"]]}, headers=self.H)
        self.assertEqual(r.status_code, 422)
        self.assertIn("Instagram", r.json()["detail"]["message"])
        # edit
        r = self.client.put(f"/v1/admin/social/posts/{post['id']}", json={**body, "text": "Edited"}, headers=self.H)
        self.assertEqual(r.json()["text"], "Edited")
        # publishing needs the cron token
        self.assertEqual(self.client.post("/v1/internal/social/publish").status_code, 404)
        self.assertEqual(self.client.post("/v1/internal/social/publish", headers={"X-Cron-Token": "no"}).status_code, 404)
        self.now = T0 + timedelta(hours=2)
        r = self.client.post("/v1/internal/social/publish", headers={"X-Cron-Token": "cron-secret"})
        self.assertEqual(r.json(), {"posts": 1, "by_status": {"done": 1}})
        listed = self.client.get("/v1/admin/social/posts?start=2027-01-01&days=31", headers=self.H).json()["posts"]
        self.assertEqual(listed[0]["status"], "done")
        self.assertEqual(listed[0]["results"][acc["linkedin"]]["url"], "https://example.test/linkedin")
        # a published post can't be edited or cancelled
        self.assertEqual(self.client.put(f"/v1/admin/social/posts/{post['id']}", json=body, headers=self.H).status_code, 409)
        self.assertEqual(self.client.post(f"/v1/admin/social/posts/{post['id']}/cancel", headers=self.H).status_code, 409)

    def test_post_now_and_draft(self):
        acc = self.connect_all()
        r = self.client.post("/v1/admin/social/posts", json={"text": "Now", "account_ids": [acc["facebook"]],
                                                             "mode": "now"}, headers=self.H)
        self.assertEqual(r.json()["status"], "scheduled")
        d = self.client.post("/v1/admin/social/posts", json={"text": "Later", "account_ids": [acc["facebook"]],
                                                             "date": "2027-02-01", "time": "09:00", "mode": "draft"},
                             headers=self.H).json()
        out = self.client.post("/v1/internal/social/publish", headers={"X-Cron-Token": "cron-secret"}).json()
        self.assertEqual(out["posts"], 1)
        self.assertEqual(self.store.post(d["id"])["status"], "draft")

    def test_bulk_range_uses_earliest_and_latest_not_row_order(self):
        acc = self.connect_all()
        posts = [{"text": "Dated late", "date": "2027-03-01", "time": "07:15"}, {"text": "Slot"},
                 {"text": "Dated early", "date": "2027-01-02", "time": "08:00"}]
        r = self.client.post("/v1/admin/social/bulk", json={"posts": posts, "account_ids": [acc["linkedin"]],
                             "start_date": "2027-01-05", "times": ["09:30"]}, headers=self.H).json()
        self.assertEqual((r["starts"], r["ends"]), ("2027-01-02 08:00", "2027-03-01 07:15"))

    def test_bulk_preview_then_import(self):
        acc = self.connect_all()
        posts = [{"text": f"Post {i}"} for i in range(7)] + [{"text": "Fixed", "date": "2027-03-01", "time": "07:15"}]
        body = {"posts": posts, "account_ids": [acc["linkedin"]], "start_date": "2027-01-05",
                "times": ["09:30", "18:30"], "source": "Import: posts.csv"}
        r = self.client.post("/v1/admin/social/bulk", json=body, headers=self.H).json()
        self.assertEqual((r["count"], r["created"], r["problem_count"]), (8, 0, 0))
        self.assertEqual(r["first"][0]["local"], "2027-01-05 09:30")
        self.assertEqual(r["ends"], "2027-03-01 07:15")
        self.assertEqual(r["starts"], "2027-01-05 09:30")
        self.assertEqual(self.store.posts(T0, T0 + timedelta(days=90)), [])
        r = self.client.post("/v1/admin/social/bulk", json={**body, "dry_run": False}, headers=self.H).json()
        self.assertEqual(r["created"], 8)
        rows = self.store.posts(T0, T0 + timedelta(days=90))
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows[6]["run_at"].astimezone(self.svc.tz).strftime("%Y-%m-%d %H:%M"), "2027-01-08 09:30")
        self.assertEqual(rows[0]["source"], "Import: posts.csv")

    def test_bulk_with_problems_creates_nothing(self):
        acc = self.connect_all()
        body = {"posts": [{"text": "ok"}, {"text": "x" * 3001}], "account_ids": [acc["linkedin"]],
                "start_date": "2027-01-05", "times": ["09:30"], "dry_run": False}
        r = self.client.post("/v1/admin/social/bulk", json=body, headers=self.H).json()
        self.assertEqual((r["created"], r["problem_count"], r["problems"][0]["row"]), (0, 1, 2))
        self.assertEqual(self.store.posts(T0, T0 + timedelta(days=90)), [])

    def test_off_means_only_a_status(self):
        client = TestClient(self._app(None))
        self.assertEqual(client.get("/v1/admin/social", headers=self.H).json(), {"enabled": False})
        self.assertEqual(client.get("/v1/admin/social/posts", headers=self.H).status_code, 404)
        self.assertEqual(client.post("/v1/internal/social/publish", headers={"X-Cron-Token": "cron-secret"}).status_code, 404)


@unittest.skipUnless(HAVE, "needs fastapi, httpx, cryptography")
class ProvidersTest(unittest.TestCase):
    def setUp(self):
        self.reqs = []
        self.routes = {}

    def transport(self):
        def handle(req):
            self.reqs.append(req)
            for (method, part), fn in self.routes.items():
                if req.method == method and part in str(req.url):
                    return fn(req)
            return httpx.Response(404, json={"message": "no route " + str(req.url)})
        return httpx.MockTransport(handle)

    def media(self, kind="image", ctype="image/jpeg", data=b"IMG"):
        return Media(kind, ctype, "https://storage.example/signed", lambda: data)

    def test_linkedin_text_image_and_video_posts(self):
        self.routes = {
            ("POST", "/rest/images?action=initializeUpload"): lambda r: httpx.Response(200, json={"value": {
                "uploadUrl": "https://upload.example/img", "image": "urn:li:image:1"}}),
            ("PUT", "upload.example/img"): lambda r: httpx.Response(201),
            ("POST", "/rest/videos?action=initializeUpload"): lambda r: httpx.Response(200, json={"value": {
                "video": "urn:li:video:9", "uploadToken": "",
                "uploadInstructions": [{"uploadUrl": "https://upload.example/v1", "firstByte": 0, "lastByte": 3},
                                       {"uploadUrl": "https://upload.example/v2", "firstByte": 4, "lastByte": 5}]}}),
            ("PUT", "upload.example/v"): lambda r: httpx.Response(200, headers={"etag": '"e-' + r.url.path[-1] + '"'}),
            ("POST", "/rest/videos?action=finalizeUpload"): lambda r: httpx.Response(200),
            ("POST", "/rest/posts"): lambda r: httpx.Response(201, headers={"x-restli-id": "urn:li:share:7"}),
        }
        li = LinkedIn("id", "secret", self.transport())
        acct = {"provider": "linkedin", "external_id": "abc"}
        out = li.publish(acct, "tok", "Hello (world) #tag", [], {})
        self.assertEqual(out.url, "https://www.linkedin.com/feed/update/urn:li:share:7/")
        post = json.loads(self.reqs[-1].content)
        self.assertEqual(post["author"], "urn:li:person:abc")
        self.assertEqual(post["commentary"], "Hello \\(world\\) \\#tag")
        self.assertEqual(self.reqs[-1].headers["LinkedIn-Version"], li_version())
        self.assertEqual(self.reqs[-1].headers["Authorization"], "Bearer tok")

        li.publish(acct, "tok", "Two", [self.media(), self.media()], {})
        self.assertEqual(json.loads(self.reqs[-1].content)["content"]["multiImage"]["images"],
                         [{"id": "urn:li:image:1"}, {"id": "urn:li:image:1"}])

        self.reqs.clear()
        li.publish(acct, "tok", "Video", [self.media("video", "video/mp4", b"ABCDEF")], {})
        parts = [r for r in self.reqs if r.method == "PUT"]
        self.assertEqual([p.content for p in parts], [b"ABCD", b"EF"])
        fin = json.loads([r for r in self.reqs if "finalizeUpload" in str(r.url)][0].content)
        self.assertEqual(fin["finalizeUploadRequest"]["uploadedPartIds"], ["e-1", "e-2"])
        self.assertEqual(json.loads(self.reqs[-1].content)["content"], {"media": {"id": "urn:li:video:9"}})

    def test_linkedin_errors(self):
        self.routes = {("POST", "/rest/posts"): lambda r: httpx.Response(401, json={"message": "Invalid access token"})}
        li = LinkedIn("id", "secret", self.transport())
        with self.assertRaises(ProviderError) as e:
            li.publish({"provider": "linkedin", "external_id": "abc"}, "tok", "x", [], {})
        self.assertTrue(e.exception.reconnect)
        self.routes = {("POST", "/rest/posts"): lambda r: httpx.Response(503, json={"message": "busy"})}
        li = LinkedIn("id", "secret", self.transport())
        with self.assertRaises(ProviderError) as e:
            li.publish({"provider": "linkedin", "external_id": "abc"}, "tok", "x", [], {})
        self.assertTrue(e.exception.retry)

    def test_linkedin_connect(self):
        self.routes = {
            ("POST", "oauth/v2/accessToken"): lambda r: httpx.Response(200, json={"access_token": "T", "expires_in": 5184000}),
            ("GET", "/v2/userinfo"): lambda r: httpx.Response(200, json={"sub": "abc", "name": "Sam"}),
        }
        li = LinkedIn("id", "secret", self.transport())
        self.assertIn("scope=openid+profile+w_member_social", li.auth_url("s", "https://x/cb"))
        [c] = li.connect("code", "https://x/cb")
        self.assertEqual((c.provider, c.external_id, c.name, c.token), ("linkedin", "abc", "Sam", "T"))
        self.assertGreater(c.expires_at, datetime.now(UTC) + timedelta(days=59))

    def test_meta_connect_lists_pages_and_instagram(self):
        self.routes = {
            ("GET", "oauth/access_token"): lambda r: httpx.Response(200, json={"access_token": "U"}),
            ("GET", "/me/accounts"): lambda r: httpx.Response(200, json={"data": [
                {"id": "pg", "name": "Page", "access_token": "PT", "instagram_business_account": {"id": "ig", "username": "me"}},
                {"id": "pg2", "name": "Page 2", "access_token": "PT2"}]}),
        }
        found = Meta("id", "secret", self.transport()).connect("code", "https://x/cb")
        self.assertEqual([(c.provider, c.external_id, c.name, c.token) for c in found],
                         [("facebook", "pg", "Page", "PT"), ("instagram", "ig", "@me", "PT"), ("facebook", "pg2", "Page 2", "PT2")])

    def test_facebook_posts(self):
        self.routes = {
            ("POST", "/pg/feed"): lambda r: httpx.Response(200, json={"id": "pg_1"}),
            ("POST", "/pg/photos"): lambda r: httpx.Response(200, json={"id": "ph", "post_id": "pg_2"}),
            ("POST", "/pg/videos"): lambda r: httpx.Response(200, json={"id": "v3"}),
        }
        m = Meta("id", "secret", self.transport())
        acct = {"provider": "facebook", "external_id": "pg"}
        self.assertEqual(m.publish_facebook(acct, "PT", "text", []).external_id, "pg_1")
        self.assertEqual(m.publish_facebook(acct, "PT", "one", [self.media()]).external_id, "pg_2")
        self.assertEqual(m.publish_facebook(acct, "PT", "vid", [self.media("video", "video/mp4")]).external_id, "v3")
        m.publish_facebook(acct, "PT", "two", [self.media(), self.media()])
        feed = dict(httpx.QueryParams(self.reqs[-1].content.decode()))
        self.assertEqual(feed["attached_media[1]"], '{"media_fbid":"ph"}')

    def test_instagram_waits_for_processing_then_publishes(self):
        status = {"n": 0}

        def check(r):
            status["n"] += 1
            return httpx.Response(200, json={"status_code": "FINISHED" if status["n"] > 1 else "IN_PROGRESS"})
        self.routes = {
            ("POST", "/ig/media_publish"): lambda r: httpx.Response(200, json={"id": "m1"}),
            ("POST", "/ig/media"): lambda r: httpx.Response(200, json={"id": "c1"}),
            ("GET", "/c1"): check,
            ("GET", "/m1"): lambda r: httpx.Response(200, json={"permalink": "https://instagram.com/p/x"}),
        }
        m = Meta("id", "secret", self.transport(), sleep=lambda s: None)
        out = m.publish_instagram({"provider": "instagram", "external_id": "ig"}, "PT", "cap",
                                  [self.media("video", "video/mp4")], {})
        self.assertEqual((out.external_id, out.url), ("m1", "https://instagram.com/p/x"))
        created = dict(httpx.QueryParams([r for r in self.reqs if r.url.path.endswith("/ig/media")][0].content.decode()))
        self.assertEqual((created["media_type"], created["video_url"]), ("REELS", "https://storage.example/signed"))

    def test_instagram_still_processing_hands_back_the_container(self):
        self.routes = {("POST", "/ig/media"): lambda r: httpx.Response(200, json={"id": "c1"}),
                       ("GET", "/c1"): lambda r: httpx.Response(200, json={"status_code": "IN_PROGRESS"})}
        m = Meta("id", "secret", self.transport(), sleep=lambda s: None)
        with self.assertRaises(StillProcessing) as e:
            m.publish_instagram({"provider": "instagram", "external_id": "ig"}, "PT", "cap",
                                [self.media("video", "video/mp4")], {})
        self.assertEqual(e.exception.container, "c1")
        # the next run reuses the container instead of uploading again
        self.reqs.clear()
        with self.assertRaises(StillProcessing):
            m.publish_instagram({"provider": "instagram", "external_id": "ig"}, "PT", "cap", [], {"container": "c1"})
        self.assertFalse([r for r in self.reqs if r.method == "POST"])

    def test_meta_expired_token_asks_to_reconnect(self):
        self.routes = {("POST", "/pg/feed"): lambda r: httpx.Response(400, json={"error": {"code": 190, "message": "expired"}})}
        with self.assertRaises(ProviderError) as e:
            Meta("id", "secret", self.transport()).publish_facebook({"external_id": "pg"}, "PT", "x", [])
        self.assertTrue(e.exception.reconnect)

    def test_networks_from_env_is_not_ready_without_keys(self):
        for k in ("LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET", "META_APP_ID", "META_APP_SECRET"):
            os.environ.pop(k, None)
        self.assertEqual(Networks.from_env().ready(), {"linkedin": False, "meta": False})


def li_version():
    from app.social.providers import LINKEDIN_VERSION
    return LINKEDIN_VERSION


if __name__ == "__main__":
    unittest.main()

"""
The three networks the scheduler posts to, over their official APIs (httpx; tests pass a MockTransport).

  * LinkedIn: the admin's own profile (Share on LinkedIn + Sign In with OpenID Connect products; scopes
    openid profile w_member_social). Text, up to 20 images, or one video, through the versioned REST API
    (/rest/images, /rest/videos, /rest/posts). Tokens last 60 days; LinkedIn gives no refresh token to most apps,
    so the admin reconnects before then (the admin page warns).
  * Facebook Pages and Instagram (professional accounts linked to a Page): one Meta app, Facebook Login for
    Business. Page tokens made from a long-lived user token do not expire. Meta fetches media itself from a
    short-lived signed link to the private bucket.

Never logs or returns a token. Error messages carry the provider's message only (no request bodies).
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx

UTC = timezone.utc
LINKEDIN_VERSION = os.environ.get("LINKEDIN_API_VERSION", "202610")      # YYYYMM; LinkedIn keeps each ~1 year
GRAPH_VERSION = os.environ.get("META_GRAPH_VERSION", "v26.0")
GRAPH = f"https://graph.facebook.com/{GRAPH_VERSION}"
LINKEDIN_SCOPES = "openid profile w_member_social"
META_SCOPES = ",".join(["pages_show_list", "pages_read_engagement", "pages_manage_posts", "business_management",
                        "instagram_basic", "instagram_content_publish"])

LIMITS = {   # what each network accepts in one post
    "linkedin": {"text": 3000, "images": 20, "videos": 1, "needs_media": False},
    "facebook": {"text": 5000, "images": 10, "videos": 1, "needs_media": False},
    "instagram": {"text": 2200, "images": 10, "videos": 1, "needs_media": True},
}


class ProviderError(Exception):
    """retry: worth trying again later (network trouble, rate limit, 5xx). reconnect: the token is no good."""

    def __init__(self, message: str, retry: bool = False, reconnect: bool = False):
        super().__init__(message)
        self.message = message[:400]
        self.retry = retry
        self.reconnect = reconnect


class StillProcessing(Exception):
    """Instagram is still processing a video; publish on a later run with this container id."""

    def __init__(self, container: str):
        super().__init__(container)
        self.container = container


@dataclass
class Connected:
    provider: str
    external_id: str
    name: str
    token: str
    expires_at: datetime | None = None


@dataclass
class Media:
    kind: str                 # image | video
    content_type: str
    url: str                  # short-lived signed link (Meta fetches it)
    read: object = None       # () -> bytes (LinkedIn uploads the bytes)
    size: int = 0


@dataclass
class Published:
    external_id: str
    url: str = ""
    extra: dict = field(default_factory=dict)


def check_post(provider: str, text: str, media: list[Media] | list[dict]) -> str | None:
    """A reason this post can't go to this network, or None."""
    lim = LIMITS[provider]
    kinds = [m.kind if isinstance(m, Media) else m["kind"] for m in media]
    videos, images = kinds.count("video"), kinds.count("image")
    name = provider.capitalize() if provider != "linkedin" else "LinkedIn"
    if len(text) > lim["text"]:
        return f"{name} allows at most {lim['text']} characters."
    if videos and images:
        return f"{name}: use either images or one video, not both."
    if videos > lim["videos"]:
        return f"{name} allows one video per post."
    if images > lim["images"]:
        return f"{name} allows at most {lim['images']} images per post."
    if lim["needs_media"] and not kinds:
        return f"{name} needs at least one image or video."
    if not text.strip() and not kinds:
        return "The post is empty."
    return None


def _error_text(r: httpx.Response) -> str:
    try:
        d = r.json()
    except ValueError:
        return f"HTTP {r.status_code}"
    if isinstance(d, dict):
        e = d.get("error")
        if isinstance(e, dict):
            return e.get("error_user_msg") or e.get("message") or f"HTTP {r.status_code}"
        return d.get("message") or d.get("error_description") or (e if isinstance(e, str) else "") or f"HTTP {r.status_code}"
    return f"HTTP {r.status_code}"


def _raise(r: httpx.Response, what: str) -> None:
    if r.is_success:
        return
    msg = f"{what}: {_error_text(r)}"
    reconnect = r.status_code == 401
    try:
        e = r.json().get("error", {})
        reconnect = reconnect or (isinstance(e, dict) and e.get("code") == 190)      # Meta: token expired/revoked
    except (ValueError, AttributeError):
        pass
    raise ProviderError(msg, retry=r.status_code == 429 or r.status_code >= 500, reconnect=reconnect)


class _Base:
    def __init__(self, client_id: str, client_secret: str, transport=None, timeout: float = 60.0, sleep=time.sleep):
        self.client_id = client_id
        self.client_secret = client_secret
        self._http = httpx.Client(timeout=timeout, transport=transport)
        self._sleep = sleep

    @property
    def ready(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def _call(self, method: str, url: str, what: str, **kw) -> httpx.Response:
        try:
            r = self._http.request(method, url, **kw)
        except httpx.HTTPError:
            raise ProviderError(f"{what}: the network did not answer", retry=True)
        _raise(r, what)
        return r


# --- LinkedIn --------------------------------------------------------------------------------------------------------
class LinkedIn(_Base):
    AUTH = "https://www.linkedin.com/oauth/v2/authorization"
    TOKEN = "https://www.linkedin.com/oauth/v2/accessToken"
    API = "https://api.linkedin.com"

    def auth_url(self, state: str, redirect_uri: str) -> str:
        return self.AUTH + "?" + urlencode({"response_type": "code", "client_id": self.client_id,
                                            "redirect_uri": redirect_uri, "state": state, "scope": LINKEDIN_SCOPES})

    def connect(self, code: str, redirect_uri: str) -> list[Connected]:
        t = self._call("POST", self.TOKEN, "LinkedIn sign-in", data={
            "grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri,
            "client_id": self.client_id, "client_secret": self.client_secret}).json()
        token = t["access_token"]
        me = self._call("GET", self.API + "/v2/userinfo", "LinkedIn profile",
                        headers={"Authorization": f"Bearer {token}"}).json()
        expires = datetime.now(UTC) + timedelta(seconds=int(t.get("expires_in") or 60 * 86400))
        return [Connected("linkedin", me["sub"], me.get("name") or "LinkedIn profile", token, expires)]

    def _h(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}", "LinkedIn-Version": LINKEDIN_VERSION,
                "X-Restli-Protocol-Version": "2.0.0"}

    def _upload_image(self, token: str, owner: str, m: Media) -> str:
        r = self._call("POST", self.API + "/rest/images?action=initializeUpload", "LinkedIn image upload",
                       headers=self._h(token), json={"initializeUploadRequest": {"owner": owner}}).json()["value"]
        self._call("PUT", r["uploadUrl"], "LinkedIn image upload", content=m.read(),
                   headers={"Authorization": f"Bearer {token}", "Content-Type": m.content_type})
        return r["image"]

    def _upload_video(self, token: str, owner: str, m: Media) -> str:
        data = m.read()
        r = self._call("POST", self.API + "/rest/videos?action=initializeUpload", "LinkedIn video upload",
                       headers=self._h(token), json={"initializeUploadRequest": {
                           "owner": owner, "fileSizeBytes": len(data), "uploadCaptions": False,
                           "uploadThumbnail": False}}).json()["value"]
        etags = []
        for part in r["uploadInstructions"]:
            up = self._call("PUT", part["uploadUrl"], "LinkedIn video upload",
                            content=data[part["firstByte"]:part["lastByte"] + 1],
                            headers={"Content-Type": "application/octet-stream"})
            etags.append(up.headers.get("etag", "").strip('"'))
        self._call("POST", self.API + "/rest/videos?action=finalizeUpload", "LinkedIn video upload",
                   headers=self._h(token), json={"finalizeUploadRequest": {
                       "video": r["video"], "uploadToken": r.get("uploadToken", ""), "uploadedPartIds": etags}})
        return r["video"]

    def publish(self, account: dict, token: str, text: str, media: list[Media], state: dict) -> Published:
        owner = f"urn:li:person:{account['external_id']}"
        post = {"author": owner, "commentary": _li_escape(text), "visibility": "PUBLIC",
                "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
                "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False}
        if media and media[0].kind == "video":
            post["content"] = {"media": {"id": self._upload_video(token, owner, media[0])}}
        elif len(media) == 1:
            post["content"] = {"media": {"id": self._upload_image(token, owner, media[0])}}
        elif media:
            post["content"] = {"multiImage": {"images": [{"id": self._upload_image(token, owner, m)} for m in media]}}
        r = self._call("POST", self.API + "/rest/posts", "LinkedIn post", headers=self._h(token), json=post)
        urn = r.headers.get("x-restli-id") or r.headers.get("x-linkedin-id") or ""
        return Published(urn, f"https://www.linkedin.com/feed/update/{urn}/" if urn else "")


def _li_escape(text: str) -> str:
    """LinkedIn's "little text" format: these characters must be escaped or the post is cut or refused."""
    out = []
    for ch in text:
        out.append("\\" + ch if ch in "\\|{}@[]()<>#*_~" else ch)
    return "".join(out)


# --- Facebook Pages + Instagram (one Meta app) ------------------------------------------------------------------------
class Meta(_Base):
    AUTH = f"https://www.facebook.com/{GRAPH_VERSION}/dialog/oauth"

    def auth_url(self, state: str, redirect_uri: str) -> str:
        return self.AUTH + "?" + urlencode({"client_id": self.client_id, "redirect_uri": redirect_uri, "state": state,
                                            "scope": META_SCOPES, "response_type": "code"})

    def connect(self, code: str, redirect_uri: str) -> list[Connected]:
        short = self._call("GET", GRAPH + "/oauth/access_token", "Facebook sign-in", params={
            "client_id": self.client_id, "client_secret": self.client_secret, "redirect_uri": redirect_uri,
            "code": code}).json()["access_token"]
        user = self._call("GET", GRAPH + "/oauth/access_token", "Facebook sign-in", params={
            "grant_type": "fb_exchange_token", "client_id": self.client_id, "client_secret": self.client_secret,
            "fb_exchange_token": short}).json()["access_token"]
        out: list[Connected] = []
        url, params = GRAPH + "/me/accounts", {"access_token": user, "limit": 100,
                                               "fields": "id,name,access_token,instagram_business_account{id,username}"}
        while url:
            d = self._call("GET", url, "Facebook Pages", params=params).json()
            for p in d.get("data", []):
                out.append(Connected("facebook", p["id"], p.get("name") or "Facebook Page", p["access_token"]))
                ig = p.get("instagram_business_account")
                if ig:
                    out.append(Connected("instagram", ig["id"], "@" + (ig.get("username") or ig["id"]), p["access_token"]))
            url, params = d.get("paging", {}).get("next"), None
        if not out:
            raise ProviderError("No Facebook Page was shared. Connect again and tick your Page (and its Instagram).")
        return out

    # Facebook Page
    def publish_facebook(self, account: dict, token: str, text: str, media: list[Media]) -> Published:
        page = account["external_id"]
        if media and media[0].kind == "video":
            r = self._call("POST", f"{GRAPH}/{page}/videos", "Facebook video",
                           data={"file_url": media[0].url, "description": text, "access_token": token}).json()
            return Published(r["id"], f"https://www.facebook.com/{r['id']}")
        if len(media) == 1:
            r = self._call("POST", f"{GRAPH}/{page}/photos", "Facebook photo",
                           data={"url": media[0].url, "message": text, "access_token": token}).json()
            pid = r.get("post_id") or r["id"]
            return Published(pid, f"https://www.facebook.com/{pid}")
        data = {"message": text, "access_token": token}
        for i, m in enumerate(media):
            ph = self._call("POST", f"{GRAPH}/{page}/photos", "Facebook photo",
                            data={"url": m.url, "published": "false", "access_token": token}).json()
            data[f"attached_media[{i}]"] = '{"media_fbid":"%s"}' % ph["id"]
        r = self._call("POST", f"{GRAPH}/{page}/feed", "Facebook post", data=data).json()
        return Published(r["id"], f"https://www.facebook.com/{r['id']}")

    # Instagram
    def _container(self, ig: str, token: str, data: dict) -> str:
        return self._call("POST", f"{GRAPH}/{ig}/media", "Instagram upload", data={**data, "access_token": token}).json()["id"]

    def _wait(self, cid: str, token: str, tries: int, pause: float) -> bool:
        for i in range(tries):
            s = self._call("GET", f"{GRAPH}/{cid}", "Instagram processing",
                           params={"fields": "status_code,status", "access_token": token}).json()
            code = s.get("status_code")
            if code == "FINISHED":
                return True
            if code in ("ERROR", "EXPIRED"):
                raise ProviderError("Instagram could not process this media: " + str(s.get("status") or code))
            if i < tries - 1:
                self._sleep(pause)
        return False

    def publish_instagram(self, account: dict, token: str, text: str, media: list[Media], state: dict) -> Published:
        ig = account["external_id"]
        cid = state.get("container")
        if not cid:
            if len(media) == 1 and media[0].kind == "video":
                cid = self._container(ig, token, {"media_type": "REELS", "video_url": media[0].url, "caption": text})
            elif len(media) == 1:
                cid = self._container(ig, token, {"image_url": media[0].url, "caption": text})
            else:
                kids = []
                for m in media:
                    kind = {"media_type": "VIDEO", "video_url": m.url} if m.kind == "video" else {"image_url": m.url}
                    kids.append(self._container(ig, token, {**kind, "is_carousel_item": "true"}))
                for k in kids:
                    if not self._wait(k, token, 20, 3):
                        raise ProviderError("Instagram took too long to process a carousel item.", retry=True)
                cid = self._container(ig, token, {"media_type": "CAROUSEL", "children": ",".join(kids), "caption": text})
        if not self._wait(cid, token, 10, 5):
            raise StillProcessing(cid)
        r = self._call("POST", f"{GRAPH}/{ig}/media_publish", "Instagram publish",
                       data={"creation_id": cid, "access_token": token}).json()
        link = ""
        try:
            link = self._call("GET", f"{GRAPH}/{r['id']}", "Instagram link",
                              params={"fields": "permalink", "access_token": token}).json().get("permalink", "")
        except ProviderError:
            pass
        return Published(r["id"], link)


class Networks:
    """What the service talks to: connect + publish for each provider."""

    def __init__(self, linkedin: LinkedIn, meta: Meta):
        self.linkedin = linkedin
        self.meta = meta

    @classmethod
    def from_env(cls, transport=None) -> "Networks":
        g = os.environ.get
        return cls(LinkedIn(g("LINKEDIN_CLIENT_ID", ""), g("LINKEDIN_CLIENT_SECRET", ""), transport),
                   Meta(g("META_APP_ID", ""), g("META_APP_SECRET", ""), transport))

    def ready(self) -> dict:
        return {"linkedin": self.linkedin.ready, "meta": self.meta.ready}

    def client(self, flow: str):
        return {"linkedin": self.linkedin, "meta": self.meta}[flow]

    def publish(self, account: dict, token: str, text: str, media: list[Media], state: dict) -> Published:
        p = account["provider"]
        if p == "linkedin":
            return self.linkedin.publish(account, token, text, media, state)
        if p == "facebook":
            return self.meta.publish_facebook(account, token, text, media)
        return self.meta.publish_instagram(account, token, text, media, state)

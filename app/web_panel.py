"""
The counsellors' web panel at /yc-app/: the same Flutter app as on the phone, built for the browser
(`flutter build web`, see .github/workflows/deploy.yml) and served from this origin, so the API needs no CORS.
It is the app, not a separate product: sign-in, consults, reports, history, calendar, knowledge and account
all go through the same /v1 endpoints and the same checks (the cleaner runs in the browser, inspect() on the
server). The build is not in git; without it /yc-app/ answers 404.
It was first published at /web/, which now redirects here.
"""
from __future__ import annotations

import pathlib
from collections.abc import Callable

WEB_DIR = pathlib.Path(__file__).parent / "web_panel_build"
PREFIX = "/yc-app"          # the address; the Flutter build is made with --base-href /yc-app/ (deploy.yml)
OLD_PREFIX = "/web"         # the first address, kept as a redirect

_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript",
          ".wasm": "application/wasm", ".json": "application/json", ".css": "text/css", ".png": "image/png",
          ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
          ".webp": "image/webp", ".ico": "image/x-icon", ".svg": "image/svg+xml", ".ttf": "font/ttf", ".otf": "font/otf",
          ".woff2": "font/woff2", ".frag": "application/octet-stream", ".bin": "application/octet-stream",
          ".txt": "text/plain; charset=utf-8"}

RAZORPAY = ("https://checkout.razorpay.com", "https://api.razorpay.com", "https://lumberjack.razorpay.com")
# Flutter draws text itself; for a character our bundled fonts lack it fetches a Noto fallback from here.
GOOGLE_FONTS = "https://fonts.gstatic.com"
# AI Reel Studio: the picked video is read from a blob: URL, uploaded to and previewed from the private bucket
# with short-lived signed links (video/reel/storage.py).
REEL_STORAGE = "https://storage.googleapis.com"


def headers(supabase_url: str) -> dict:
    supabase = [supabase_url, supabase_url.replace("https://", "wss://", 1)] if supabase_url else []
    connect = " ".join(["'self'", "blob:", *supabase, *RAZORPAY, GOOGLE_FONTS, REEL_STORAGE])
    return {
        "Content-Security-Policy": (
            "default-src 'self'; "
            # 'wasm-unsafe-eval': Flutter's renderer (CanvasKit) is WebAssembly. No eval, no inline scripts.
            f"script-src 'self' 'wasm-unsafe-eval' {RAZORPAY[0]}; "
            "style-src 'self' 'unsafe-inline'; "     # Flutter sets element styles at runtime
            f"font-src 'self' data: {GOOGLE_FONTS}; img-src 'self' data: blob:; "
            f"connect-src {connect}; worker-src 'self' blob:; media-src 'self' blob: {REEL_STORAGE}; "
            # Education pages (/learn/, this origin) and Razorpay's checkout open in frames.
            f"frame-src 'self' {RAZORPAY[0]} {RAZORPAY[1]}; "
            f"object-src 'none'; base-uri 'self'; form-action 'self' {RAZORPAY[1]}; frame-ancestors 'none'"),
        # Never cache: a new deploy must reach every open browser at its next load.
        "Cache-Control": "no-cache",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
        "X-Robots-Tag": "noindex, nofollow",
    }


def install(app, supabase_url: Callable[[], str], web_dir: pathlib.Path | None = None) -> None:
    # FastAPI is imported here, so the headers above can be tested with the standard library only (CI's first step).
    from fastapi import HTTPException
    from fastapi.responses import RedirectResponse, Response

    root = (web_dir or WEB_DIR).resolve()

    @app.get(PREFIX, include_in_schema=False)
    def web_panel_root():
        return RedirectResponse(PREFIX + "/", status_code=308)

    # Links to the first address (/web/) still work.
    @app.get(OLD_PREFIX, include_in_schema=False)
    @app.get(OLD_PREFIX + "/{path:path}", include_in_schema=False)
    def web_panel_old(path: str = ""):
        return RedirectResponse(PREFIX + "/", status_code=308)

    @app.get(PREFIX + "/{path:path}", include_in_schema=False)
    def web_panel(path: str = ""):
        file = (root / (path or "index.html")).resolve()
        if not file.is_relative_to(root) or not file.is_file():
            raise HTTPException(404, "not found")
        media = _TYPES.get(file.suffix.lower())
        if media is None:
            raise HTTPException(404, "not found")
        return Response(file.read_bytes(), media_type=media, headers=headers(supabase_url()))

"""
Growth Studio endpoints (step P1-01: Brand Kit). Installed from app/main.py.

  GET    /v1/growth/brand-kit                 the kit, what is still missing, warnings, and the choices to show
  PUT    /v1/growth/brand-kit                 save any of the fields (partial saves are fine; checked here)
  GET/PUT/DELETE /v1/growth/brand-kit/photo   the photo (required) as base64 JSON, like the booking photo
  GET/PUT/DELETE /v1/growth/brand-kit/logo    an optional logo
  GET/PUT /v1/admin/growth-settings           the admin's switch for the whole Growth Studio (off by default)

Every counsellor route needs a verified clinician and the switch on (404 otherwise, so a half-built feature never
shows). Later steps protect their routes with `brand_kit_required`, which answers 409 BRAND_KIT_INCOMPLETE with the
missing fields until the kit is complete.

No `from __future__ import annotations` here: the request models are defined inside install(), and FastAPI
needs their real classes in the route signatures.
"""

import base64
import binascii
from collections.abc import Callable

from . import brand

PHOTO_MAX_BYTES = 400 * 1024


def photo_type(data: bytes) -> "str | None":
    """The image type from the file's own first bytes (never from what the upload claims), or None."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def kit_view(row: dict) -> dict:
    kit = row["kit"]
    return {"kit": kit, "has_photo": row["has_photo"], "photo_version": row["photo_version"] or None,
            "has_logo": row["has_logo"], "logo_version": row["logo_version"] or None,
            "missing": brand.missing(kit, row["has_photo"]), "complete": not brand.missing(kit, row["has_photo"]),
            "warnings": brand.warnings(kit)}


def install(app, store, verified_clinician, admin, normalize_phone: Callable[[str], "str | None"]):
    """Adds the routes. Returns `brand_kit_required`, the dependency later Growth Studio routes use."""
    from fastapi import Depends, HTTPException
    from fastapi.responses import Response
    from pydantic import BaseModel, ConfigDict

    class KitIn(BaseModel):
        model_config = ConfigDict(extra="allow")    # every field is checked in brand.clean()

    class ImageIn(BaseModel):
        image: str                                  # base64; the app resizes before upload

    class SwitchIn(BaseModel):
        enabled: bool

    def counsellor(c: dict = Depends(verified_clinician)) -> dict:
        if not store.enabled():
            raise HTTPException(404, {"error": "growth_off", "message": "Growth Studio is not available yet."})
        return c

    def brand_kit_required(c: dict = Depends(counsellor)) -> dict:
        row = store.get_kit(c["id"])
        gaps = brand.missing(row["kit"], row["has_photo"])
        if gaps:
            raise HTTPException(409, {"error": "BRAND_KIT_INCOMPLETE", "missing": gaps,
                                      "message": "Finish your Brand Kit first: " +
                                                 ", ".join(brand.LABELS.get(g, g) for g in gaps) + "."})
        return {**c, "brand_kit": row["kit"]}

    @app.get("/v1/growth/brand-kit")
    def brand_kit(c: dict = Depends(counsellor)):
        return {**kit_view(store.get_kit(c["id"])), "options": brand.options()}

    @app.put("/v1/growth/brand-kit")
    def brand_kit_save(body: KitIn, c: dict = Depends(counsellor)):
        try:
            changes = brand.clean(body.model_dump(), normalize_phone)
        except brand.BrandKitError as e:
            raise HTTPException(422, {"error": "invalid", "problems": e.problems, "message": e.problems[0]})
        row = store.get_kit(c["id"])
        store.save_kit(c["id"], brand.merge(row["kit"], changes))
        return kit_view(store.get_kit(c["id"]))

    def image_routes(which: str, label: str):
        @app.put(f"/v1/growth/brand-kit/{which}", name=f"growth_{which}_put")
        def put_image(body: ImageIn, c: dict = Depends(counsellor)):
            try:
                data = base64.b64decode(body.image, validate=True)
            except (binascii.Error, ValueError):
                raise HTTPException(422, {"error": "invalid", "message": f"That {label} could not be read."})
            mime = photo_type(data)
            if mime is None:
                raise HTTPException(422, {"error": "invalid", "message": "Choose a JPEG, PNG or WebP image."})
            if len(data) > PHOTO_MAX_BYTES:
                raise HTTPException(422, {"error": "invalid", "message": f"That {label} is too large (at most 400 KB)."})
            return {f"{which}_version": store.set_image(c["id"], which, data, mime)}

        @app.delete(f"/v1/growth/brand-kit/{which}", name=f"growth_{which}_delete")
        def delete_image(c: dict = Depends(counsellor)):
            store.set_image(c["id"], which, None, None)
            return {f"{which}_version": None}

        @app.get(f"/v1/growth/brand-kit/{which}", name=f"growth_{which}_get")
        def get_image(c: dict = Depends(counsellor)):
            img = store.image(c["id"], which)
            if not img:
                raise HTTPException(404, f"no {label}")
            return Response(img[0], media_type=img[1], headers={"Cache-Control": "private, no-store",
                                                                "X-Content-Type-Options": "nosniff"})

    image_routes("photo", "photo")
    image_routes("logo", "logo")

    @app.get("/v1/admin/growth-settings")
    def growth_settings(a: dict = Depends(admin)):
        return {"enabled": store.enabled()}

    @app.put("/v1/admin/growth-settings")
    def set_growth_settings(body: SwitchIn, a: dict = Depends(admin)):
        store.set_enabled(body.enabled, a["id"])
        return {"enabled": body.enabled}

    return brand_kit_required

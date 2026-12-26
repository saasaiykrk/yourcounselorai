"""Output shapes and framing (handover §11, §13). The original shape is kept unless the counsellor picks another.
When the shape changes, the speaker's face decides the crop; if a crop would cut the face or look too soft, the video
sits on a blurred copy of itself instead. Captions and graphics are placed away from the face."""
from __future__ import annotations

from dataclasses import dataclass, replace

from .analyze import Analysis, Face
from .media import Media

SHAPES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}
MIN_CROP_SCALE = 0.55      # a crop must keep at least this share of the output's pixels (else it looks soft)


@dataclass(frozen=True)
class Output:
    name: str
    w: int
    h: int

    @property
    def aspect(self) -> float:
        return self.w / self.h

    @property
    def vertical(self) -> bool:
        return self.h > self.w * 1.2


def output_for(shape: str | None, m: Media) -> Output:
    """`shape` is one of SHAPES or None/"original" (keep the source's shape, long side at most 1920)."""
    if shape and shape != "original":
        if shape not in SHAPES:
            raise ValueError(f"shape must be one of {sorted(SHAPES)} or 'original'")
        return Output(shape, *SHAPES[shape])
    scale = min(1.0, 1920 / max(m.width, m.height))
    w, h = int(m.width * scale) // 2 * 2, int(m.height * scale) // 2 * 2
    return Output("original", w, h)


@dataclass(frozen=True)
class Frame:
    mode: str             # fit (same shape) | crop (face-aware) | blur_fill
    crop_w: int = 0       # in source pixels (crop mode)
    crop_h: int = 0
    crop_x: int = 0
    crop_y: int = 0
    face_cx: float = 0.5  # where the face is in the OUTPUT frame (0–1), for zoom centring and placement
    face_cy: float = 0.4
    face_h: float = 0.0
    content_top: float = 0.0      # the band of the frame showing the picture (blur fill leaves space around it)
    content_bottom: float = 1.0
    box: tuple[int, int, int, int, int] | None = None   # stage layout: speaker box x, y, w, h, corner radius (px)


FRAMINGS = ("auto", "zoom", "fit")


def plan_stage(m: Media, a: Analysis | None, out: Output, box: tuple[int, int, int, int, int]) -> Frame:
    """Stage layout: the speaker, cropped around the face, in a rounded box at the top of the frame."""
    bx, by, bw, bh, r = box
    inner = plan_frame(m, a, Output("box", bw, bh), "zoom")
    if inner.mode == "crop":
        cw, ch, cx, cy = inner.crop_w, inner.crop_h, inner.crop_x, inner.crop_y
    else:                                          # the source already has the box's shape
        cw, ch, cx, cy = m.width // 2 * 2, m.height // 2 * 2, 0, 0
    return Frame("stage", cw, ch, cx, cy, face_cx=(bx + inner.face_cx * bw) / out.w,
                 face_cy=(by + inner.face_cy * bh) / out.h, face_h=inner.face_h * bh / out.h,
                 content_top=by / out.h, content_bottom=(by + bh) / out.h, box=box)


def plan_frame(m: Media, a: Analysis | None, out: Output, framing: str = "auto") -> Frame:
    """framing: auto (crop around the face when it stays sharp, else blurred fill), zoom ("zoom in on me": always
    crop around the face, even from a low-resolution video; centre crop if no face is found), fit (always the
    whole picture on a blurred fill)."""
    src_aspect = m.width / m.height
    face = a.face if a else None
    if framing == "zoom" and face is None and abs(src_aspect - out.aspect) / out.aspect >= 0.03:
        face = Face(0.5, 0.4, 0.0)                 # no face found: crop the centre
    if abs(src_aspect - out.aspect) / out.aspect < 0.03:
        return Frame("fit", face_cx=face.cx if face else 0.5, face_cy=face.cy if face else 0.4,
                     face_h=face.h if face else 0.0)
    if face is not None and framing != "fit":
        if src_aspect > out.aspect:            # source wider: crop the sides, keep full height
            cw, ch = int(m.height * out.aspect) // 2 * 2, m.height
        else:                                  # source taller: crop top/bottom, keep full width
            cw, ch = m.width, int(m.width / out.aspect) // 2 * 2
        sharp_enough = ch / out.h >= MIN_CROP_SCALE
        fw = face.h * m.height * 0.8           # face width ≈ 0.8 × height
        x = min(max(face.cx * m.width - cw / 2, 0), m.width - cw)
        y = min(max(face.cy * m.height - ch * 0.38, 0), m.height - ch)   # eyes about 38% from the top
        face_fits = (face.cx * m.width - fw / 2 >= x - 1 and face.cx * m.width + fw / 2 <= x + cw + 1
                     and face.h * m.height <= ch * 0.7)
        if (sharp_enough and face_fits) or framing == "zoom":
            return Frame("crop", cw, ch, int(x) // 2 * 2, int(y) // 2 * 2,
                         face_cx=(face.cx * m.width - x) / cw, face_cy=(face.cy * m.height - y) / ch,
                         face_h=face.h * m.height / ch)
    # Blur fill: the whole picture, centred (slightly up when there is room below for captions).
    fit_scale = min(out.w / m.width, out.h / m.height)
    vis_h = m.height * fit_scale / out.h
    top = (1 - vis_h) / 2 - (0.1 if out.vertical and vis_h < 0.8 else 0)
    fcx = face.cx if face else 0.5
    fcy = top + (face.cy if face else 0.4) * vis_h
    return Frame("blur_fill", face_cx=fcx, face_cy=fcy, face_h=(face.h * vis_h) if face else 0.0,
                 content_top=max(0.0, top), content_bottom=min(1.0, top + vis_h))


def frame_filter(m: Media, out: Output, f: Frame, fps: int, bg: str = "", mask: str = "") -> str:
    """FFmpeg filter from [vc] to [vf]. Stage mode needs `bg` and `mask`: input labels of the background picture
    and the box's rounded mask (looped images)."""
    W, H = out.w, out.h
    if f.mode == "stage" and f.box:
        bx, by, bw, bh, _ = f.box
        sharpen = ",unsharp=5:5:0.5:5:5:0.0" if bh / f.crop_h > 1.6 else ""
        return (f"[vc]crop={f.crop_w}:{f.crop_h}:{f.crop_x}:{f.crop_y},scale={bw}:{bh}:flags=lanczos{sharpen},"
                f"setsar=1,fps={fps},format=yuva420p[sp0];{mask}scale={bw}:{bh},format=gray[mk];"
                f"[sp0][mk]alphamerge=shortest=1[sp];{bg}scale={W}:{H},setsar=1,fps={fps}[bgs];"
                f"[bgs][sp]overlay={bx}:{by}:shortest=1,format=yuv420p[vf]")
    if f.mode == "fit":
        return f"[vc]scale={W}:{H},setsar=1,fps={fps}[vf]"
    if f.mode == "crop":
        sharpen = ",unsharp=5:5:0.6:5:5:0.0" if H / f.crop_h > 1.6 else ""   # a zoomed low-res crop: crisper
        return (f"[vc]crop={f.crop_w}:{f.crop_h}:{f.crop_x}:{f.crop_y},scale={W}:{H}:flags=lanczos{sharpen},"
                f"setsar=1,fps={fps}[vf]")
    shift = int(H * 0.1) if out.vertical and (m.height * min(W / m.width, H / m.height)) < 0.8 * H else 0
    return (f"[vc]split[bg][fg];[bg]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
            f"gblur=sigma=40,eq=brightness=-0.12[bgb];"
            f"[fg]scale={W}:{H}:force_original_aspect_ratio=decrease,setsar=1[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2-{shift},setsar=1,fps={fps}[vf]")


@dataclass(frozen=True)
class Zones:
    """Where text goes in the output frame (pixels), clear of the face and of the platform's buttons."""
    caption_y: int        # baseline for captions (bottom-anchored), or top if captions_top
    captions_top: bool
    graphic_x: int        # centre of the area for graphics
    graphic_y: int
    graphic_w: int


CAPTION_PLACES = ("auto", "bottom", "middle", "top")


def place_captions(z: Zones, out: Output, place: str, stage=None) -> Zones:
    """The counsellor's caption position (owner, 26 Dec 2026): auto (clear of the face), bottom (just above the
    app's own text), middle, or top (under the app's bar). Graphics move out of the captions' way. The stage look
    keeps its own places."""
    if place == "auto" or place not in CAPTION_PLACES or stage is not None:
        return z
    H = out.h
    if not out.vertical:
        cap_y, top = {"bottom": (int(H * 0.08), False), "middle": (int(H * 0.46), False),
                      "top": (int(H * 0.08), True)}[place]
        return replace(z, caption_y=cap_y, captions_top=top)
    # (caption margin, anchored at the top, the band the captions cover, where a graphic in that band moves to)
    cap, top, (lo, hi), free = {"bottom": (0.24, False, (0.60, 1.0), 0.45),
                                "middle": (0.46, False, (0.38, 0.64), 0.20),
                                "top": (0.16, True, (0.0, 0.32), 0.55)}[place]
    gy = z.graphic_y
    if lo * H <= gy <= hi * H:                               # a graphic would sit on the captions: move it
        gy = int(H * free)
    return replace(z, caption_y=int(H * cap), captions_top=top, graphic_y=gy)


def zones(out: Output, f: Frame, stage=None) -> Zones:
    """`stage`: vibes.Stage geometry when the stage layout is used."""
    W, H = out.w, out.h
    if f.mode == "stage" and stage is not None:
        return Zones(stage.caption_margin, False, W // 2, stage.graphic_y, int(W * 0.84))
    face_bottom = f.face_cy + f.face_h * 0.55          # chin (the chest below may carry captions)
    face_top = f.face_cy - f.face_h * 0.75             # top of the hair
    if out.vertical:
        # Owner, 25 Dec 2026: captions in the lower band, just above the app's name and description text (guides put
        # the bottom UI at 15-35% of the height; mid-chest at 29% felt central and distracting).
        safe_bottom = int(H * 0.24)
        captions_top = face_bottom > 0.8 and f.face_h > 0     # only when the chin is in the button area
        cap_y = int(H * 0.16) if captions_top else safe_bottom
        cap_top = (0.16 + 0.06) if captions_top else 0.66
        below, above = cap_top - f.content_bottom, f.content_top - 0.06      # top 6%: the app's own bar
        if f.mode == "blur_fill" and max(below, above) >= 0.08:
            # the larger empty area around the picture
            gy = int(H * ((f.content_bottom + cap_top) / 2 if below >= above else (0.06 + f.content_top) / 2))
        else:                                                       # full-frame video: between face and captions
            band_top = face_bottom if f.face_h > 0 else 0.35
            if band_top < 0.55:
                gy = int(H * ((band_top + 0.62) / 2))
            else:                                   # the face fills the frame: above the head, under the app bar
                gy = int(H * max(0.11, min(0.2, face_top / 2 + 0.04)))
        return Zones(cap_y, captions_top, W // 2, gy, int(W * 0.84))
    cap_y = int(H * 0.08)
    if f.face_cx < 0.42:                                     # speaker left → graphics on the right
        return Zones(cap_y, False, int(W * 0.72), int(H * 0.42), int(W * 0.44))
    if f.face_cx > 0.58:
        return Zones(cap_y, False, int(W * 0.28), int(H * 0.42), int(W * 0.44))
    return Zones(cap_y, False, W // 2, int(H * 0.22), int(W * 0.6))

"""JPG and PNG files. Size is checked before any pixel is decoded."""
from __future__ import annotations

import io
import warnings
from collections.abc import Iterator

import cv2
import numpy as np
from PIL import Image, ImageOps

from .common import LIMITS, ReadError, ocr_page

warnings.simplefilter("ignore")
Image.MAX_IMAGE_PIXELS = None  # replaced by the explicit check below, which runs before decoding


def load(data: bytes) -> np.ndarray:
    try:
        im = Image.open(io.BytesIO(data), formats=("JPEG", "PNG"))
    except Exception:
        raise ReadError("corrupt") from None
    if im.width * im.height > LIMITS["pixels"]:
        raise ReadError("image_too_large")
    if im.width < 60 or im.height < 60:
        raise ReadError("image_too_small")
    try:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
            im = im.convert("RGBA")
            im = Image.alpha_composite(Image.new("RGBA", im.size, "white"), im)
        im = im.convert("RGB")
    except Exception:
        raise ReadError("corrupt") from None
    a = np.asarray(im)[:, :, ::-1].copy()
    side = max(a.shape[:2])
    if a.shape[1] > 2200:  # phone photos: plenty of detail left at this size
        f = 2200 / a.shape[1]
        a = cv2.resize(a, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    elif side < 1000:
        a = cv2.resize(a, None, fx=1.6, fy=1.6, interpolation=cv2.INTER_CUBIC)
    return a


def slices(img: np.ndarray) -> list[np.ndarray]:
    """Cut one very tall picture into page-sized pieces at blank rows."""
    h, w = img.shape[:2]
    if h <= 1.75 * w:
        return [img]
    want, out, top = int(1.42 * w), [], 0
    ink = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).std(axis=1)
    while h - top > 1.2 * want and len(out) < 40:
        lo, hi = top + int(want * 0.85), min(h, top + int(want * 1.1))
        cut = lo + int(np.argmin(np.convolve(ink[lo:hi], np.ones(9) / 9, "same")))
        out.append(img[top:cut])
        top = cut
    out.append(img[top:])
    return out


def read(data: bytes) -> Iterator[tuple[dict, bytes]]:
    parts = slices(load(data))
    yield {"t": "info", "pages": len(parts)}, b""
    for i, p in enumerate(parts):
        yield ocr_page(i, p.copy())

from __future__ import annotations

from PIL import Image

from .models import CaptureRegion


def capture_region(region: CaptureRegion) -> Image.Image:
    import mss

    normalized = region.normalized()
    with mss.mss() as sct:
        raw = sct.grab(
            {
                "left": normalized.left,
                "top": normalized.top,
                "width": normalized.width,
                "height": normalized.height,
            }
        )
    return Image.frombytes("RGB", raw.size, raw.rgb)

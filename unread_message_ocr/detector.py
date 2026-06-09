from __future__ import annotations

from dataclasses import dataclass

from PIL import Image


@dataclass(frozen=True)
class RowCrop:
    image: Image.Image
    box: tuple[int, int, int, int]


def find_unread_rows(image: Image.Image) -> list[RowCrop]:
    """Find row crops that contain red unread badges.

    This is deliberately heuristic because BOSS UI pixels vary with scaling and
    theme. It finds red clusters, merges nearby clusters by y coordinate, and
    expands each cluster into a likely row.
    """
    import cv2
    import numpy as np

    rgb = np.array(image.convert("RGB"))
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    lower_red_a = np.array([0, 80, 80])
    upper_red_a = np.array([12, 255, 255])
    lower_red_b = np.array([168, 80, 80])
    upper_red_b = np.array([180, 255, 255])
    mask = cv2.inRange(hsv, lower_red_a, upper_red_a) | cv2.inRange(hsv, lower_red_b, upper_red_b)
    mask = cv2.medianBlur(mask, 3)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    clusters: list[tuple[int, int, int, int]] = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        area = cv2.contourArea(contour)
        if 4 <= w <= 35 and 4 <= h <= 35 and area >= 8:
            clusters.append((x, y, w, h))

    if not clusters:
        return []

    height = image.height
    width = image.width
    centers = sorted(y + h // 2 for _x, y, _w, h in clusters)
    merged_centers: list[int] = []
    for center in centers:
        if not merged_centers or abs(center - merged_centers[-1]) > 28:
            merged_centers.append(center)
        else:
            merged_centers[-1] = (merged_centers[-1] + center) // 2

    rows: list[RowCrop] = []
    seen: set[tuple[int, int]] = set()
    for center in merged_centers:
        top = max(0, center - 36)
        bottom = min(height, center + 52)
        if bottom - top < 35:
            continue
        key = (top // 10, bottom // 10)
        if key in seen:
            continue
        seen.add(key)
        box = (0, top, width, bottom)
        rows.append(RowCrop(image=image.crop(box), box=box))
    return rows

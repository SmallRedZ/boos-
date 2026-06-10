from PIL import Image, ImageDraw

from unread_message_ocr.detector import find_unread_rows


def test_find_unread_rows_includes_badges_connected_to_red_avatar():
    image = Image.new("RGB", (360, 260), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((38, 10, 54, 26), fill=(255, 66, 88))
    draw.rectangle((14, 86, 52, 122), fill=(231, 72, 65))
    draw.ellipse((38, 80, 54, 96), fill=(255, 66, 88))
    draw.ellipse((20, 168, 52, 200), fill=(70, 70, 70))

    rows = find_unread_rows(image)

    assert len(rows) == 2
    assert rows[0].box[1] < 20
    assert rows[1].box[1] < 90
    assert rows[-1].box[3] < 168


def test_find_unread_rows_ignores_tiny_red_avatar_noise():
    image = Image.new("RGB", (360, 160), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((38, 10, 54, 26), fill=(255, 66, 88))
    draw.rectangle((32, 90, 35, 94), fill=(255, 66, 88))

    rows = find_unread_rows(image)

    assert len(rows) == 1

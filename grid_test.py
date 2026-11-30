#!/usr/bin/env python3
"""Grid test images for lining up the widget boxes with ambient mode's overlays.

Renders four grid images (one per color, so ambient mode counts four distinct photos)
with the room's widget boxes on top. Thin lines every 1% of the frame, thick lines every
5%, numbered along the middle row and column. Photograph the TV straight on and read
where each overlay sits against the lines, then adjust widget_boxes() in render.py.

  grid_test.py --room den --label "GRID 1"            # write the images, no upload
  grid_test.py --room den --label "GRID 1" --apply    # replace the room's album with them

--apply replaces everything in the album, so set the real wallpaper again afterwards.
"""

import argparse
import sys
from pathlib import Path

import yaml
from PIL import Image, ImageDraw

import photos
import render

HERE = Path(__file__).resolve().parent
OUT_DIR = Path.home() / ".local/share/oscar-wallpaper/grid"
COLORS = {"cyan": (0, 255, 255), "pink": (255, 20, 147), "yellow": (255, 230, 0), "lime": (90, 255, 40)}


def grid(rgb, label):
    W, H = render.WIDTH, render.HEIGHT
    img = Image.new("RGBA", (W, H), rgb + (255,))
    lines = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lines)
    for i in range(1, 100):
        alpha, width = (170, 4) if i % 5 == 0 else (70, 2)
        x, y = round(i * W / 100), round(i * H / 100)
        d.line((x, 0, x, H), fill=(0, 0, 0, alpha), width=width)
        d.line((0, y, W, y), fill=(0, 0, 0, alpha), width=width)
    img = Image.alpha_composite(img, lines)
    d = ImageDraw.Draw(img)
    small = render._font(render.Spec(), 30)
    for i in range(5, 100, 5):
        d.text((round(i * W / 100) + 6, H // 2 + 6), str(i), font=small, fill=(0, 0, 0))
        d.text((W // 2 + 6, round(i * H / 100) + 4), str(i), font=small, fill=(0, 0, 0))
    if label:  # so a photo of the TV shows which round it is
        d.text(
            (W // 2, H // 3),
            label,
            font=render._font(render.Spec(), 160),
            fill=(255, 255, 255),
            anchor="mm",
            stroke_width=6,
            stroke_fill=(0, 0, 0),
        )
    return img.convert("RGB")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--room", required=True, help="room key from rooms.yaml")
    p.add_argument("--label", default="", help="big text on each image, e.g. a round number")
    p.add_argument("--apply", action="store_true", help="replace the room's album with the grid images")
    a = p.parse_args()

    rooms = yaml.safe_load((HERE / "rooms.yaml").read_text())
    if a.room not in rooms:
        sys.exit(f"unknown room {a.room!r}; rooms.yaml has {', '.join(rooms)}")
    room = rooms[a.room]
    boxes = render.widget_boxes(room["cast_name"], room["album"])
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    files = []
    for name, rgb in COLORS.items():
        path = OUT_DIR / f"{a.room}-grid-{name}.jpg"
        render._widget_boxes(grid(rgb, a.label), boxes).save(path, "JPEG", quality=92)
        files.append(path)
        print(f"wrote {path}")
    if not a.apply:
        print("nothing uploaded. Add --apply to replace the album with these.")
        return 0

    aid = photos.album_id(a.room, room["album"])
    new_items = []
    for path in files:
        token = photos._api(
            "POST",
            "/uploads",
            raw=path.read_bytes(),
            headers={
                "Content-Type": "application/octet-stream",
                "X-Goog-Upload-Content-Type": "image/jpeg",
                "X-Goog-Upload-Protocol": "raw",
            },
        )
        new_items.append(
            {
                "description": f"grid test {a.label}".strip(),
                "simpleMediaItem": {"uploadToken": token, "fileName": path.name},
            }
        )
    r = photos._api("POST", "/mediaItems:batchCreate", {"albumId": aid, "newMediaItems": new_items})
    new_ids = [x["mediaItem"]["id"] for x in r["newMediaItemResults"] if "mediaItem" in x]
    if len(new_ids) != len(files):
        sys.exit(f"only {len(new_ids)} of {len(files)} uploads were accepted; album left as it was plus those")
    old = [i["id"] for i in photos.album_items(aid) if i["id"] not in new_ids]
    for start in range(0, len(old), 50):
        photos._api("POST", f"/albums/{aid}:batchRemoveMediaItems", {"mediaItemIds": old[start : start + 50]})
    print(
        f"album {room['album']!r} now holds the {len(new_ids)} grid images, removed {len(old)}. "
        "Re-select the album in the TV's ambient settings to see them now."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

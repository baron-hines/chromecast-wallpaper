"""The tests CI runs. Nothing here casts, uploads or touches Google; every test
works on the in-memory image, the CLI's arguments, or bytes the tool builds
itself."""

import sys
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import photos  # noqa: E402
import render  # noqa: E402
import wallpaper  # noqa: E402

ROOMS = wallpaper.load_rooms()


def test_rooms_have_every_field():
    assert ROOMS, "rooms.yaml is empty"
    for key, room in ROOMS.items():
        assert room["cast_name"], key
        assert room["album"], key


def test_pick_all_and_one():
    assert [k for k, _ in wallpaper.pick(ROOMS, "all")] == list(ROOMS)
    key = next(iter(ROOMS))
    assert wallpaper.pick(ROOMS, key) == [(key, ROOMS[key])]


def test_pick_unknown_room_exits():
    with pytest.raises(SystemExit):
        wallpaper.pick(ROOMS, "no-such-room")


def test_main_exits_on_an_unknown_room(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["wallpaper", "set", "--room", "no-such-room", "--text", "Hi"])
    with pytest.raises(SystemExit) as e:
        wallpaper.main()
    assert e.value.code != 0


def test_widget_boxes_for_every_room_are_inside_the_frame():
    for key, room in ROOMS.items():
        boxes = render.widget_boxes(room["cast_name"], room["album"])
        assert len(boxes) == 3, key
        for left, top, right, bottom in boxes:
            assert 0 <= left < right <= 1, (key, boxes)
            assert 0 <= top < bottom <= 1, (key, boxes)


def test_widget_boxes_grow_with_a_longer_album_name():
    short = render.widget_boxes("TV", "A")[2]
    long = render.widget_boxes("TV", "A much longer album name")[2]
    assert long[2] > short[2]


def test_render_is_4k_and_saves_png_and_jpg(tmp_path):
    spec = render.Spec(color="#101820", text="Hello", widget_boxes=True)
    img = render.render(spec, {"cast_name": "Test TV", "album": "Test Wallpaper"})
    assert img.size == (render.WIDTH, render.HEIGHT)
    png, jpg = tmp_path / "a.png", tmp_path / "a.jpg"
    render.save(img, png, jpg)
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert jpg.read_bytes()[:3] == b"\xff\xd8\xff"


def test_png_copy_differs_and_keeps_the_pixels():
    buf = BytesIO()
    Image.new("RGB", (8, 8), (10, 20, 30)).save(buf, "PNG")
    png = buf.getvalue()
    one, two = photos._png_copy(png, 1), photos._png_copy(png, 2)
    assert one != two
    assert one != png
    # Same image data: the copy only adds a text chunk after IHDR.
    assert Image.open(BytesIO(one)).tobytes() == Image.open(BytesIO(png)).tobytes()
    assert Image.open(BytesIO(two)).tobytes() == Image.open(BytesIO(png)).tobytes()

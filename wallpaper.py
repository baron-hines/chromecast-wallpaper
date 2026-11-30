#!/usr/bin/env python3
"""
wallpaper: put a wallpaper on the house TVs from oscar.

Two ways onto the screen:
  cast   catt shows it on the TV right away (takes over the TV until stopped or the TV drops it)
  album  Google Photos album for that room, shown by Google TV ambient mode
         when the TV is idle (slow to pick up changes)

DRY RUN IS THE DEFAULT for `set` and `clear`: without --apply nothing is cast
or uploaded; `set` only renders a preview you can look at.

  wallpaper set --room den --image beach.jpg --text "Welcome home"           preview only
  wallpaper set --room den --image beach.jpg --text "Welcome home" --apply   cast + album
  wallpaper set --room all --color "#101820" --text "Hi" --apply --cast-only
  wallpaper set --room den --image fall.jpg --apply --album-only
  wallpaper cast   --room den      re-cast the current wallpaper
  wallpaper stop   --room den      end the cast
  wallpaper status                 each TV and album
  wallpaper clear  --room den --apply   empty the room's album
  wallpaper auth                   one-time Google Photos sign-in
  wallpaper history                what was set, newest first

Rooms come from rooms.yaml next to this script (or $WALLPAPER_ROOMS).
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import yaml  # noqa: E402

import cast  # noqa: E402
import photos  # noqa: E402
import render  # noqa: E402

try:
    import fcntl
except ImportError:  # Windows: there's no flock, so history writes aren't locked there
    fcntl = None

ROOMS_FILE = Path(os.environ.get("WALLPAPER_ROOMS", HERE / "rooms.yaml"))
OUT_DIR = Path(os.environ.get("WALLPAPER_OUT", "~/.local/share/oscar-wallpaper/out")).expanduser()
STATE_DIR = Path(os.environ.get("WALLPAPER_STATE_DIR", "~/.local/state/oscar-wallpaper")).expanduser()


def load_rooms():
    rooms = yaml.safe_load(ROOMS_FILE.read_text()) or {}
    for key, r in rooms.items():
        for field in ("cast_name", "album"):
            if not r.get(field):
                sys.exit(f"{ROOMS_FILE}: room {key!r} is missing {field}")
    return rooms


def pick(rooms, which):
    if which == "all":
        return list(rooms.items())
    if which not in rooms:
        sys.exit(f"unknown room {which!r}; rooms are: {', '.join(rooms)}, all")
    return [(which, rooms[which])]


def paths(key):
    return OUT_DIR / f"{key}.png", OUT_DIR / f"{key}.jpg"


# --- history (newest first, capped) ----------------------------------------------
# One line per change, in ~/.local/state/oscar-wallpaper/history.log.
# WALLPAPER_HISTORY_MAX (default 300) lines are kept.

HISTORY = STATE_DIR / "history.log"
HISTORY_MAX = int(os.environ.get("WALLPAPER_HISTORY_MAX", "300"))


def record(line):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(HISTORY, "a+") as f:
        if fcntl is not None:
            fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        old = f.read().splitlines()
        f.seek(0)
        f.truncate()
        f.write("\n".join([f"{stamp}  {line}"] + old[: HISTORY_MAX - 1]) + "\n")


# --- commands ----------------------------------------------------------------------


def cmd_set(a, rooms):
    if a.image and not Path(a.image).expanduser().is_file():
        sys.exit(f"no such image: {a.image}")
    spec = render.Spec(
        image=Path(a.image).expanduser() if a.image else None,
        color=a.color,
        text=a.text,
        text_color=a.text_color,
        text_size=a.text_size,
        position=a.position,
        backdrop=a.backdrop,
        font=Path(a.font).expanduser() if a.font else None,
        widget_boxes=not a.no_widget_boxes,
    )
    do_cast, do_album = not a.album_only, not a.cast_only
    failed = False
    print(f"wallpaper: {spec.describe()}")
    for key, room in pick(rooms, a.room):
        img = render.render(spec, room)
        if not a.apply:
            preview = OUT_DIR / f"preview-{key}.png"
            render.save(img, preview)
            would = " and ".join(
                w
                for w, on in (("cast to " + room["cast_name"], do_cast), (f"put in album {room['album']!r}", do_album))
                if on
            )
            print(f"[DRY RUN] {key}: rendered {preview}; with --apply would {would}")
            continue
        png, jpg = paths(key)
        render.save(img, png, jpg)
        done = []
        if do_cast:
            try:
                done.append(cast.cast_image(room, jpg))
                print(f"[CAST] {key}: {done[-1]}")
            except cast.CastFailed as e:
                failed = True
                print(f"[FAIL] {key}: cast: {e}")
        if do_album:
            try:
                done.append(photos.replace(key, room["album"], png, spec.describe()))
                print(f"[ALBUM] {key}: {done[-1]}")
            except photos.PhotosFailed as e:
                failed = True
                print(f"[FAIL] {key}: album: {e}")
        record(f"set {key}: {spec.describe()} -> {'; '.join(done) or 'nothing succeeded'}")
    if not a.apply:
        print("nothing cast or uploaded. Add --apply to do it.")
    return 1 if failed else 0


def cmd_cast(a, rooms):
    failed = False
    for key, room in pick(rooms, a.room):
        png, jpg = paths(key)
        if not jpg.exists():
            print(f"[FAIL] {key}: no current wallpaper yet; use `wallpaper set --room {key} ... --apply`")
            failed = True
            continue
        try:
            msg = cast.cast_image(room, jpg)
            print(f"[CAST] {key}: {msg}")
            record(f"cast {key}: {msg}")
        except cast.CastFailed as e:
            failed = True
            print(f"[FAIL] {key}: {e}")
    return 1 if failed else 0


def cmd_stop(a, rooms):
    failed = False
    for key, room in pick(rooms, a.room):
        try:
            msg = cast.stop(room, force=a.force)
            print(f"[STOP] {key}: {msg}")
            record(f"stop {key}: {msg}")
        except cast.CastFailed as e:
            failed = True
            print(f"[FAIL] {key}: {e}")
    return 1 if failed else 0


def cmd_status(a, rooms):
    for key, room in pick(rooms, a.room):
        png, _ = paths(key)
        cur = datetime.fromtimestamp(png.stat().st_mtime).strftime("%Y-%m-%d %H:%M") if png.exists() else "none"
        print(f"{key}:")
        print(f"  current image  {png if png.exists() else '-'} (rendered {cur})")
        print(f"  TV             {cast.status(room)}")
        try:
            print(f"  album          {photos.status(key, room['album'])}")
        except photos.PhotosFailed as e:
            print(f"  album          error: {e}")
    return 0


def cmd_clear(a, rooms):
    failed = False
    for key, room in pick(rooms, a.room):
        if not a.apply:
            print(f"[DRY RUN] {key}: with --apply would empty album {room['album']!r}")
            continue
        try:
            msg = photos.clear(key, room["album"])
            print(f"[CLEAR] {key}: {msg}")
            record(f"clear {key}: {msg}")
        except photos.PhotosFailed as e:
            failed = True
            print(f"[FAIL] {key}: {e}")
    return 1 if failed else 0


def cmd_auth(a, rooms):
    try:
        if a.finish:
            # Second half, run separately: uses the verifier the first half saved.
            pasted, verifier = a.finish, photos.pending_verifier()
        else:
            url, verifier = photos.auth_start()
            print("1. Open this URL in a browser on any computer and sign in with the Google")
            print("   account the TVs use for ambient mode:\n")
            print(url + "\n")
            print("2. After you allow access, the browser goes to a page on 127.0.0.1 that won't load.")
            print("   Copy that page's full address from the address bar and paste it here,")
            print("   or later run:  wallpaper auth --finish '<address>'\n")
            if not sys.stdin.isatty():
                return 0
            pasted = input("address: ")
    except photos.PhotosFailed as e:
        sys.exit(str(e))
    try:
        scopes = photos.auth_finish(pasted, verifier)
    except photos.PhotosFailed as e:
        sys.exit(str(e))
    print(f"signed in. granted: {', '.join(scopes)}")
    record("auth: Google Photos sign-in saved")
    return 0


def cmd_history(a, rooms):
    if HISTORY.exists():
        lines = HISTORY.read_text().splitlines()
        print("\n".join(lines[: a.lines]))
    else:
        print("no history yet")
    return 0


def main():
    p = argparse.ArgumentParser(
        prog="wallpaper", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("set", help="render a wallpaper and (with --apply) cast it and/or put it in the album")
    s.add_argument("--room", required=True, help="room key from rooms.yaml, or all")
    bg = s.add_mutually_exclusive_group()
    bg.add_argument("--image", help="background image (scaled and cropped to fill)")
    bg.add_argument("--color", default="#101820", help="solid background color (default %(default)s)")
    s.add_argument("--text", help="text to put on it; \\n for a new line")
    s.add_argument("--text-color", default="#ffffff")
    s.add_argument(
        "--text-size", type=float, default=0.08, help="line height as a fraction of image height (default %(default)s)"
    )
    s.add_argument("--position", default="center", choices=render.POSITIONS)
    s.add_argument("--backdrop", default="shadow", choices=render.BACKDROPS, help="what goes behind the text")
    s.add_argument("--font", help="path to a .ttf font")
    s.add_argument(
        "--no-widget-boxes",
        action="store_true",
        help="leave out the dark boxes behind ambient mode's clock and Cast info",
    )
    s.add_argument("--apply", action="store_true", help="actually cast / upload")
    only = s.add_mutually_exclusive_group()
    only.add_argument("--cast-only", action="store_true", help="cast now, leave the album alone")
    only.add_argument("--album-only", action="store_true", help="update the album, don't take over the TV")

    c = sub.add_parser("cast", help="re-cast the current wallpaper")
    c.add_argument("--room", required=True)
    c = sub.add_parser("stop", help="end the wallpaper cast (leaves anything else playing alone)")
    c.add_argument("--room", required=True)
    c.add_argument(
        "--force", action="store_true", help="stop whatever the TV is casting, even if it isn't the wallpaper"
    )
    st = sub.add_parser("status", help="each TV and album")
    st.add_argument("--room", default="all")
    cl = sub.add_parser("clear", help="empty a room's album")
    cl.add_argument("--room", required=True)
    cl.add_argument("--apply", action="store_true")
    au = sub.add_parser("auth", help="one-time Google Photos sign-in")
    au.add_argument(
        "--finish",
        metavar="ADDRESS",
        help="finish a sign-in started earlier, with the 127.0.0.1 address the browser landed on",
    )
    h = sub.add_parser("history", help="what was set, newest first")
    h.add_argument("-n", "--lines", type=int, default=30)

    a = p.parse_args()
    rooms = load_rooms()
    return globals()[f"cmd_{a.cmd}"](a, rooms)


if __name__ == "__main__":
    sys.exit(main())

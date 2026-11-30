"""Put an image on a TV right away with catt (https://github.com/skorokithakis/catt).

catt serves a local image from a short-lived web server on oscar (a random port in
45000-47000) and tells the TV to load it, then exits once the TV has fetched it.
"""

import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

CAST_PORT = 8009
_scan_cache = None


class CastFailed(Exception):
    pass


def catt_bin():
    found = os.environ.get("WALLPAPER_CATT") or shutil.which("catt")
    if found:
        return found
    local = Path("~/.local/bin/catt").expanduser()
    if local.exists():
        return str(local)
    raise CastFailed("catt is not installed (run wallpaper/install.sh, or: pipx install catt)")


def _run(args, timeout):
    try:
        p = subprocess.run([catt_bin(), *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise CastFailed(f"catt {' '.join(args)} timed out after {timeout}s")
    return p.returncode, (p.stdout + p.stderr).strip()


def _last_line(out):
    """catt prints a full Python traceback on errors; the last line is the useful part."""
    lines = [line for line in out.splitlines() if line.strip()]
    return lines[-1].strip() if lines else "no output"


def scan():
    """{cast name: ip} for every Cast device found on the network (cached per run)."""
    global _scan_cache
    if _scan_cache is None:
        try:
            code, out = _run(["scan", "-j"], timeout=30)
            data = json.loads(out[out.index("{") :]) if code == 0 and "{" in out else {}
        except (CastFailed, ValueError):
            data = {}
        _scan_cache = {name: info.get("host") for name, info in data.items()}
    return _scan_cache


def reachable(ip, timeout=3):
    try:
        with socket.create_connection((ip, CAST_PORT), timeout=timeout):
            return True
    except OSError:
        return False


def resolve(room):
    """Find the room's TV: by Cast name first, then the IP from rooms.yaml. Returns (ip, how)."""
    found = scan().get(room["cast_name"])
    if found and reachable(found):
        return found, "found by name"
    ip = room.get("ip")
    if ip and reachable(ip):
        return ip, "name not found on the network, used IP from rooms.yaml" if not found else "used IP from rooms.yaml"
    raise CastFailed(f"{room['cast_name']} is not reachable (is the TV/streamer on and on the network?)")


def cast_image(room, path):
    ip, how = resolve(room)
    code, out = _run(["-d", ip, "cast", str(path)], timeout=90)
    if code != 0:
        # A Google TV that's asleep can take more than catt's fixed 10 s to start the
        # media receiver ("start app CC1AD845 timed out"). The receiver does come up,
        # so a second try a moment later goes through.
        time.sleep(3)
        code, out = _run(["-d", ip, "cast", str(path)], timeout=90)
        how += ", second try"
    if code != 0:
        raise CastFailed(f"catt cast to {room['cast_name']} ({ip}) failed: {_last_line(out)}")
    return f"cast to {room['cast_name']} ({ip}, {how})"


def info(ip):
    """catt's `info -j` for the TV. It always has every key; an idle TV has app_id null."""
    code, out = _run(["-d", ip, "info", "-j"], timeout=30)
    try:
        return json.loads(out[out.index("{") :]) if "{" in out else {}
    except ValueError:
        return {}


def showing_wallpaper(i):
    """True if the TV is still showing an image catt served (i.e. our wallpaper cast)."""
    return (i.get("content_type") or "").startswith("image/") and "loaded_from_catt" in (i.get("content_id") or "")


def _app(i):
    app = i.get("display_name") or i.get("app_id")
    state = "" if i.get("player_state") in (None, "UNKNOWN") else i["player_state"]
    return f"{app} {state}".rstrip() if app else None


def stop(room, force=False):
    """End our cast. Leaves the TV alone if it has moved on to something else
    (the cast expired and Spotify came back, someone started Netflix, ...)."""
    ip, _ = resolve(room)
    if not force:
        i = info(ip)
        if not showing_wallpaper(i):
            other = _app(i)
            return f"{room['cast_name']} isn't showing a wallpaper cast" + (
                f" (it's on {other}; left alone, use --force to stop it anyway)" if other else ""
            )
    code, out = _run(["-d", ip, "stop"], timeout=30)
    if code != 0:
        raise CastFailed(f"catt stop on {room['cast_name']} failed: {_last_line(out)}")
    return f"stopped casting on {room['cast_name']} ({ip})"


def status(room):
    try:
        ip, how = resolve(room)
    except CastFailed as e:
        return f"unreachable: {e}"
    i = info(ip)
    if showing_wallpaper(i):
        return f"reachable at {ip} ({how}), showing the wallpaper cast"
    other = _app(i)
    return f"reachable at {ip} ({how}), " + (f"showing: {other}" if other else "nothing cast")

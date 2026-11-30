"""Google Photos: keep only the current wallpaper in each room's album, for Google TV ambient mode.

Ambient mode skips an album that holds a single photo and shows its stock images
instead, so the album gets COPIES byte-different copies of the same image.

The Library API can only manage albums and photos this app created, so oscar
creates the albums itself. Old wallpapers are removed from the album but stay in
the Google Photos library (the API has no delete).
"""

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("WALLPAPER_CONFIG_DIR", "~/.config/oscar-wallpaper")).expanduser()
CLIENT_FILE = CONFIG_DIR / "client_secret.json"
TOKEN_FILE = CONFIG_DIR / "token.json"
STATE_FILE = CONFIG_DIR / "state.json"
PENDING_FILE = CONFIG_DIR / "auth-pending.json"  # PKCE verifier between `auth` and `auth --finish`

SCOPES = [
    "https://www.googleapis.com/auth/photoslibrary.appendonly",
    "https://www.googleapis.com/auth/photoslibrary.edit.appcreateddata",
    "https://www.googleapis.com/auth/photoslibrary.readonly.appcreateddata",
]
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://photoslibrary.googleapis.com/v1"
REDIRECT = "http://127.0.0.1:8085/"
COPIES = 2  # ambient mode ignores a one-photo album (tested 2026-11-22)


class PhotosFailed(Exception):
    pass


def _write_private(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def _client():
    try:
        data = json.loads(CLIENT_FILE.read_text())
    except OSError:
        raise PhotosFailed(f"no OAuth client at {CLIENT_FILE} (see wallpaper/README.md, Google Photos setup)")
    c = data.get("installed") or data.get("web") or data
    return c["client_id"], c["client_secret"]


def _post_form(url, fields):
    req = urllib.request.Request(
        url, data=urllib.parse.urlencode(fields).encode(), headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise PhotosFailed(f"Google sign-in error {e.code}: {e.read().decode(errors='replace')}")


# --- sign-in --------------------------------------------------------------------


def auth_start():
    """Return (url, verifier). Open the URL in any browser and sign in."""
    client_id, _ = _client()
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    q = {
        "client_id": client_id,
        "redirect_uri": REDIRECT,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    # Kept so `wallpaper auth --finish ADDRESS` can complete it from a separate run.
    _write_private(PENDING_FILE, {"verifier": verifier, "started": time.time()})
    return f"{AUTH_URL}?{urllib.parse.urlencode(q)}", verifier


def pending_verifier():
    try:
        return json.loads(PENDING_FILE.read_text())["verifier"]
    except (OSError, ValueError, KeyError):
        raise PhotosFailed("no sign-in in progress: run `wallpaper auth` first")


def auth_finish(pasted, verifier):
    """Accept the full redirect URL (or just the code) and save the refresh token."""
    pasted = pasted.strip()
    code = urllib.parse.parse_qs(urllib.parse.urlparse(pasted).query).get("code", [None])[0] or pasted
    client_id, client_secret = _client()
    tok = _post_form(
        TOKEN_URL,
        {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": REDIRECT,
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        },
    )
    if "refresh_token" not in tok:
        raise PhotosFailed("Google didn't return a refresh token; run `wallpaper auth` again")
    tok["expires_at"] = time.time() + tok.get("expires_in", 3600) - 60
    _write_private(TOKEN_FILE, tok)
    PENDING_FILE.unlink(missing_ok=True)
    return granted_scopes(tok)


def granted_scopes(tok):
    return sorted(s.rsplit("/", 1)[-1] for s in tok.get("scope", "").split())


def _access_token():
    try:
        tok = json.loads(TOKEN_FILE.read_text())
    except OSError:
        raise PhotosFailed("not signed in to Google Photos yet: run `wallpaper auth`")
    if tok.get("access_token") and tok.get("expires_at", 0) > time.time():
        return tok["access_token"]
    client_id, client_secret = _client()
    new = _post_form(
        TOKEN_URL,
        {
            "refresh_token": tok["refresh_token"],
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
        },
    )
    tok.update(new)
    tok["expires_at"] = time.time() + new.get("expires_in", 3600) - 60
    _write_private(TOKEN_FILE, tok)
    return tok["access_token"]


# --- API ------------------------------------------------------------------------


def _api(method, path, body=None, raw=None, headers=None):
    h = {"Authorization": f"Bearer {_access_token()}"}
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    else:
        data = raw
    h.update(headers or {})
    req = urllib.request.Request(f"{API}{path}", data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            text = r.read().decode()
    except urllib.error.HTTPError as e:
        raise PhotosFailed(
            f"Google Photos {method} {path} failed ({e.code}): {e.read().decode(errors='replace')[:500]}"
        )
    if raw is not None and body is None:
        return text  # uploads return a bare token
    return json.loads(text) if text else {}


def _state():
    try:
        return json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        return {}


def _save_state(state):
    _write_private(STATE_FILE, state)


def album_id(room_key, title, create=True):
    """The room's album ID, creating the album if oscar hasn't made it yet."""
    state = _state()
    aid = state.get(room_key, {}).get("album_id")
    if aid:
        try:
            _api("GET", f"/albums/{aid}")
            return aid
        except PhotosFailed:
            pass  # album gone (deleted by hand?) – make a new one
    if not create:
        return None
    aid = _api("POST", "/albums", {"album": {"title": title}})["id"]
    state.setdefault(room_key, {})["album_id"] = aid
    _save_state(state)
    return aid


def album_items(aid):
    items, token = [], None
    while True:
        body = {"albumId": aid, "pageSize": 100}
        if token:
            body["pageToken"] = token
        r = _api("POST", "/mediaItems:search", body)
        items += r.get("mediaItems", [])
        token = r.get("nextPageToken")
        if not token:
            return items


def _png_copy(png, n):
    """png with a tEXt chunk after IHDR, so each copy has different bytes and
    Google Photos doesn't merge them. The pixels are unchanged."""
    data = b"oscar-wallpaper\x00copy " + str(n).encode()
    chunk = len(data).to_bytes(4, "big") + b"tEXt" + data + zlib.crc32(b"tEXt" + data).to_bytes(4, "big")
    ihdr_end = 8 + 4 + 4 + 13 + 4  # signature, IHDR length, type, data, CRC
    return png[:ihdr_end] + chunk + png[ihdr_end:]


def replace(room_key, title, png_path, description=""):
    """Upload COPIES copies of png_path into the room's album and remove everything else from it."""
    aid = album_id(room_key, title)
    png = png_path.read_bytes()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    new_items = []
    for n in range(1, COPIES + 1):
        upload_token = _api(
            "POST",
            "/uploads",
            raw=_png_copy(png, n),
            headers={
                "Content-Type": "application/octet-stream",
                "X-Goog-Upload-Content-Type": "image/png",
                "X-Goog-Upload-Protocol": "raw",
            },
        )
        new_items.append(
            {
                "description": description[:1000],
                "simpleMediaItem": {"uploadToken": upload_token, "fileName": f"{room_key}-{stamp}-{n}.png"},
            }
        )
    r = _api("POST", "/mediaItems:batchCreate", {"albumId": aid, "newMediaItems": new_items})
    new_ids = []
    for result in r["newMediaItemResults"]:
        if "mediaItem" not in result:
            raise PhotosFailed(f"upload rejected: {result.get('status')}")
        new_ids.append(result["mediaItem"]["id"])
    old = [i["id"] for i in album_items(aid) if i["id"] not in new_ids]
    for start in range(0, len(old), 50):
        _api("POST", f"/albums/{aid}:batchRemoveMediaItems", {"mediaItemIds": old[start : start + 50]})
    state = _state()
    room = state.setdefault(room_key, {})
    room.pop("media_item_id", None)  # pre-2026-11-22 state held a single ID
    room.update({"album_id": aid, "media_item_ids": new_ids, "updated": time.strftime("%Y-%m-%d %H:%M:%S")})
    _save_state(state)
    return f"album {title!r} now holds only the new wallpaper ({COPIES} copies)" + (
        f", removed {len(old)} old" if old else ""
    )


def clear(room_key, title):
    aid = album_id(room_key, title, create=False)
    if not aid:
        return f"album {title!r} doesn't exist yet, nothing to clear"
    ids = [i["id"] for i in album_items(aid)]
    for start in range(0, len(ids), 50):
        _api("POST", f"/albums/{aid}:batchRemoveMediaItems", {"mediaItemIds": ids[start : start + 50]})
    state = _state()
    for k in ("media_item_id", "media_item_ids"):
        state.get(room_key, {}).pop(k, None)
    _save_state(state)
    return f"album {title!r} emptied ({len(ids)} removed)"


def status(room_key, title):
    if not TOKEN_FILE.exists():
        return "not signed in (run `wallpaper auth`)"
    aid = album_id(room_key, title, create=False)
    if not aid:
        return f"album {title!r} not created yet"
    items = album_items(aid)
    when = _state().get(room_key, {}).get("updated", "unknown")
    names = ", ".join(i.get("filename", "?") for i in items) or "empty"
    return f"album {title!r}: {names} (last set {when})"

# wallpaper

Puts a wallpaper (a background image or color, optionally with text) on the house TVs from oscar. Plan: [plans/completed/wallpaper-plan.md](../plans/completed/wallpaper-plan.md).

```mermaid
flowchart LR
    cli["wallpaper set --room den ... --apply"] --> render["oscar renders<br/>3840×2160 PNG"]
    render -- "catt (LAN, instant)" --> den["Den TV"]
    render -- "catt (LAN, instant)" --> lr["Living Room TV"]
    render -- upload --> denAlbum[("Google Photos<br/>Den Wallpaper")]
    render -- upload --> lrAlbum[("Google Photos<br/>Living Room Wallpaper")]
    denAlbum -. "ambient mode (when idle)" .-> den
    lrAlbum -. "ambient mode (when idle)" .-> lr
```

- **Cast** (catt): on screen right away. Takes over the TV, but not for good: the streamer drops it after a while (see [How long a cast stays up](#how-long-a-cast-stays-up)), and anyone casting something else replaces it.
- **Album** (Google Photos): the TV's screensaver shows it when idle. Can take a while to pick up a change.

### How long a cast stays up

Not reliably long. Tested 2026-11-22 with both TVs in standby (panel off): the cast image lasted somewhere between about 2 and 40 minutes, then the streamer went back to what it had before (Den went back to a paused Spotify session) or to nothing. It isn't a fixed timeout; it looks like the streamer's own sleep when the TV is off. Not yet measured on a TV that's on and being watched. Either way, the album is what keeps the wallpaper on screen afterwards.

`wallpaper stop` only ends the cast if the TV is still showing the wallpaper, so it won't stop whatever replaced it. `--force` stops whatever is casting.

## Install

On oscar:

```
cd ~/git/oscar/wallpaper && ./install.sh
```

Installs Pillow, PyYAML, the DejaVu font and [catt](https://github.com/skorokithakis/catt) (with pipx), links `/usr/local/bin/wallpaper` to `wallpaper.py` here, adds catt aliases (`catt -d den ...`), and, if `ufw` is on, allows the LAN to reach catt's image server on ports 45000-47000. (ufw is off on oscar today; the TVs fetched the image without a rule. Re-run `install.sh` if you turn ufw on.)

The first cast to a TV that's asleep can fail because the Google TV takes more than catt's fixed 10 seconds to start the media receiver. `wallpaper` retries once, which has been enough.

## Use

`set` and `clear` are dry runs unless you add `--apply`. A dry run renders `~/.local/share/oscar-wallpaper/out/preview-<room>.png` so you can look at it first.

```
wallpaper set --room den --image ~/pics/beach.jpg --text "Welcome home"            # preview only
wallpaper set --room den --image ~/pics/beach.jpg --text "Welcome home" --apply    # cast + album
wallpaper set --room all --color "#101820" --text "Happy Thanksgiving" --apply
wallpaper set --room living-room --text "Dinner's ready" --apply --cast-only       # album untouched
wallpaper set --room den --image ~/pics/fall.jpg --apply --album-only              # no takeover

wallpaper cast --room den        # re-cast the current wallpaper
wallpaper stop --room den        # end the cast (only if it's still the wallpaper)
wallpaper status                 # each TV and album
wallpaper clear --room den --apply
wallpaper history                # newest first
```

Text options: `--text "line one\nline two"`, `--text-color`, `--text-size` (line height as a fraction of the image height, default 0.08; shrinks automatically to fit), `--position` (`center`, `top`, `bottom`, `top-left`, `top-right`, `bottom-left`, `bottom-right`), `--backdrop` (`shadow`, `band`, `none`), `--font path.ttf`. Text stays inside a 7% margin in case a TV crops the edges.

Every wallpaper gets three semi-transparent dark boxes behind the overlays ambient mode draws: the Cast name and Wi-Fi network (top right), the weather and clock (bottom right) and the album name (bottom left). They keep those overlays readable on a bright image. The top-right and bottom-left boxes are sized from the room's `cast_name` and `album`, so each room's image is rendered separately. `--no-widget-boxes` leaves them out; positions and darkness are `widget_boxes()` and `WIDGET_BOX_ALPHA` in `render.py`.

`set` exits non-zero if the cast or the album update failed, and says which.

## Rooms

[rooms.yaml](rooms.yaml): one entry per TV. `--room` takes the key, or `all`.

| Key | Cast name | IP (DHCP-reserved) | Album |
|---|---|---|---|
| `den` | Den TV | 192.168.88.36 | Den Wallpaper |
| `living-room` | Living Room TV | 192.168.88.105 | Living Room Wallpaper |

A TV is found by its Cast name first (`catt scan`), then by the IP.

## Google Photos setup (once)

Done on 2026-11-22: project `oscar-wallpaper`, In production, client on oscar. These steps are for redoing it.

1. In [Google Cloud console](https://console.cloud.google.com/), create a project (e.g. `oscar-wallpaper`) and enable the **Photos Library API**. The console requires 2-Step Verification on the Google account.
2. **Google Auth Platform** (the OAuth consent screen): External, add your Google account as a test user, and **publish the app (In production)**. In *Testing*, Google expires the sign-in after 7 days and uploads stop. To publish, Branding needs a homepage URL and a privacy-policy URL on an authorized domain; ours are on GitHub Pages: `https://baron-hines.github.io/oscar-wallpaper/` and `…/privacy.html` (repo `baron-hines/baron-hines.github.io`), with `baron-hines.github.io` as the authorized domain. Run `wallpaper auth` again after publishing; a sign-in done while in Testing keeps its 7-day limit.
3. **Clients → Create client → Desktop app.** Download the JSON (the secret is only shown once) and put it on oscar at `~/.config/oscar-wallpaper/client_secret.json` (`chmod 600`).
4. `wallpaper auth`: open the printed URL anywhere, sign in with the Google account the TVs use for ambient mode, click through "Google hasn't verified this app", allow access, then paste the address of the page it lands on (`http://127.0.0.1:8085/?...`, which won't load) back into the terminal. If that prompt is gone (closed terminal, pasting doesn't work), run `wallpaper auth --finish '<address>'` instead; it uses the sign-in the last `wallpaper auth` started. The address's code expires about 10 minutes after you allow access.
5. `wallpaper set --room den --text "Hello" --apply --album-only` creates the `Den Wallpaper` album. Same for `living-room`.

oscar can only use albums it created. If you made a `Den Wallpaper` album by hand, rename or delete it first.

Each album holds **two copies** of the current wallpaper (`<room>-<time>-1.png` and `-2.png`). Ambient mode ignores an album with a single photo and shows Google's stock images instead (tested 2026-11-22). The copies differ only in a PNG text chunk, so they look the same on screen but Google Photos keeps them as two photos.

Google Photos keeps one copy of byte-identical images. Setting the same wallpaper twice, or the same one in both rooms, reuses the existing photos with their original file names, so `wallpaper status` can show `den-….png` in the Living Room album. It's the same picture.

Files (not in the repo): `~/.config/oscar-wallpaper/{client_secret,token,state}.json`, all mode 600, plus `auth-pending.json` while a sign-in is in progress.

## TV setup (once per TV)

On the TV: **Settings → System → Ambient mode** (or **Display & Sound → Screensaver**) → **Google Photos**, signed in as the same Google account, and select only that room's album. Set the slide speed to the slowest option. Changing the album selection can reset photo curation, so check it afterwards.

## Files

| Path | What |
|---|---|
| `~/.local/share/oscar-wallpaper/out/<room>.png` | current wallpaper (uploaded to the album) |
| `~/.local/share/oscar-wallpaper/out/<room>.jpg` | same, as JPEG (what gets cast) |
| `~/.local/share/oscar-wallpaper/out/preview-<room>.png` | last dry run |
| `~/.local/state/oscar-wallpaper/history.log` | what was set, newest first, last 300 (`WALLPAPER_HISTORY_MAX`) |

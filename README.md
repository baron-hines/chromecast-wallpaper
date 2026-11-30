# chromecast-wallpaper

Puts a wallpaper (a background image or color, optionally with text) on the house's Google TVs. It renders a 4K image with Pillow, casts it with [catt](https://github.com/skorokithakis/catt), and keeps a Google Photos album per TV for ambient mode.

It's made for [oscar](https://github.com/baron-hines/oscar), the home media server it runs on and grew out of, but it stands alone: oscar clones this repo and runs its `install.sh`, and holds no copy of the code. The plan that split it out of oscar is [chromecast-wallpaper-plan.md](http://192.168.88.19:8088/plans/planning/chromecast-wallpaper-plan/).

The CLI is still called `wallpaper` (it's a command, not the product name).

```mermaid
flowchart LR
    cli["wallpaper set --room den ... --apply"] --> render["renders<br/>3840×2160 PNG"]
    render -- "catt (LAN, instant)" --> den["Den TV"]
    render -- "catt (LAN, instant)" --> lr["Living Room TV"]
    render -- upload --> denAlbum[("Google Photos<br/>Den Wallpaper")]
    render -- upload --> lrAlbum[("Google Photos<br/>Living Room Wallpaper")]
    denAlbum -. "ambient mode (when idle)" .-> den
    lrAlbum -. "ambient mode (when idle)" .-> lr
```

- **Cast** (catt): on screen right away. Takes over the TV, but not for good: the streamer drops it after a while (see [How long a cast stays up](#how-long-a-cast-stays-up)), and anyone casting something else replaces it.
- **Album** (Google Photos): the TV's screensaver shows it when idle. The TV can take hours to pick up a change on its own; un-selecting and re-selecting the album in its ambient settings picks it up right away.

### How long a cast stays up

Not reliably long. Tested 2026-11-22 with both TVs in standby (panel off): the cast image lasted somewhere between about 2 and 40 minutes, then the streamer went back to what it had before (Den went back to a paused Spotify session) or to nothing. It isn't a fixed timeout; it looks like the streamer's own sleep when the TV is off. Not yet measured on a TV that's on and being watched. Either way, the album is what keeps the wallpaper on screen afterwards.

`wallpaper stop` only ends the cast if the TV is still showing the wallpaper, so it won't stop whatever replaced it. `--force` stops whatever is casting.

## Install

On oscar:

```
git clone git@github.com:baron-hines/chromecast-wallpaper.git ~/git/chromecast-wallpaper
cd ~/git/chromecast-wallpaper && ./install.sh
```

The clone is a sibling of `~/git/oscar`. `install.sh` needs sudo (it apt-installs packages and links `/usr/local/bin/wallpaper`).

It installs Pillow, PyYAML, the DejaVu font and catt (with pipx), links `/usr/local/bin/wallpaper` to `wallpaper.py` here, adds catt aliases (`catt -d den ...`), and, if `ufw` is on, allows the LAN to reach catt's image server on ports 45000-47000. (ufw is off on oscar today; the TVs fetched the image without a rule. Re-run `install.sh` if you turn ufw on.)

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

Done on 2026-11-22: project `oscar-wallpaper`, In production, client on oscar. The runtime paths and the Google Cloud project keep the old `oscar-wallpaper` name for now — the token on oscar was issued against them, and renaming them means re-authing and a new consent screen. The rename is the follow-up pass in the plan ([D12](http://192.168.88.19:8088/plans/planning/chromecast-wallpaper-plan/#d12-the-follow-up-rename)). These steps are for redoing it.

1. In [Google Cloud console](https://console.cloud.google.com/), create a project (e.g. `oscar-wallpaper`) and enable the **Photos Library API**. The console requires 2-Step Verification on the Google account.
2. **Google Auth Platform** (the OAuth consent screen): External, add your Google account as a test user, and **publish the app (In production)**. In *Testing*, Google expires the sign-in after 7 days and uploads stop. To publish, Branding needs a homepage URL and a privacy-policy URL on an authorized domain; ours are on GitHub Pages: `https://baron-hines.github.io/oscar-wallpaper/` and `…/privacy.html`, with `baron-hines.github.io` as the authorized domain. Those paths are on the live consent screen and don't move (repo [baron-hines/baron-hines.github.io](https://github.com/baron-hines/baron-hines.github.io); the page shows the product as chromecast-wallpaper). Run `wallpaper auth` again after publishing; a sign-in done while in Testing keeps its 7-day limit.
3. **Clients → Create client → Desktop app.** Download the JSON (the secret is only shown once) and put it on oscar at `~/.config/oscar-wallpaper/client_secret.json` (`chmod 600`).
4. `wallpaper auth`: open the printed URL anywhere, sign in with the Google account the TVs use for ambient mode, click through "Google hasn't verified this app", allow access, then paste the address of the page it lands on (`http://127.0.0.1:8085/?...`, which won't load) back into the terminal. If that prompt is gone (closed terminal, pasting doesn't work), run `wallpaper auth --finish '<address>'` instead; it uses the sign-in the last `wallpaper auth` started. The address's code expires about 10 minutes after you allow access.
5. `wallpaper set --room den --text "Hello" --apply --album-only` creates the `Den Wallpaper` album. Same for `living-room`.

oscar can only use albums it created. If you made a `Den Wallpaper` album by hand, rename or delete it first.

### What ambient mode needs

Tested on the den TV, 2026-11-22 to 2026-11-25:

- **Curate photos off** in the TV's ambient settings. With it on, Google filters out images like ours and shows its stock photos.
- **At least 4 distinct photos** in the album. With 1, 2 or 3, the TV mixes in or falls back to stock photos. Near-identical images count as one: 5 copies of one picture with invisible differences failed, while the same text on 4 different background colors worked.

`wallpaper set` puts **two copies** of one image in the album (`<room>-<time>-1.png` and `-2.png`, differing only in a PNG text chunk), so on its own it isn't enough for ambient mode. Fill the album with at least four different images instead.

Google Photos keeps one copy of byte-identical images. Setting the same wallpaper twice, or the same one in both rooms, reuses the existing photos with their original file names, so `wallpaper status` can show `den-….png` in the Living Room album. It's the same picture.

The Photos Library API can't delete photos, only take them out of an album. Anything oscar removes from an album stays in the Google Photos library until someone trashes it at photos.google.com.

Files (not in the repo): `~/.config/oscar-wallpaper/{client_secret,token,state}.json`, all mode 600, plus `auth-pending.json` while a sign-in is in progress.

## TV setup (once per TV)

On the TV: **Settings → System → Ambient mode** (or **Display & Sound → Screensaver**) → **Google Photos**, signed in as the same Google account, and select only that room's album. Turn **Curate photos** off and set the slide speed to the slowest option. Changing the album selection can turn curation back on, so check it afterwards.

## Lining up the widget boxes

The box positions in `widget_boxes()` were fitted to photos of the den TV. To check or refit them (for the living-room TV, or after a Google TV update moves the overlays), use [grid_test.py](grid_test.py):

```
python3 ~/git/chromecast-wallpaper/grid_test.py --room den --label "GRID 1" --apply
```

It replaces the room's album with four grid images (lines every 1% of the frame, thicker and numbered every 5%) carrying that room's boxes and the label, so a photo shows which round it is. Re-select the album on the TV, photograph the screen **straight on** (from an angle, the bezel hides the far edge and the perspective throws off the reading), and read where each overlay sits against the lines. Without `--apply` it only writes the images to `~/.local/share/oscar-wallpaper/grid/`. Set the real wallpaper again when done.

The overlays drift a little over time, likely to avoid burn-in: the album name's left edge was seen anywhere from 0.023 to 0.036 of the frame width. Size the boxes for that range rather than one photo.

## Files

| Path | What |
|---|---|
| `~/.local/share/oscar-wallpaper/out/<room>.png` | current wallpaper (uploaded to the album) |
| `~/.local/share/oscar-wallpaper/out/<room>.jpg` | same, as JPEG (what gets cast) |
| `~/.local/share/oscar-wallpaper/out/preview-<room>.png` | last dry run |
| `~/.local/share/oscar-wallpaper/grid/` | `grid_test.py`'s images |
| `~/.local/state/oscar-wallpaper/history.log` | what was set, newest first, last 300 (`WALLPAPER_HISTORY_MAX`) |

## Developing

The code is six Python scripts and `install.sh`:

| File | What |
|---|---|
| `wallpaper.py` | the CLI (`set`, `cast`, `stop`, `status`, `clear`, `auth`, `history`) |
| `render.py` | the 4K image: picture, text, and the ambient-mode widget boxes |
| `cast.py` | catt: find a TV, cast, stop, report status |
| `photos.py` | Google Photos: OAuth sign-in, albums, uploads, status |
| `grid_test.py` | grid images for lining up the widget boxes |
| `rooms.yaml` | one entry per TV |

Run [the checks](#run-the-checks) before opening a PR; CI runs the same ones. [AGENTS.md](AGENTS.md) has the instructions for working on it with an AI agent, and the prompts for the common jobs.

## Run the checks

`./scripts/check.sh` runs what CI runs: ruff, pytest and shellcheck. It needs [uv](https://docs.astral.sh/uv/) on the PATH (the same one CI uses) and runs locally on oscar, not just in CI:

```
./scripts/check.sh            # all three
./scripts/check.sh tests      # just pytest:  ./scripts/check.sh pytest | lint | shell
```

Python 3.10 or newer (the code uses `X | None` types and `fcntl`, so it runs on Linux; oscar has 3.12). The tests never cast or upload: they render in memory, parse the CLI, and check the album copy's bytes.
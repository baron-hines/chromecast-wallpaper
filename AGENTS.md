# AGENTS.md

Instructions for a coding agent working on this repo. Read the whole file before starting.

## What this is

A tool that puts a wallpaper on a Google TV: the image is rendered with Pillow, cast to the TV with catt, and also kept in a Google Photos album that Google TV ambient mode shows when the TV is idle. It was split out of [baron-hines/oscar](https://github.com/baron-hines/oscar), where it is still what puts wallpapers on the house TVs, but it stands alone: any Google TV, any Google Photos account.

Where to start:

- `wallpaper --help` — every command and flag, with dry run as the default for `set` and `clear`.
- `install.sh` — what a machine needs (run it on the machine that casts; it needs sudo for apt and the `/usr/local/bin` link).
- `README.md` — setup, Google Photos, ambient mode, how the pieces fit.

This repo is deliberately different from oscar's AGENTS.md: there is no Forgejo CI, no coding-agent service, and nothing that fixes up a missing trailer or pushes a branch for you.

## Attribution

Every commit ends with:

```
Co-Authored-By: Claude Code <model> <noreply@anthropic.com>
```

Every PR body and every comment ends with:

```
🤖 Generated with [Claude Code](https://claude.com/claude-code) · <model>
```

- `<agent>` is the tool as a link (Claude Code, OpenHands, opencode, Codex…), `<model>` the real model name, not an alias.
- Read the model immediately before posting — never from memory or an earlier step. If it can't be read, leave it out rather than guess.
- One footer only; don't add one to text that already ends with one.

Nothing else enforces this here (there is no coding-agent service to add a missing trailer), so it is the agent's job.

## The prompt library

The reusable instructions for working on this project. The owner picks one of these and pastes it; the agent treats it as its instructions. Each says what to read first, what done looks like, and what it must not do.

### Add an image source

> Add a new way to get the wallpaper image into `render.py`'s input path: a URL, video frame, a local folder picked at random or a generated gradient. Read `render.py`, `wallpaper.py`'s `cmd_set` and `tests/test_wallpaper.py` first. Keep `set` a dry run unless `--apply` is given. Wire it as a new flag or `Spec` field next to `--image`/`--color`, document it in `wallpaper.py`'s docstring, `--help` and the README, add a test that renders with it. Done means `./scripts/check.sh` passes and the dry-run preview is visibly right. Don't change the rendered size or the widget boxes.

### Add a room or TV

> Add a room to `rooms.yaml`: the cast device name exactly as `catt scan` reports it and the name of that room's Google Photos album. Read `rooms.yaml`, the README's Rooms section and `grid_test.py` first. Check the album exists in the Google Photos library (the API can't create albums here; the owner makes them by hand). After installing, run `wallpaper status` and a dry-run `wallpaper set` on the host that casts. Then say what to check on the TV: the room's wallpaper arrives while casting, and after the TV sleeps the ambient mode shows the new album with the clock over the right-hand box (`grid_test.py` checks where the boxes land). Done means `./scripts/check.sh` passes and the owner has the two TV-side checks listed. Don't touch other rooms' albums.

### Change the overlay boxes

> Change the dark boxes that ambient mode's clock and Cast info sit on. Read `render.py`'s `widget_boxes`, `grid_test.py` and `tests/test_wallpaper.py` first. Measure where the boxes land on a real TV with `grid_test.py` before and after, and keep the generator and the test (`test_widget_boxes_*`) in step. Done means `./scripts/check.sh` passes and the new positions are written down with the measurement. Don't move the boxes off-frame or make them opaque.

### Check a Google API assumption

> Probe one Google Photos API behaviour against the live library and write down exactly what came back — the repeatable version of the probe that produced the findings in the README and on the project page. Read the README's Google Photos section and `photos.py` first. Use the existing token (`wallpaper auth` if needed); read only, unless the probe is about adding, in which case use a scratch album made for the probe and say so. Done means a short record of what was tried, what came back, and what it means for the code. Boundaries: the API can't delete anything, so never promise the code can empty or delete an album there; never touch albums other than the scratch one; the token is the owner's only Google auth, so never print it, copy it into repo files or send it anywhere.

### Cut a release

> Cut a release: bump `version` in `pyproject.toml`, commit, tag it `v<version>` and write the notes — newest first, one line per user-visible change. Read `README.md`, `pyproject.toml` and `git log` since the last tag first. Done means `./scripts/check.sh` passes on the tagged commit, the notes say what changed for someone running the tool, and both end with the attribution footer. Don't tag a commit whose CI is red, don't force-push a tag, and don't publish to PyPI (this isn't packaged there).

### Run the checks

> Run `./scripts/check.sh` (ruff lint and format, pytest, shellcheck), fix anything it reports, and run it again until it passes. Read nothing else first unless a check fails. Done means "checks passed: all" and the working tree contains only intended changes. Don't skip or weaken a check to make it pass; fix the change instead. These are the same checks CI runs, so a change is checked before it's pushed.
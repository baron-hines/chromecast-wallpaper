#!/usr/bin/env bash
# Run on oscar from this folder:  ./install.sh
# Installs what `wallpaper` needs and links it into /usr/local/bin. Safe to re-run.
set -euo pipefail
cd "$(dirname "$0")"
HERE=$(pwd)

sudo apt-get install -y -qq python3-pil python3-yaml fonts-dejavu-core pipx >/dev/null
pipx install catt >/dev/null 2>&1 || pipx upgrade catt >/dev/null
pipx ensurepath >/dev/null 2>&1 || true

chmod 755 wallpaper.py
sudo ln -sfn "$HERE/wallpaper.py" /usr/local/bin/wallpaper

# catt aliases, so `catt -d den ...` works by hand too
mkdir -p ~/.config/catt
python3 - <<'EOF'
import configparser, pathlib, yaml
rooms = yaml.safe_load(open("rooms.yaml"))
p = pathlib.Path("~/.config/catt/catt.cfg").expanduser()
cfg = configparser.ConfigParser()
cfg.read(p)
for s in ("options", "aliases"):
    cfg.has_section(s) or cfg.add_section(s)
for key, room in rooms.items():
    cfg["aliases"][key] = room["cast_name"]
with open(p, "w") as f:
    cfg.write(f)
EOF

# The TVs fetch the image from catt's web server on oscar (random port 45000-47000).
if command -v ufw >/dev/null && sudo ufw status | grep -q "Status: active"; then
  sudo ufw allow from 192.168.88.0/24 to any port 45000:47000 proto tcp comment "catt -> TVs" >/dev/null
  echo "ufw: allowed 45000-47000/tcp from the LAN for catt"
fi

mkdir -p ~/.config/oscar-wallpaper && chmod 700 ~/.config/oscar-wallpaper
echo "installed: $(command -v wallpaper)  catt: $(~/.local/bin/catt --version 2>/dev/null || catt --version)"
echo "try:  wallpaper status   then   wallpaper set --room den --text 'Hello' --apply --cast-only"

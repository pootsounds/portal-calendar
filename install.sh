#!/usr/bin/env bash
# Installs Portal Calendar on Raspberry Pi OS (Bookworm or later), Pi 3/4/5/Zero 2.
# Run from inside the portal_calendar folder:   bash install.sh
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_USER="$(id -un)"

echo "==> Installing system packages"
sudo apt-get update
sudo apt-get install -y python3-venv python3-pip python3-pil python3-numpy \
  python3-spidev python3-rpi-lgpio python3-gpiozero git fonts-dejavu-core fonts-dejavu-extra || \
sudo apt-get install -y python3-venv python3-pip python3-pil python3-numpy \
  python3-spidev python3-rpi.gpio python3-gpiozero git fonts-dejavu-core fonts-dejavu-extra

echo "==> Enabling SPI (the e-ink HAT talks over SPI)"
sudo raspi-config nonint do_spi 0

echo "==> Creating Python environment"
# --system-site-packages reuses apt's Pillow/GPIO libraries (no slow compiling on a Pi 3)
python3 -m venv --system-site-packages "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --upgrade pip
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"

echo "==> Installing the Waveshare e-Paper driver (only the Python part of their repo)"
SRC="$HOME/waveshare-e-Paper"
if [ ! -d "$SRC" ]; then
  git clone --depth 1 --filter=blob:none --sparse https://github.com/waveshareteam/e-Paper.git "$SRC"
  git -C "$SRC" sparse-checkout set RaspberryPi_JetsonNano/python
fi
"$APP_DIR/.venv/bin/pip" install --no-deps "$SRC/RaspberryPi_JetsonNano/python"

echo "==> Downloading the condensed signage font (Barlow Condensed, SIL Open Font License)"
mkdir -p "$APP_DIR/fonts"
for f in BarlowCondensed-Medium.ttf BarlowCondensed-SemiBold.ttf BarlowCondensed-Regular.ttf; do
  [ -f "$APP_DIR/fonts/$f" ] || curl -fsSL -o "$APP_DIR/fonts/$f" \
    "https://raw.githubusercontent.com/google/fonts/main/ofl/barlowcondensed/$f" || \
    echo "   (couldn't download $f - falling back to DejaVu Sans Condensed)"
done

echo "==> Installing the systemd service"
sudo tee /etc/systemd/system/portal-calendar.service >/dev/null <<EOF
[Unit]
Description=Portal e-ink calendar
After=network-online.target time-sync.target
Wants=network-online.target

[Service]
User=$APP_USER
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/.venv/bin/python $APP_DIR/app.py
Environment=PYTHONUNBUFFERED=1
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF
sudo usermod -aG spi,gpio "$APP_USER" || true
sudo systemctl daemon-reload
sudo systemctl enable --now portal-calendar

IP="$(hostname -I | awk '{print $1}')"
echo
echo "Done. Open http://$(hostname).local:8080 or http://$IP:8080 from a phone or computer on the same network."
echo "Logs: journalctl -u portal-calendar -f"

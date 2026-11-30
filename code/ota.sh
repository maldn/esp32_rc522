#!/bin/sh
# Compile the sketch and push it over WiFi to a device (ArduinoOTA).
#
#   ./ota.sh 192.168.1.50
#   NO_BUILD=1 ./ota.sh <ip>     push the existing build without compiling
#
# Core and libraries are pinned in sketch.yaml (downloaded automatically).
# The OTA password is read from OTA_PASSWORD in secrets.h, if defined there.
# The device connects back to this PC to fetch the firmware, so a local
# firewall must allow incoming TCP connections from it.
set -eu

cd "$(dirname "$0")"

[ $# -eq 1 ] || { echo "usage: $0 <ip-or-hostname>" >&2; exit 2; }
host=$1

if [ -z "${NO_BUILD:-}" ]; then
    arduino-cli compile --output-dir build .
fi

password=$(sed -n 's/^[[:space:]]*#define[[:space:]]\{1,\}OTA_PASSWORD[[:space:]]\{1,\}"\(.*\)".*/\1/p' secrets.h)

arduino-cli upload --port "$host" --protocol network --input-dir build \
    --upload-field password="$password" .

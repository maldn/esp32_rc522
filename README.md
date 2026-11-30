# esp32_rc522

RFID reader: a DOIT ESP32 DevKit v1 wired to an RC522. When a card is read, its
UID is sent to a webhook (`GET <WEBHOOK_URL><uid>`). Comes with a 3D-printable
case that has a card slot.

- `code/` – Arduino sketch
- `case/` – case script (Python solid2 → OpenSCAD) and generated `.scad`/`.stl`

## Firmware

Needs `arduino-cli`; core and library versions are pinned in `code/sketch.yaml`.

```sh
cd code
cp secrets.h.example secrets.h   # WiFi, webhook URL, optional hostname / OTA password
arduino-cli compile --upload --port /dev/ttyUSB0 .   # first flash over USB
./ota.sh <ip-or-hostname>                            # later updates over WiFi
```

Wiring: RC522 on the default SPI pins (SCK 18, MISO 19, MOSI 23), SS on GPIO 5, 3.3 V.

## Case

Needs `uv` (or a python (v)env with solidpython2 installed) and `openscad`.

```sh
uv run case/case.py              # base + long_lid / short_lid
uv run case/case.py --assembly   # also write assembly .scad files for a visual check
```

One base and two lids that differ in where the card slot is: `long_lid`
(slot in the long side) and `short_lid` (slot in the short side, opposite
the USB port). Parameters are at the top of `case.py`.

## License

[WTFPL](LICENSE). Except: `code/code.ino` is based on a Random Nerd Tutorials example, whose permission notice in the file header still applies to those parts.

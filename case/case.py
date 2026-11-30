#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["solidpython2>=2.1"]
# ///
#
# ESP32 DevKit v1 + RC522 case, stepped pocket: each board is tucked in by
# its own width/length, with generous vertical room. Card slot between base
# and lid, RPi-style lid (inner lip + snap ridges).
#
# Stack (bottom -> top):
#   DOIT ESP32 DevKit v1, module-down on two standoff rails, lengthwise, micro-USB at
#     the y=0 wall (socket flush with the module underside)
#   wires between the boards
#   RC522 on top of four thin corner walls around the ESP32; pin header
#     at the USB end (y=0, open), crystal on top
#   card on the base top, under the lid
#
#   uv run case.py        (needs uv and openscad; uv installs solid2 by itself)
# builds ONE base and two lids; the card slot is entirely in
# the lid, so the lid decides where the card goes in:
#   long_lid   slot in the long x=max wall
#   short_lid  slot in the short y=max wall, opposite the USB
# each as .scad + ASCII .stl in print orientation. With --assembly it also
# writes {long,short}_assembly.scad (lid in place + dummy boards +
# card) for a visual check in OpenSCAD.
#
# Coordinate system: origin = outer bottom corner of the base, z=0 = bed.
# x = board width, y = board length.

import subprocess
import sys
from pathlib import Path

from solid2 import cube, cylinder, hull, set_global_fn

set_global_fn(64)

# ---------------------------------------------------------------- parameters
CLEARANCE = 0.3  # gap around each board per side
RIB = 1.2  # thin corner walls around the ESP32 that carry the RC522 (3 perimeters)
CORNER_L = 10.0  # arm length of those corner walls
STUB_L = 10.0  # short walls at the front/back ends that hold the RC522 sideways
STUB_T = 1.2
FIT = 0.2  # gap between lid lip and base per side
CORNER_R = 2.0

# The DevKit lies module-down; its micro-USB socket is flush with the module,
# and the plug overmold is centred on the socket. So the ESP32 is lifted on
# standoffs (ESP_Z) until the plug clears the table; the floor itself is thin.
FLOOR = 1.2
USB_EDGE = 0.55  # wall left below the USB cutout
STANDOFF_T = 1.6  # two cross rails the ESP32 lies on (they also brace the corner walls)

# boards (w = x, l = y, t = PCB thickness)
ESP32 = dict(w=28.3, l=51.5, t=1.6)  # DOIT ESP32 DevKit v1, 30 pin (confirmed)
RC522 = dict(w=40.0, l=60.0, t=1.6)
ESP32_H = 6.4  # DevKit incl. module (measured 8 mm stack - 1.6 RC522 PCB)
WIRE_SPACE = 2.5  # wires between the boards
RC522_TOP_H = 4.0  # crystal on top of the RC522 (HC-49S ~3.5) + margin

# card (ISO ID-1)
CARD = dict(w=54.0, l=85.6, t=0.76)
CARD_CLR = 0.8  # per side
CARD_GAP = 0.8  # above the card

# funnel at the slot mouth: the opening flares out over the last FUNNEL_D mm
FUNNEL_D = 6.0  # how deep the flare reaches into the slot
FUNNEL_SIDE = 2.0  # wider per side at the mouth
FUNNEL_UP = 0.9  # higher at the mouth (cut into the lid plate, leaves 0.6)
FUNNEL_DOWN = 1.5  # lower at the mouth (chamfer on the base's top edge)
FUNNEL_DOWN_D = 1.8  # depth of that base chamfer (stays in the outer wall)

# micro-USB cutout (plug overmold ~11x7) in the y=0 wall, centred on the ESP32
USB_W = 13.0
USB_H = 9.5
USB_Z_ABOVE_FLOOR = 1.5  # socket centre above the ESP32 underside

# lid: same lip/snap values as ../../rpi_rfid_hat/case (fit near perfect)
LID_T = 1.5
LIP_T = 1.2
LIP_H = 2.5
SNAP_R = 0.6
GROOVE_R = SNAP_R + 0.2
SNAP_LEN = 20.0
BASE_WALL = 2.0  # base wall outside the lip channel

EPS = 0.01

# ---------------------------------------------------------------- derived (common)
CHANNEL = LIP_T + 2 * FIT
WALL = BASE_WALL + CHANNEL

ESP_X = ESP32["w"] + 2 * CLEARANCE
ESP_Y = ESP32["l"] + 2 * CLEARANCE
RC_X = RC522["w"] + 2 * CLEARANCE
RC_Y = RC522["l"] + 2 * CLEARANCE
SLOT_W = CARD["w"] + 2 * CARD_CLR
SLOT_H = CARD["t"] + CARD_GAP

# The ESP32 lies on standoffs, just high enough for the plug to clear the table
ESP_Z = max(FLOOR, USB_EDGE + USB_H / 2 - USB_Z_ABOVE_FLOOR)  # ESP32 underside (module)
LEDGE_Z = ESP_Z + ESP32_H + WIRE_SPACE  # RC522 PCB bottom
DECK_Z = LEDGE_Z + RC522["t"] + RC522_TOP_H  # base top, card rests here
LID_TOP_Z = DECK_Z + SLOT_H + LID_T
SNAP_Z = DECK_Z - LIP_H / 2
USB_Z = ESP_Z + USB_Z_ABOVE_FLOOR

assert ESP_X <= RC_X and ESP_Y <= RC_Y, "ESP32 must fit under the RC522"
assert USB_Z - USB_H / 2 >= 0.5, "USB plug would stick out below the case"
assert USB_Z + USB_H / 2 <= LEDGE_Z, "USB cutout reaches into the RC522 zone"
assert LID_T - FUNNEL_UP >= 0.5, "funnel leaves too little lid plate at the mouth"
assert FUNNEL_SIDE <= WALL - 1.2, "funnel leaves too little lid frame at the mouth"
assert DECK_Z - LIP_H > LEDGE_Z, "lip channel reaches down to the ledge"


# ---------------------------------------------------------------- helpers
def rounded_box(x, y, z, r):
    return hull()(
        *[
            cylinder(r=r, h=z).translate(px, py, 0)
            for px in (r, x - r)
            for py in (r, y - r)
        ]
    )


def box(x0, y0, x1, y1, z0, z1):
    return cube([x1 - x0, y1 - y0, z1 - z0]).translate(x0, y0, z0)


# One base for both variants: interior rectangle R (inside the lip channel) =
# RC522 length x card-slot width. The channel + snap grooves run around all 4
# sides; each lid only uses 3 of them (its lip is open towards its slot).
RX = max(RC_X, SLOT_W)
RY = max(RC_Y, SLOT_W)
OX = RX + 2 * WALL
OY = RY + 2 * WALL
R0, RX1, RY1 = WALL, WALL + RX, WALL + RY


def frame(grow_out, grow_in, z0, z1, open_side=None):
    """Ring around R from R+grow_in to R+grow_out; open_side "x"/"y" removes
    the side at x=max / y=max (inner cut-out runs through)."""
    ix1 = OX + 1 if open_side == "x" else RX1 + grow_in
    iy1 = OY + 1 if open_side == "y" else RY1 + grow_in
    return box(R0 - grow_out, R0 - grow_out, RX1 + grow_out, RY1 + grow_out, z0, z1) - box(
        R0 - grow_in, R0 - grow_in, ix1, iy1, z0 - 1, z1 + 1
    )


def snaps(r, length, grow, sides):
    """Horizontal cylinders centred on the given ring sides ("x" = the two
    sides at x=const, "y" = the two at y=const)."""
    out = None
    if "x" in sides:
        c = cylinder(r=r, h=length).rotate(-90, 0, 0)
        y = (R0 + RY1 - length) / 2
        out = c.translate(R0 - grow, y, SNAP_Z) + c.translate(RX1 + grow, y, SNAP_Z)
    if "y" in sides:
        c = cylinder(r=r, h=length).rotate(0, 90, 0)
        x = (R0 + RX1 - length) / 2
        pair = c.translate(x, R0 - grow, SNAP_Z) + c.translate(x, RY1 + grow, SNAP_Z)
        out = pair if out is None else out + pair
    return out


def wedge(slot, c0, c1, widen, depth, zf0, zf1, zi0, zi1):
    """Hull between a slab at the slot's outer face (c0-widen..c1+widen across,
    z zf0..zf1, sticking 1 mm out) and a slab `depth` further in (c0..c1,
    z zi0..zi1). c = y for the long slot (face x=OX), x for the short one."""
    if slot == "long":
        outer = box(OX - EPS, c0 - widen, OX + 1, c1 + widen, zf0, zf1)
        inner = box(OX - depth - EPS, c0, OX - depth, c1, zi0, zi1)
    else:
        outer = box(c0 - widen, OY - EPS, c1 + widen, OY + 1, zf0, zf1)
        inner = box(c0, OY - depth - EPS, c1, OY - depth, zi0, zi1)
    return hull()(outer, inner)


def slot_span(slot):
    """Card pocket extent across the slot (y for long, x for short)."""
    c0 = R0 + ((RY if slot == "long" else RX) - SLOT_W) / 2
    return c0, c0 + SLOT_W


class Case:
    """slot = "long" (slot in the x=OX wall) or "short" (y=OY wall).
    Only the lid (and the card dummy) depends on it."""

    def __init__(self, slot):
        self.slot = slot
        self.ox, self.oy = OX, OY
        # board pockets: centred in x, flush with the USB wall (y=WALL)
        cx = OX / 2
        self.rc = (cx - RC_X / 2, WALL, cx + RC_X / 2, WALL + RC_Y)
        self.esp = (cx - ESP_X / 2, WALL, cx + ESP_X / 2, WALL + ESP_Y)
        self.usb_x = cx
        # card pocket in the lid (open towards the slot), centred across R
        if slot == "long":
            y0 = R0 + (RY - SLOT_W) / 2
            self.card = (R0, y0, OX + 1, y0 + SLOT_W)
        else:
            x0 = R0 + (RX - SLOT_W) / 2
            self.card = (x0, R0, x0 + SLOT_W, OY + 1)

    def depth(self):
        """How far the card goes in."""
        return (OX if self.slot == "long" else OY) - WALL

    def usb_cutout(self):
        r = 2.0
        return hull()(
            *[
                cylinder(r=r, h=WALL + 2).rotate(-90, 0, 0).translate(x, -1, z)
                for x in (self.usb_x - USB_W / 2 + r, self.usb_x + USB_W / 2 - r)
                for z in (USB_Z - USB_H / 2 + r, USB_Z + USB_H / 2 - r)
            ]
        )

    # ------------------------------------------------------------ parts
    def base(self):
        body = rounded_box(self.ox, self.oy, DECK_Z, CORNER_R)
        # one open cavity down to the floor. The ESP32 is held by four thin
        # corner walls whose top edge is the ledge the RC522 rests on. The RC522 is held lengthwise
        # by the end walls and sideways by four short stubs at the front/back.
        # No wall inside the lip channel: the lip only touches the outer wall
        # (like the RPi case). A lip between two walls was extremely tight.
        cavity = box(R0, R0, RX1, RY1, FLOOR, DECK_Z + 1)
        rx0, ry0, rx1, ry1 = self.rc
        stubs = None
        for sx0, sx1 in ((rx0 - STUB_T, rx0), (rx1, rx1 + STUB_T)):
            for sy0, sy1 in ((ry0 - EPS, ry0 + STUB_L), (ry1 - STUB_L, ry1 + EPS)):
                st = box(sx0, sy0, sx1, sy1, FLOOR - EPS, DECK_Z - LIP_H)  # stay below the lid lip
                stubs = st if stubs is None else stubs + st
        ex0, ey0, ex1, ey1 = self.esp
        # four corner walls: straight at the USB end (attached to the front
        # wall), L-shaped at the far end (they also stop the ESP32 lengthwise)
        ribs = box(ex0 - RIB, ey0 - 1, ex1 + RIB, ey1 + RIB, FLOOR - EPS, LEDGE_Z) - box(
            ex0, ey0 - 2, ex1, ey1, FLOOR - 1, LEDGE_Z + 1
        )
        ribs -= box(ex0 - RIB - 1, ey0 + CORNER_L, ex1 + RIB + 1, ey1 - CORNER_L, FLOOR - 1, LEDGE_Z + 1)
        ribs -= box(ex0 + CORNER_L, ey1 - 1, ex1 - CORNER_L, ey1 + RIB + 1, FLOOR - 1, LEDGE_Z + 1)
        # standoffs: a rail under the USB socket and one under the module can
        if ESP_Z > FLOOR:
            for y0 in (ey0 + 1.5, ey1 - CORNER_L + 1.5):
                ribs += box(ex0 - EPS, y0, ex1 + EPS, y0 + STANDOFF_T, FLOOR - EPS, ESP_Z)
        channel = frame(CHANNEL, 0, DECK_Z - LIP_H, DECK_Z + 1)
        grooves = snaps(GROOVE_R, SNAP_LEN + 4, CHANNEL, "xy")
        body = body - cavity + ribs + stubs - channel - grooves - self.usb_cutout()
        # lead-in chamfer on the top edge of both possible slot sides
        for sl in ("long", "short"):
            body -= wedge(sl, *slot_span(sl), FUNNEL_SIDE, FUNNEL_DOWN_D,
                          DECK_Z - FUNNEL_DOWN, DECK_Z + 1, DECK_Z - EPS, DECK_Z + 1)
        return body

    def lid(self):
        top = rounded_box(self.ox, self.oy, SLOT_H + LID_T, CORNER_R).translate(0, 0, DECK_Z)
        slot = box(*self.card, DECK_Z - EPS, DECK_Z + SLOT_H)
        long_ = self.slot == "long"
        # lip on 3 sides (a 4th one under the slot would hang in mid-air);
        # ridges on the two lip sides parallel to the card
        lip = frame(CHANNEL - FIT, FIT, DECK_Z - LIP_H, DECK_Z + EPS, "x" if long_ else "y")
        ridges = snaps(SNAP_R, SNAP_LEN, CHANNEL - FIT, "y" if long_ else "x")
        funnel = wedge(self.slot, *slot_span(self.slot), FUNNEL_SIDE, FUNNEL_D,
                       DECK_Z - EPS, DECK_Z + SLOT_H + FUNNEL_UP, DECK_Z - EPS, DECK_Z + SLOT_H)
        return top - slot - funnel + lip + ridges

    def dummies(self):
        ex0, ey0 = self.esp[0] + CLEARANCE, self.esp[1] + CLEARANCE
        esp = (
            cube([ESP32["w"], ESP32["l"], ESP32["t"]]).translate(0, 0, ESP32_H - ESP32["t"])
            + cube([18, 25.5, 3.2]).translate((ESP32["w"] - 18) / 2, ESP32["l"] - 25.5, ESP32_H - ESP32["t"] - 3.2)
            + cube([8, 5.5, 3.0]).translate((ESP32["w"] - 8) / 2, -0.5, ESP32_H - ESP32["t"] - 3.0)
        ).translate(ex0, ey0, ESP_Z)
        rx0, ry0 = self.rc[0] + CLEARANCE, self.rc[1] + CLEARANCE
        rc = (
            cube([RC522["w"], RC522["l"], RC522["t"]])
            + cube([11, 4.5, 3.5]).translate(RC522["w"] - 16, 20, RC522["t"])  # crystal
            + cube([21, 2.5, 3]).translate((RC522["w"] - 21) / 2, 1.5, -3)  # header pins
        ).translate(rx0, ry0, LEDGE_Z)
        if self.slot == "long":
            card = cube([CARD["l"], CARD["w"], CARD["t"]]).translate(
                self.card[0], self.card[1] + CARD_CLR, DECK_Z)
        else:
            card = cube([CARD["w"], CARD["l"], CARD["t"]]).translate(
                self.card[0] + CARD_CLR, self.card[1], DECK_Z)
        return esp.color("blue", 0.7) + rc.color("green", 0.7) + card.color("white", 0.8)


# ---------------------------------------------------------------- output
if __name__ == "__main__":
    here = Path(__file__).parent
    base_print = Case("long").base()  # same base for both lids
    base_print.save_as_scad(here / "base.scad")
    for slot in ("long", "short"):
        c = Case(slot)
        prefix = slot
        # lid flipped: plate on the bed, frame + lip up
        lid_print = c.lid().translate(0, 0, -LID_TOP_Z).rotate(180, 0, 0).translate(0, c.oy, 0)
        lid_print.save_as_scad(here / f"{prefix}_lid.scad")
        if "--assembly" in sys.argv:  # visual check: lid in place + dummy boards + card
            (c.base().color("lightgray") + c.lid().color("orange", 0.5) + c.dummies()).save_as_scad(
                here / f"{prefix}_assembly.scad")
        print(f"{prefix}: outer {c.ox:.1f} x {c.oy:.1f} x {LID_TOP_Z:.1f} mm, "
              f"card depth {c.depth():.1f} mm")
    for name in ("base", "long_lid", "short_lid"):
        subprocess.run(
            ["openscad", "--export-format", "asciistl", "-q",
             "-o", str(here / f"{name}.stl"), str(here / f"{name}.scad")],
            check=True,
        )
    print(f"ledge z={LEDGE_Z:.1f}, deck z={DECK_Z:.1f}, slot {SLOT_W:.1f} x {SLOT_H:.2f} mm")

# Desk enclosure: "Ink & Seal"

A slim white portrait frame on a low black base with a thin red line. The
Raspberry Pi 3 B and the Waveshare e-Paper Driver HAT (rev 2.2) lie flat inside
the base and are the weight that keeps it standing. About 21 cm tall, 12 degree
tilt, ~300 g printed.

![Ink & Seal](out/renders/chosen.png)

## Files

| Part | File (Bambu Studio) | Colour | Size (mm) |
|---|---|---|---|
| Frame | `out/print/1-frame-white.3mf` | white | 127 x 196 x 10 |
| Back cover | `out/print/2-back-cover-white.3mf` | white | 123 x 177 x 2 |
| Base | `out/print/3-base-black-red-stripe.3mf` | black + red line | 146 x 100 x 32 |
| Bottom plate | `out/print/4-bottom-plate-black.3mf` | black | 141 x 95 x 6 |

Every file is already in print orientation (frame face-down, base upside down,
plate and cover flat). STEP and STL copies are in `out/` for editing.

## Printing (P1S, PLA, 0.4 nozzle)

- Profile: 0.20mm Standard, 4 walls, 15-20 % infill, no supports.
- Plate: textured PEI. The frame prints face-down, so the plate texture becomes
  the front finish.
- Base stripe without an AMS: slice the base, drag the layer slider and add
  colour changes:
  - layer 25 (5.00 mm): change to red
  - layer 33 (6.60 mm): change back to black

  (With a different layer height, `python case.py` prints the matching layers.)

## Hardware

- 24-pin 0.5 mm FFC extension board + 150 mm "same side" FFC cable
- 8x M2.5 heat-set inserts, 4x M2.5 countersunk screws (back cover)
- 2x 11 mm M2.5 standoffs (HAT on the Pi)
- 6x M3 heat-set inserts, 6x M3x8 screws (base plate and frame tenon)
- 4x 10 mm rubber feet, thin foam tape behind the panel

## Assembly

1. Melt the inserts in: 4x M2.5 in the frame back, 4x M2.5 in the plate's Pi
   standoffs, 4x M3 in the base bosses, 2x M3 in the frame tenon foot.
2. Lay the panel face-down in the frame. Keep its own ribbon flat behind the
   glass, plug it into the FFC extension board and tape the ribbon flat where it
   leaves the glass (that bend is where panels tear). Foam tape on the back of
   the glass, then the back cover.
3. Feed the long FFC down the channel in the tenon and through the slot in the
   base. Seat the tenon and screw it from inside the base (2x M3x8).
4. Pi on the plate standoffs, HAT on top, FFC into the HAT. Screw the plate on
   (4x M3x8), stick on the feet.
5. micro-USB power is on the back, the SD card comes out the right side.

The ribbon sits on the viewer's left. If the picture is upside down, change the
rotation on the settings page.

## Still estimates (check with calipers before printing the frame)

- `M_FAR`: dead band from the glass edge to the image on the side opposite the
  ribbon (3.0 mm guess). It centres the window.
- HAT panel-connector position (sets the cable path).
- Panel thickness is measured: 1.15-1.17 mm (`GLASS_T = 1.17`).

## Rebuilding

Needs CadQuery (and pyvista for renders):

    python case.py         # STEP/STL/3MF into out/
    python check.py        # clearance, mass and balance checks
    python render_case.py  # mockups into out/renders/

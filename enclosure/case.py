"""Desk-calendar enclosure: slim portrait frame on a weighted base (CadQuery).

Parts
  frame  - front bezel that holds the 7.5" panel; prints face-down
  cover  - back cover for the frame (4x M2.5 countersunk into heat-set inserts)
  shell  - base housing; prints upside down (top face on the plate)
  plate  - base bottom plate with Pi standoffs (4x M3 into inserts in the shell)

World coordinates (assembled): x = left/right (0 = centre), y = front (0) to back,
z = up (0 = desk). The frame leans back TILT degrees and its tenon drops into a
sleeve in the base. Run:  python case.py  -> out/*.step, out/*.stl, out/assembly/*.stl
"""
import math
import os

import cadquery as cq

W = cq.Workplane
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")

# ---------------------------------------------------------------- panel --
# Waveshare 7.5" e-Paper (B) V3 raw panel, used portrait. Verify with calipers.
GLASS_W, GLASS_H, GLASS_T = 111.2, 170.2, 1.17   # calipered 1.15-1.17
ACT_W, ACT_H = 97.92, 163.2
M_FAR = 3.0                                  # glass edge -> active area, far side
M_FPC = GLASS_W - ACT_W - M_FAR              # ribbon side (wider dead band)
M_TB = (GLASS_H - ACT_H) / 2

# ---------------------------------------------------------------- frame --
WIN_PAD = 0.4                                # window = active area + this
SIDE, TOP, BOT = 14.0, 10.0, 12.0            # visible borders
FRAME_D, FRONT_T, COVER_T = 10.0, 1.2, 2.0
FRAME_R = 3.0                                # in-plane corner radius
TILT = 12.0
WIN_W, WIN_H = ACT_W + 2 * WIN_PAD, ACT_H + 2 * WIN_PAD
FW, FH = WIN_W + 2 * SIDE, WIN_H + TOP + BOT
EXT = 18.0                                   # body below the base line (tenon stock)
TENON_W, TENON_D = 80.0, 10.0
CLR = 0.25                                   # sliding clearance per side

# local frame coords: X across, Y up (0 = base line), Z depth (0 = front face)
ACT_Y0 = BOT + WIN_PAD
GLASS_X0, GLASS_X1 = -ACT_W / 2 - M_FAR, ACT_W / 2 + M_FPC   # ribbon on +X
GLASS_Y0, GLASS_Y1 = ACT_Y0 - M_TB, ACT_Y0 + ACT_H + M_TB
CAV_Z0, CAV_Z1 = FRONT_T + GLASS_T + 0.2, FRAME_D - COVER_T
CHAN_X, CHAN_W = 8.0, 16.0                   # FFC channel down through the tenon
COVER_RIM = 1.6
COVER_Y0 = 7.0
COVER_SCREWS = [(-40, FH - 5.5), (40, FH - 5.5), (-46, 9.5), (46, 9.5)]

# ----------------------------------------------------------------- base --
BW, BD, BH = 146.0, 100.0, 32.0
B_WALL, B_R, B_TOP_R = 2.4, 8.0, 2.5
PLATE_T = 2.4
Y_SLOT = 14.0                                # frame front face at the base top
BOSSES = [(-64.2, 9.0), (64.2, 9.0), (-64.2, 91.0), (64.2, 33.5)]
TENON_SCREWS_X = [30.0, -30.0]
STRIPE = (25.6, 27.2)                        # world z band of the red line (Ink & Seal)
LAYER = 0.2                                  # Bambu "0.20mm Standard" profile

# chosen colourway: Ink & Seal (white frame, black base, red line)
PRINT_FILES = {
    "frame": "1-frame-white.3mf",
    "cover": "2-back-cover-white.3mf",
    "shell": "3-base-black-red-stripe.3mf",
    "plate": "4-bottom-plate-black.3mf",
}

# Raspberry Pi 3 B (85 x 56), rotated so micro-USB faces back, SD faces right
PI_X1, PI_Y1 = 67.0, 96.6                    # board corner at the SD end / back edge
PI_STANDOFF = 4.0
PI_Z = PLATE_T + PI_STANDOFF
PI_HOLES = [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)]


def pi_to_base(px, py):
    return PI_X1 - px, PI_Y1 - py


# ------------------------------------------------------------- helpers --
def box(x0, x1, y0, y1, z0, z1):
    return W().box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def to_world(shape):
    """local frame coords -> assembled world position."""
    return (shape.rotate((0, 0, 0), (1, 0, 0), 90)
                 .rotate((0, 0, 0), (0, 0, 1), 180)
                 .rotate((0, 0, 0), (1, 0, 0), -TILT)
                 .translate((0, Y_SLOT, BH)))


def from_world(shape):
    return (shape.translate((0, -Y_SLOT, -BH))
                 .rotate((0, 0, 0), (1, 0, 0), TILT)
                 .rotate((0, 0, 0), (0, 0, 1), -180)
                 .rotate((0, 0, 0), (1, 0, 0), -90))


def pt_world(x, y, z):
    """same transform for a single point (for the screen texture)."""
    # rot X +90: (x, y, z) -> (x, -z, y); rot Z 180: -> (-x, z, y)
    X, Y, Z = -x, z, y
    a = math.radians(-TILT)
    Y, Z = Y * math.cos(a) - Z * math.sin(a), Y * math.sin(a) + Z * math.cos(a)
    return X, Y + Y_SLOT, Z + BH


# --------------------------------------------------------------- frame --
def frame_body():
    body = (W().center(0, (FH - EXT) / 2).rect(FW, FH + EXT).extrude(FRAME_D)
            .edges("|Z").fillet(FRAME_R))
    try:
        body = body.faces("<Z").edges().fillet(0.8)
    except Exception:
        pass
    # window, chamfered on the front
    win = (W().center(0, ACT_Y0 - WIN_PAD + WIN_H / 2).rect(WIN_W + 1.2, WIN_H + 1.2)
           .workplane(offset=0.6).rect(WIN_W, WIN_H).loft())
    win = win.union(box(-WIN_W / 2, WIN_W / 2, ACT_Y0 - WIN_PAD, ACT_Y0 - WIN_PAD + WIN_H, 0, FRONT_T + 0.1))
    body = body.cut(win)
    # glass pocket
    body = body.cut(box(GLASS_X0 - 0.3, GLASS_X1 + 0.3, GLASS_Y0 - 0.3, GLASS_Y1 + 0.3,
                        FRONT_T, CAV_Z0))
    # cavity behind the glass: ribbon fold + 24-pin extension board
    body = body.cut(box(GLASS_X0 + 1.0, GLASS_X1 + 2.0, GLASS_Y0 + 4.0, GLASS_Y1 - 4.0,
                        CAV_Z0 - 0.01, CAV_Z1))
    # back-cover recess
    rec = (W().workplane(offset=CAV_Z1)
           .center(0, (COVER_Y0 + FH - COVER_RIM) / 2)
           .rect(FW - 2 * COVER_RIM, FH - COVER_RIM - COVER_Y0).extrude(COVER_T + 0.1)
           .edges("|Z").fillet(FRAME_R - COVER_RIM + 0.4))
    body = body.cut(rec)
    # FFC channel: cavity -> down through the tenon
    body = body.cut(box(CHAN_X - CHAN_W / 2, CHAN_X + CHAN_W / 2, -EXT - 1, GLASS_Y0 + 5,
                        3.0, CAV_Z1))
    # heat-set inserts for the cover (M2.5: 3.5 mm hole, 5 mm deep)
    for x, y in COVER_SCREWS:
        body = body.cut(W().workplane(offset=CAV_Z1 - 5).center(x, y).circle(1.75).extrude(5.1))
    return body


def frame_world():
    body = to_world(frame_body())
    keep = box(-200, 200, -200, 400, BH, 400)
    tenon = box(-TENON_W / 2, TENON_W / 2, -200, 400, BH - TENON_D, BH)
    part = body.intersect(keep).union(body.intersect(tenon))
    # M3 inserts in the tenon foot (screws come up from inside the base)
    yc = tenon_center_y()
    for x in TENON_SCREWS_X:
        part = part.cut(W().workplane(offset=BH - TENON_D - 0.1).center(x, yc).circle(2.1).extrude(6.1))
    return part


def tenon_center_y():
    t = math.radians(TILT)
    v = (-TENON_D + (FRAME_D / 2) * math.sin(t)) / math.cos(t)
    return Y_SLOT + v * math.sin(t) + (FRAME_D / 2) * math.cos(t)


def cover_local():
    c = (W().workplane(offset=CAV_Z1)
         .center(0, (COVER_Y0 + FH - COVER_RIM) / 2)
         .rect(FW - 2 * COVER_RIM - 0.4, FH - COVER_RIM - COVER_Y0 - 0.4).extrude(COVER_T)
         .edges("|Z").fillet(FRAME_R - COVER_RIM + 0.2))
    for x, y in COVER_SCREWS:
        c = c.cut(W().workplane(offset=FRAME_D).center(x, y).circle(1.4).extrude(-COVER_T - 0.1))
        c = c.cut(W().workplane(offset=FRAME_D).center(x, y).circle(2.7)
                  .workplane(offset=-1.3).circle(1.4).loft())
    # finger hole near the bottom to pop it off + a small vent
    c = c.cut(W().workplane(offset=CAV_Z1 - 0.1).center(-20, 20).slot2D(18, 5).extrude(COVER_T + 0.2))
    return c


# ---------------------------------------------------------------- base --
def slot_solid(grow):
    t = TENON_W / 2 + grow
    blk = box(-t, t, -EXT - 10, 6, -grow, FRAME_D + grow)
    return to_world(blk)


def base_shell():
    outer = (box(-BW / 2, BW / 2, 0, BD, 0, BH).edges("|Z").fillet(B_R)
             .faces(">Z").edges().fillet(B_TOP_R))
    inner = (box(-BW / 2 + B_WALL, BW / 2 - B_WALL, B_WALL, BD - B_WALL, -1, BH - B_WALL)
             .edges("|Z").fillet(B_R - B_WALL))
    shell = outer.cut(inner)
    # screw bosses for the bottom plate (M3 inserts: 4.2 mm hole, 6 mm deep)
    for x, y in BOSSES:
        shell = shell.union(W().workplane(offset=PLATE_T).center(x, y).circle(4.2).extrude(BH - PLATE_T - 1))
        shell = shell.cut(W().workplane(offset=PLATE_T - 0.1).center(x, y).circle(2.1).extrude(6.1))
    # sleeve around the frame's tenon
    sleeve = slot_solid(CLR + 2.4).intersect(box(-100, 100, -50, 150, BH - TENON_D - CLR - 2.4, BH - 0.5))
    shell = shell.union(sleeve)
    shell = shell.cut(slot_solid(CLR).intersect(box(-100, 100, -50, 150, BH - TENON_D - CLR, BH + 5)))
    yc = tenon_center_y()
    floor_z = BH - TENON_D - CLR
    for x in TENON_SCREWS_X:
        shell = shell.cut(W().workplane(offset=floor_z - 4).center(x, yc).circle(1.7).extrude(5))
    # FFC pass-through in the sleeve floor (under the frame channel; X is mirrored)
    shell = shell.cut(box(-CHAN_X - CHAN_W / 2 - 1, -CHAN_X + CHAN_W / 2 + 1, yc - 4, yc + 4,
                          floor_z - 4, floor_z + 0.5))
    # micro-USB power (back wall)
    ux, _ = pi_to_base(10.6, 0)
    uz = PI_Z + 1.4 + 1.5
    shell = shell.cut(W("XZ").workplane(offset=-BD - 1).center(ux, uz).rect(12.5, 8.0).extrude(B_WALL + 2)
                      .edges("|Y").fillet(1.5))
    # micro-SD (right wall), with a scalloped finger notch
    _, sy = pi_to_base(0, 28.0)
    shell = shell.cut(W("YZ").workplane(offset=BW / 2 - B_WALL - 1).center(sy, PI_Z - 1.2)
                      .rect(15.0, 4.0).extrude(B_WALL + 2))
    shell = shell.cut(W("YZ").workplane(offset=BW / 2 + 1).center(sy, PI_Z - 1.2)
                      .ellipse(11, 5.5).extrude(-2.2))
    # back vents (upper row, away from the power cut-out)
    for i in range(9):
        x = -52 + i * 8
        shell = shell.cut(W("XZ").workplane(offset=-BD - 1).center(x, 16.5).slot2D(12, 2.6, 90)
                          .extrude(B_WALL + 2))
    return shell


def base_plate():
    o = 0.25
    plate = (box(-BW / 2 + B_WALL + o, BW / 2 - B_WALL - o, B_WALL + o, BD - B_WALL - o, 0, PLATE_T)
             .edges("|Z").fillet(B_R - B_WALL - o))
    for x, y in BOSSES:   # notch around the bosses is not needed: bosses stop at plate top
        plate = plate.cut(W().center(x, y).circle(1.7).extrude(PLATE_T))
        plate = plate.cut(W().center(x, y).circle(3.2).workplane(offset=1.6).circle(1.7).loft())
    for px, py in PI_HOLES:
        x, y = pi_to_base(px, py)
        plate = plate.union(W().workplane(offset=PLATE_T).center(x, y).circle(3.2).extrude(PI_STANDOFF))
        plate = plate.cut(W().workplane(offset=PLATE_T + PI_STANDOFF - 4.5).center(x, y).circle(1.75).extrude(4.6))
    # vent slots under the Pi
    for i in range(7):
        x = 50 - i * 10
        plate = plate.cut(W().center(x, 68).slot2D(30, 3.0, 90).extrude(PLATE_T))
    # recesses for 10 mm rubber feet
    for x, y in [(-58, 16), (58, 16), (-58, 84), (58, 84)]:
        plate = plate.cut(W().center(x, y).circle(5.4).extrude(0.8))
    return plate


# ------------------------------------------------------- reference parts --
def pi_stack():
    """rough Pi 3 B + e-Paper Driver HAT, for renders and clearance checks."""
    def pbox(px0, px1, py0, py1, z0, z1):
        (x0, y0), (x1, y1) = pi_to_base(px1, py1), pi_to_base(px0, py0)
        return box(x0, x1, y0, y1, z0, z1)
    top = PI_Z + 1.4
    board = pbox(0, 85, 0, 56, PI_Z, top)
    parts = {
        "pi_board": board,
        "pi_ports": (pbox(69, 87, 2, 18, top, top + 13.5)       # ethernet
                     .union(pbox(70, 87, 22, 37, top, top + 16))  # usb
                     .union(pbox(70, 87, 40, 55, top, top + 16))  # usb
                     .union(pbox(7, 14.5, -1, 5, top, top + 3))   # micro usb
                     .union(pbox(24.5, 39.5, -1, 11, top, top + 6.5))  # hdmi
                     .union(pbox(7, 58, 49, 54, top, top + 8.5))),     # gpio
        "hat_board": pbox(0, 65, 25.8, 56, top + 11, top + 12.6),
        "hat_parts": (pbox(18, 46, 27, 33, top + 12.6, top + 14.8)
                      .union(pbox(50, 62, 28, 44, top + 12.6, top + 15))),
        "sd_card": pbox(-2.5, 12, 22.5, 33.5, PI_Z - 1.6, PI_Z - 0.6),
    }
    return parts


def build():
    os.makedirs(os.path.join(OUT, "assembly"), exist_ok=True)
    fw = frame_world()
    cv = to_world(cover_local())
    sh = base_shell()
    pl = base_plate()
    asm = {"frame": fw, "cover": cv, "shell": sh, "plate": pl}
    asm.update(pi_stack())
    for name, s in asm.items():
        cq.exporters.export(s, os.path.join(OUT, "assembly", f"{name}.stl"), tolerance=0.05, angularTolerance=0.1)
    # print orientations
    prints = {
        "frame": from_world(fw),                                  # front face down
        "cover": cover_local().rotate((0, 0, 0), (1, 0, 0), 180),  # outside face down
        "shell": sh.rotate((0, 0, 0), (1, 0, 0), 180),             # top face down
        "plate": pl,                                               # bottom face down
    }
    os.makedirs(os.path.join(OUT, "print"), exist_ok=True)
    for name, s in prints.items():
        bb = s.val().BoundingBox()
        s = s.translate((-bb.center.x, -bb.center.y, -bb.zmin))
        cq.exporters.export(s, os.path.join(OUT, f"{name}.stl"), tolerance=0.02, angularTolerance=0.1)
        cq.exporters.export(s, os.path.join(OUT, f"{name}.step"))
        # Bambu Studio: one 3MF per plate, already in print orientation
        fname = PRINT_FILES[name]
        write_3mf(s, os.path.join(OUT, "print", fname), fname[2:-4])
        bb = s.val().BoundingBox()
        print(f"{name:6s} {bb.xlen:6.1f} x {bb.ylen:6.1f} x {bb.zlen:5.1f} mm  vol {s.val().Volume()/1000:5.1f} cm3"
              f"  -> print/{fname}")
    lo, hi = stripe_layers()
    print(f"stripe: colour change to red at layer {lo} ({lo * LAYER:.2f} mm), "
          f"back to black at layer {hi} ({hi * LAYER:.2f} mm) with {LAYER} mm layers")
    return asm


def write_3mf(shape, path, name, tol=0.02, ang=0.1):
    """Watertight 3MF (mm). CadQuery's own 3MF writer leaves every face as a
    separate patch, which slicers flag as non-manifold; weld shared vertices."""
    import zipfile
    verts, tris = shape.val().tessellate(tol, ang)
    index, pts, out = {}, [], []
    for v in verts:
        key = (round(v.x, 4), round(v.y, 4), round(v.z, 4))
        if key not in index:
            index[key] = len(pts)
            pts.append(key)
        out.append(index[key])
    faces = [(out[a], out[b], out[c]) for a, b, c in tris]
    faces = [f for f in faces if len(set(f)) == 3]
    vx = "".join(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>' for x, y, z in pts)
    tx = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in faces)
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n'
             '<model unit="millimeter" xml:lang="en-US" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             f'<resources><object id="1" name="{name}" type="model"><mesh><vertices>{vx}</vertices>'
             f'<triangles>{tx}</triangles></mesh></object></resources>'
             '<build><item objectid="1"/></build></model>')
    ctypes = ('<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/'
              'package/2006/content-types"><Default Extension="rels" ContentType="application/'
              'vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" '
              'ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" '
            'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ctypes)
        z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", model)


def stripe_layers():
    """Bambu Studio layer numbers (1-based) for the stripe colour changes on the shell.

    The shell prints upside down, so world z maps to print height BH - z. A colour
    change added on layer n happens before layer n prints (layer n spans
    (n-1)*LAYER .. n*LAYER)."""
    z0, z1 = BH - STRIPE[1], BH - STRIPE[0]
    return round(z0 / LAYER) + 1, round(z1 / LAYER) + 1


if __name__ == "__main__":
    build()
    print("frame outer", round(FW, 1), "x", round(FH, 1), "visible; tenon centre y", round(tenon_center_y(), 2))

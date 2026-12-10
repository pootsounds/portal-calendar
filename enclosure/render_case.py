"""Render colour-option mockups of the enclosure (pyvista, off-screen)."""
import os
import sys

import numpy as np
import pyvista as pv
from PIL import Image, ImageDraw, ImageFont

import case

HERE = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(case.OUT, "assembly")
SCREEN = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "screen.png")
REND = os.path.join(case.OUT, "renders")
os.makedirs(REND, exist_ok=True)
FONTS = os.path.join(os.path.dirname(HERE), "fonts")

BLACK, WHITE, RED = "#26262a", "#ecebe6", "#b0141c"
OPTIONS = [
    ("Noir", "all matte black", dict(frame=BLACK, base=BLACK)),
    ("Gallery", "all matte white", dict(frame=WHITE, base=WHITE)),
    ("Tuxedo", "white frame, black base", dict(frame=WHITE, base=BLACK)),
    ("Noir Pinstripe", "black, red line in the base", dict(frame=BLACK, base=BLACK, stripe=RED)),
    ("Ink & Seal", "white frame, black base, red line", dict(frame=WHITE, base=BLACK, stripe=RED)),
]
STRIPE = case.STRIPE      # z band of the colour-change line on the base
CHOSEN = 4                # Ink & Seal


def mesh(name):
    return pv.read(os.path.join(A, f"{name}.stl"))


def screen_mesh():
    x0, x1 = -case.ACT_W / 2, case.ACT_W / 2
    y0, y1 = case.ACT_Y0, case.ACT_Y0 + case.ACT_H
    z = case.FRONT_T + 0.05
    # local +X shows up on the viewer's left, so image-left = local +X
    pts = np.array([case.pt_world(x1, y0, z), case.pt_world(x0, y0, z),
                    case.pt_world(x0, y1, z), case.pt_world(x1, y1, z)])
    quad = pv.PolyData(pts, faces=[4, 0, 1, 2, 3])
    quad.active_texture_coordinates = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=float)
    img = Image.open(SCREEN).convert("RGB")
    a = np.asarray(img).astype(float)
    white = (a > 200).all(axis=2)
    a[white] = [232, 229, 220]                    # e-paper white
    a[(a < 60).all(axis=2)] = [30, 30, 32]        # e-ink black
    red = (a[:, :, 0] > 150) & (a[:, :, 1] < 90)
    a[red] = [168, 32, 36]
    tex = pv.Texture(a.astype(np.uint8))
    tex.interpolate = True
    return quad, tex


def glass_mesh():
    """dead border of the glass, just behind the window lip."""
    z = case.FRONT_T + 0.1
    g = [(case.GLASS_X0, case.GLASS_Y0), (case.GLASS_X1, case.GLASS_Y0),
         (case.GLASS_X1, case.GLASS_Y1), (case.GLASS_X0, case.GLASS_Y1)]
    pts = np.array([case.pt_world(x, y, z) for x, y in g])
    return pv.PolyData(pts, faces=[4, 0, 1, 2, 3])


def plotter(size=(1100, 1300)):
    p = pv.Plotter(off_screen=True, window_size=size, lighting="none")
    p.set_background("#f4f2ed")
    p.add_light(pv.Light(position=(-300, -500, 600), focal_point=(0, 50, 80), intensity=0.75))
    p.add_light(pv.Light(position=(400, -300, 200), focal_point=(0, 50, 80), intensity=0.35))
    p.add_light(pv.Light(position=(0, 600, 400), focal_point=(0, 50, 80), intensity=0.25))
    p.add_light(pv.Light(light_type="headlight", intensity=0.12))
    return p


def add_case(p, opt, base_opacity=1.0, internals=False):
    m = dict(smooth_shading=True, split_sharp_edges=True, specular=0.08, specular_power=12, ambient=0.18,
             diffuse=0.85)
    p.add_mesh(mesh("frame"), color=opt["frame"], **m)
    p.add_mesh(mesh("cover"), color=opt["frame"], **m)
    shell = mesh("shell")
    if "stripe" in opt:
        band = shell.clip(normal="z", origin=(0, 0, STRIPE[0]), invert=False).clip(
            normal="-z", origin=(0, 0, STRIPE[1]), invert=False)
        rest_lo = shell.clip(normal="z", origin=(0, 0, STRIPE[0]), invert=True)
        rest_hi = shell.clip(normal="-z", origin=(0, 0, STRIPE[1]), invert=True)
        for piece, col in ((rest_lo, opt["base"]), (rest_hi, opt["base"]), (band, opt["stripe"])):
            p.add_mesh(piece, color=col, opacity=base_opacity, **m)
    else:
        p.add_mesh(shell, color=opt["base"], opacity=base_opacity, **m)
    p.add_mesh(mesh("plate"), color=opt["base"], opacity=base_opacity, **m)
    quad, tex = screen_mesh()
    p.add_mesh(glass_mesh(), color="#d9d6cd", ambient=0.4)
    p.add_mesh(quad, texture=tex, ambient=0.55, diffuse=0.5, specular=0.0)
    if internals:
        p.add_mesh(mesh("pi_board"), color="#2f7d46", **m)
        p.add_mesh(mesh("pi_ports"), color="#b9bcc2", **m)
        p.add_mesh(mesh("hat_board"), color="#23408e", **m)
        p.add_mesh(mesh("hat_parts"), color="#e8e2d0", **m)
        p.add_mesh(mesh("sd_card"), color="#333333", **m)


def shot(p, path, pos, focal=(0, 45, 95), up=(0, 0, 1), zoom=1.0):
    p.camera_position = [pos, focal, up]
    p.camera.view_angle = 24
    p.camera.zoom(zoom)
    p.enable_anti_aliasing("ssaa")
    p.screenshot(path)
    p.close()


def label(img, title, sub):
    d = ImageDraw.Draw(img)
    try:
        f1 = ImageFont.truetype(os.path.join(FONTS, "Cormorant-SemiBold.ttf"), 64)
        f2 = ImageFont.truetype(os.path.join(FONTS, "Manrope-SemiBold.ttf"), 30)
    except OSError:
        f1 = f2 = ImageFont.load_default()
    w, h = img.size
    d.text((w // 2, h - 120), title, font=f1, fill="#1d1d1f", anchor="mm")
    d.text((w // 2, h - 62), sub, font=f2, fill="#6b6760", anchor="mm")
    return img


def main():
    tiles = []
    front = (-330, -520, 330)
    for i, (title, sub, opt) in enumerate(OPTIONS, 1):
        p = plotter()
        add_case(p, opt)
        path = os.path.join(REND, f"opt{i}.png")
        shot(p, path, front)
        tiles.append(label(Image.open(path).convert("RGB"), f"{i}. {title}", sub))
    # contact sheet: 3 + 2
    tw, th = tiles[0].size
    s = 0.5
    tw2, th2 = int(tw * s), int(th * s)
    sheet = Image.new("RGB", (tw2 * 3, th2 * 2), "#f3f1ec")
    for i, t in enumerate(tiles):
        t = t.resize((tw2, th2), Image.LANCZOS)
        if i < 3:
            sheet.paste(t, (i * tw2, 0))
        else:
            sheet.paste(t, (int((i - 3 + 0.5) * tw2), th2))
    sheet.save(os.path.join(REND, "options.png"))

    # detail views in the chosen colourway
    opt = OPTIONS[CHOSEN][2]
    p = plotter((1100, 1300)); add_case(p, opt)
    shot(p, os.path.join(REND, "chosen.png"), (-260, -560, 300), focal=(0, 45, 95), zoom=1.05)
    p = plotter((1400, 1000)); add_case(p, opt)
    shot(p, os.path.join(REND, "back.png"), (380, 520, 300), focal=(0, 55, 90), zoom=0.72)
    p = plotter((1000, 1200)); add_case(p, opt)
    shot(p, os.path.join(REND, "side.png"), (700, 40, 110), focal=(0, 45, 100))
    p = plotter((1400, 1000)); add_case(p, opt, base_opacity=0.22, internals=True)
    shot(p, os.path.join(REND, "inside.png"), (330, -260, 260), focal=(0, 55, 25))


if __name__ == "__main__":
    main()

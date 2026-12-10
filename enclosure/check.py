"""Clearance + stability sanity checks for the enclosure model."""
import case

asm = case.build()
sh, pl, fr = asm["shell"], asm["plate"], asm["frame"]
clash = 0
for k in ["pi_board", "pi_ports", "hat_board", "hat_parts", "sd_card"]:
    for nm, s in (("shell", sh), ("plate", pl), ("frame", fr)):
        v = asm[k].intersect(s).val().Volume()
        if v > 0.01:
            clash += 1
            print("CLASH", k, nm, round(v, 2))
print("parts vs Pi/HAT clashes:", clash)
print("frame/shell overlap", round(fr.intersect(sh).val().Volume(), 3))
print("frame/plate overlap", round(fr.intersect(pl).val().Volume(), 3))

dens = 1.24 * 0.75          # PLA, ~4 walls + 20% infill
M = my = mz = 0.0
for s in (fr, asm["cover"], sh, pl):
    v = s.val()
    m = v.Volume() / 1000 * dens
    c = v.Center()
    M += m; my += m * c.y; mz += m * c.z
gx, gy, gz = case.pt_world(0, case.ACT_Y0 + case.ACT_H / 2, 2)
for m, y, z in ((60, gy, gz), (55, 70, 15)):   # panel ~60 g, Pi+HAT ~55 g
    M += m; my += m * y; mz += m * z
print("total ~%.0f g, CoM y=%.1f z=%.1f (base spans y 0..%d)" % (M, my / M, mz / M, case.BD))
print("overall height %.1f mm" % case.pt_world(0, case.FH, 0)[2])

"""The pistols and the launchers (see firearms.py)."""
import math

from mathutils import Vector

from firearms import (BananaMag, Firearm, bore_hole, guard, pistol_grip, pistol_mag, post_sight, side_marks, slide,
                      trigger, two_rounds)
from firearms_more import both
from gunsmith import (Carve, ball, block, box, capsule, circle, front, loft, pin, rail, rod, row, screw, side, spring, top, tube,
                      turned, turned_part)


def raked(top_front, rake):
    """Points on a raked grip: at(down it, back from its front strap) as (z, y)."""
    a = math.radians(rake)
    down, fwd = Vector((-math.sin(a), -math.cos(a))), Vector((math.cos(a), -math.sin(a)))
    tf = Vector(top_front)
    return lambda s, d: tuple(tf + down * s - fwd * d)


DOT = 0.0025          # the dots' middles, this far under the sights' tops


def clear_sights(rear, fore, high, rear_z, rear_base, front_z, front_base, width=0.0168, notch=0.0046, post=0.0040, lean=0.0055):
    """
    A handgun's sights, made to be seen past: a wide notch, a post nearly as wide, both `high` tall. The
    faces turned to the eye are upright and plain: the game lays its glowing dots on them (in the colours
    the player picks) where the points "Rear Sight" and "Front Sight" say, on whichever part carries
    each. Returns the height of the eye line, through the dots.
    """
    back = rear_z - 0.0035
    c = Carve("blued", side([(back, rear_base), (back, high, 0.0004), (rear_z + 0.0010, high, 0.0010), (rear_z + 0.0010 + lean, rear_base)], width / 2))
    c.cut(front([(-notch / 2, high - 0.0056, 0.0006), (notch / 2, high - 0.0056, 0.0006), (notch / 2, high + 0.01), (-notch / 2, high + 0.01)], rear_z - 0.02, rear_z + 0.02))
    c.into(rear, bevel=0.0003)
    face = front_z - 0.0030
    c = Carve("blued", side([(face, front_base), (face, high, 0.0004), (front_z + 0.0015, high, 0.0010), (front_z + 0.0095, front_base)], post / 2))
    c.into(fore, bevel=0.0003)
    rear.data["Rear Sight"] = ((0, high - DOT, back), (0, 0, -1))
    fore.data["Front Sight"] = ((0, high - DOT, face), (0, 0, -1))
    return high - DOT


# ---------------------------------------------------------------------------- the M17

def m17():
    g = Firearm("pistol_m17")
    b, k = g.body, g.marks
    section = [(-0.0132, -0.0118), (0.0132, -0.0118), (0.0132, 0.0095, 0.004), (0.0098, 0.0175, 0.002), (-0.0098, 0.0175, 0.002), (-0.0132, 0.0095, 0.004)]
    outline = [(-0.0640, -0.0120), (0.1420, -0.0120, 0.002), (0.1440, 0.0040, 0.004), (0.1385, 0.0175, 0.003), (-0.0590, 0.0180, 0.003), (-0.0640, 0.0110, 0.003)]
    s = slide(g, section, outline, (0.0020, 0.0400, 0.0030), 0.0068, 0.1450, "tan", 0.0440, back=(-0.0590, -0.0320, 0.0048, -0.0075, 0.0110),
              fore=(0.1050, 0.1290, 0.0048, -0.0075, 0.0110), slant=0.0035)
    # The plate an optic would go on, the extractor, the sights with their three dots.
    s.put("blued", box(-0.0092, 0.0092, 0.0170, 0.0184, -0.0420, -0.0060), bevel=0.0005)
    for z in (-0.0360, -0.0120):
        screw(s, (0, 0.0184, z), 0.0024, side_axis="y")
    s.put("blued", side(block(0.0050, 0.0360, 0.0000, 0.0024, 0.0008), 0.0126, 0.0136), bevel=0.0003)
    eye = clear_sights(s, s, 0.0260, -0.0520, 0.0165, 0.1270, 0.0165, width=0.0180)
    # The polymer grip module: dust cover with its rail, square guard, beavertail.
    c = Carve("tan_poly", side([(0.1350, -0.0122, 0.001), (0.1350, -0.0260, 0.004), (0.1280, -0.0295, 0.002), (0.0420, -0.0300, 0.003), (0.0300, -0.0290), (-0.0200, -0.0320, 0.004), (-0.0560, -0.0300, 0.010), (-0.0720, -0.0180, 0.004), (-0.0720, -0.0122, 0.003)], 0.0126))
    for s_, x0, x1 in both(0.0119, 0.03):
        c.cut(side(block(0.0100, 0.0300, -0.0250, -0.0160, 0.003), x0, x1))
    c.into(b, bevel=0.0014)
    rail(b, 0.0700, 0.1260, 0.0285, "tan_poly", face="bottom", scale=0.80)
    guard(b, -0.0210, 0.0440, -0.0280, -0.0530, "tan_poly", half_width=0.0062, thick=0.0040, r=0.008, slope=-0.002)
    trigger(g, 0.0000, -0.0270, 0.0165)
    well = pistol_mag(g, (-0.0220, -0.0260), 0.050, 17, 0.0108, 0.0985)
    g.point("Grip", *pistol_grip(b, (-0.0220, -0.0260), 0.050, 0.095, 17, "stipple_tan", half_width=0.0155, groove=0.0009, square=2.8, base=0.0, top_width=0.0122, flare=0.0006, cut=(well,)))
    # Takedown lever, slide catch, safety, magazine button.
    for s_, x0, x1 in both(0.0124, 0.0148):
        if s_ < 0:
            b.put("blued", side([(0.0440, -0.0160, 0.003), (0.0560, -0.0160, 0.003), (0.0560, -0.0225, 0.003), (0.0500, -0.0250, 0.002), (0.0440, -0.0225, 0.003)], x0, x1), bevel=0.0008)
        b.put("blued", side([(-0.0160, -0.0125, 0.001), (0.0140, -0.0140, 0.002), (0.0140, -0.0175, 0.002), (-0.0100, -0.0175, 0.003), (-0.0160, -0.0165, 0.002)], x0, x1), bevel=0.0007)
        b.put("blued", side([(-0.0500, -0.0125, 0.002), (-0.0280, -0.0130, 0.002), (-0.0270, -0.0165, 0.002), (-0.0480, -0.0190, 0.003)], x0, x1), bevel=0.0008)
    b.put("blued", pin(-0.0158, 0.0158, -0.0380, -0.0260, 0.0044), bevel=0.0008)
    for z, y in ((0.0060, -0.0220), (-0.0420, -0.0235)):
        k.ring("RL", z, y, 0.0016)
    k.text("L", 0.0700, 0.0010, 0.0034, "RECOIL M17")
    k.text("R", 0.0760, 0.0020, 0.0030, "NXTBIT ARMS")
    k.text("R", 0.0760, -0.0040, 0.0024, "9 MM  58M-20417")
    k.dot("RL", -0.0230, -0.0205, 0.0010, "red")
    g.point("Muzzle", (0, 0, 0.1450))
    g.point("Eye", (0, eye, -0.3400))
    g.point("Rail", (0, 0.0175, -0.0250))
    g.point("Under", (0, -0.0345, 0.1000))
    g.point("Side", (0.0128, -0.0220, 0.1000))
    a = math.radians(17)
    g.point("Mag", (0, -0.1200, -0.0780), (0, math.cos(a), math.sin(a)))
    g.point("Butt", (0, 0, -0.0680))
    return g


# ---------------------------------------------------------------------------- the 1911

def m1911():
    g = Firearm("pistol_m1911")
    b, k = g.body, g.marks
    section = [(-0.0118, -0.0098), (0.0118, -0.0098), (0.0118, 0.0060, 0.006), (0.0070, 0.0152, 0.006), (-0.0070, 0.0152, 0.006), (-0.0118, 0.0060, 0.006)]
    outline = [(-0.0700, -0.0100), (0.1430, -0.0100, 0.001), (0.1430, 0.0155, 0.002), (-0.0670, 0.0155, 0.004), (-0.0700, 0.0080, 0.002)]
    s = slide(g, section, outline, (0.0020, 0.0420, 0.0035), 0.0074, 0.1465, "blued_main", 0.0440, back=(-0.0650, -0.0350, 0.0030, -0.0070, 0.0085))
    # The barrel's bushing and the spring's plug, in the nose of the slide.
    c = Carve("blued", tube(0.1400, 0.1450, 0.0100, segs=32), front([(-0.0052, -0.0010), (0.0052, -0.0010), (0.0050, -0.0160, 0.004), (-0.0050, -0.0160, 0.004)], 0.1405, 0.1440))
    c.cut(tube(0.13, 0.15, 0.0078, segs=28))
    c.into(s, bevel=0.0005)
    eye = clear_sights(s, s, 0.0233, -0.0580, 0.0142, 0.1320, 0.0140)
    # The frame, its guard and its tang.
    c = Carve("blued_main", side([(0.1420, -0.0102, 0.001), (0.1420, -0.0190, 0.004), (0.1360, -0.0230, 0.004), (0.0350, -0.0240, 0.003), (-0.0200, -0.0270, 0.004), (-0.0580, -0.0290, 0.006), (-0.0720, -0.0190, 0.004), (-0.0760, -0.0102, 0.003)], 0.0112))
    for s_, x0, x1 in both(0.0106, 0.03):
        c.cut(side(circle(-0.0010, -0.0245, 0.0052, 24), x0, x1))
    c.into(b, bevel=0.0012)
    guard(b, -0.0210, 0.0370, -0.0230, -0.0470, "blued_main", half_width=0.0052, thick=0.0030, r=0.011)
    c = Carve("blued", side([(-0.0080, -0.0200), (0.0020, -0.0200), (0.0010, -0.0260, 0.003), (0.0004, -0.0340, 0.004), (0.0018, -0.0400, 0.001), (-0.0040, -0.0400, 0.001), (-0.0060, -0.0330, 0.004)], 0.0034))
    c.into(b, bevel=0.0010)
    g.point("Trigger", (0, -0.0310, -0.0040))
    well = pistol_mag(g, (-0.0220, -0.0220), 0.050, 18, 0.0088, 0.0975, inset=(0.0090, 0.0110), plate=0.0030, over=0.0030, round_=(0.0060, 0.0228, 0.0320, 0.98, 0.94))
    g.point("Grip", *pistol_grip(b, (-0.0220, -0.0220), 0.050, 0.095, 18, "blued_main", half_width=0.0122, square=3.4, base=0.0, swell=0.0025, top_width=0.0110, cut=(well,)))
    # Walnut panels, chequered between two diamonds, each on two screws.
    at = raked((-0.0220, -0.0220), 18)
    for s_, x0, x1 in both(0.0108, 0.0160):
        panel = [(*at(0.0060, 0.0080), 0.004), (*at(0.0900, 0.0070), 0.004), (*at(0.0900, 0.0420), 0.004), (*at(0.0300, 0.0420), 0.012), (*at(0.0060, 0.0350), 0.006)]
        c = Carve("walnut_checker", side(panel, x0, x1))
        c.into(b, bevel=0.0024, segs=3)
        for q in (0.0140, 0.0800):
            z, y = at(q, 0.0230)
            c = Carve("walnut", side([(*at(q - 0.0100, 0.0230), 0.0005), (*at(q, 0.0300), 0.0005), (*at(q + 0.0100, 0.0230), 0.0005), (*at(q, 0.0160), 0.0005)], x0 - 0.0002, x1 + 0.0002))
            c.into(b, bevel=0.0005)
            screw(b, (s_ * 0.0162, y, z), 0.0032, out=s_, kind="slot", zone="blued")
    # Grip safety and beavertail, hammer, thumb safety, slide stop, magazine catch.
    c = Carve("blued", side([(-0.0640, -0.0130, 0.002), (-0.0860, -0.0120, 0.004), (-0.0920, -0.0160, 0.003), (-0.0800, -0.0230, 0.010), (-0.0790, -0.0480, 0.010), (-0.0700, -0.0500, 0.003)], 0.0078))
    c.into(b, bevel=0.0022, segs=3)
    c = Carve("blued", side([(-0.0660, -0.0110), (-0.0720, 0.0040, 0.003), (-0.0890, 0.0115, 0.004), (-0.0875, 0.0148, 0.002), (-0.0725, 0.0100, 0.005), (-0.0640, 0.0040)], 0.0036))
    for z, y in ((-0.0850, 0.0132), (-0.0820, 0.0120), (-0.0790, 0.0109)):
        c.cut(rod((-0.01, y + 0.0012, z - 0.0004), (0.01, y + 0.0012, z - 0.0004), 0.0006, segs=6))
    c.into(b, bevel=0.0007)
    b.put("blued", side([(-0.0640, -0.0105, 0.002), (-0.0380, -0.0095, 0.002), (-0.0340, -0.0125, 0.002), (-0.0540, -0.0170, 0.004), (-0.0640, -0.0170, 0.003)], -0.0152, -0.0106), bevel=0.0010)
    b.put("blued", side([(-0.0080, -0.0098, 0.001), (0.0320, -0.0118, 0.002), (0.0350, -0.0140, 0.002), (0.0320, -0.0165, 0.002), (0.0060, -0.0145, 0.004), (-0.0080, -0.0150, 0.002)], -0.0140, -0.0108), bevel=0.0008)
    b.put("blued", pin(0.0100, 0.0128, -0.0140, 0.0315, 0.0026), pin(-0.0148, -0.0070, -0.0340, -0.0240, 0.0042), bevel=0.0006)
    k.text("L", 0.0750, 0.0010, 0.0036, "RECOIL .45 AUTO")
    k.text("R", 0.0850, 0.0010, 0.0030, "NXTBIT ARMS")
    k.text("R", 0.0850, -0.0150, 0.0024, "NO 1911-0042")
    g.point("Muzzle", (0, 0, 0.1480))
    g.point("Eye", (0, eye, -0.3500))
    g.point("Rail", (0, 0.0148, -0.0300))
    g.point("Under", (0, -0.0240, 0.1000))
    g.point("Side", (0.0128, -0.0180, 0.1000))
    a = math.radians(18)
    g.point("Mag", (0, -0.1160, -0.0770), (0, math.cos(a), math.sin(a)))
    g.point("Butt", (0, 0, -0.0900))
    return g


# ---------------------------------------------------------------------------- the .357 revolver

def revolver():
    g = Firearm("pistol_357")
    b, k = g.body, g.marks
    T, A = 0.0060, -0.0057                  # the barrel lines up with the top chamber, not with the cylinder's axle
    # The frame with its window, one piece with the barrel's shroud.
    c = Carve("stainless", side([(-0.0420, 0.0060, 0.010), (-0.0300, 0.0215, 0.006), (0.0620, 0.0215, 0.002), (0.0620, -0.0200, 0.003), (0.0560, -0.0290, 0.005), (-0.0120, -0.0330, 0.004), (-0.0360, -0.0480, 0.008), (-0.0600, -0.0360, 0.008), (-0.0590, -0.0120, 0.010), (-0.0460, -0.0010, 0.010)], 0.0110))
    c.cut(side([(0.0022, -0.0262, 0.001), (0.0462, -0.0262, 0.001), (0.0462, 0.0147, 0.002), (0.0022, 0.0147, 0.002)], 0.05))
    c.add(turned_part([(-0.0050, 0), (-0.0050, 0.0170), (-0.0020, 0.0186), (0.0021, 0.0186), (0.0021, 0)], y=A, segs=40))
    c.cut(side([(-0.0400, 0.0100), (-0.0100, 0.0100), (-0.0100, 0.03), (-0.0400, 0.03)], 0.0040))
    c.into(b, bevel=0.0015)
    c = Carve("stainless", front([(-0.0085, T - 0.0020, 0.004), (0.0085, T - 0.0020, 0.004), (0.0088, T + 0.0055, 0.005), (0.0045, 0.0155, 0.001), (0.0045, 0.0190, 0.001), (-0.0045, 0.0190, 0.001), (-0.0045, 0.0155, 0.001), (-0.0088, T + 0.0055, 0.005)], 0.0600, 0.1560),
              front([(-0.0078, -0.0190, 0.006), (0.0078, -0.0190, 0.006), (0.0082, T, 0.003), (-0.0082, T, 0.003)], 0.0600, 0.1540), tube(0.0600, 0.1570, 0.0094, y=T, segs=36))
    c.cut(box(-0.0046, 0.0046, -0.0112, -0.0012, 0.05, 0.1010, zone="bore"), tube(0.12, 0.17, 0.0046, y=T, segs=24, zone="bore"))
    for z in row(0.0680, 0.1280, 0.0170):       # the vented rib
        c.cut(side(block(z, z + 0.0115, 0.0160, 0.0176, 0.0006), 0.03))
    c.into(b, bevel=0.0012)
    # The crane that swings the cylinder out to the left, with the ejector's rod.
    crane = g.moving("Crane", pivot=(-0.0085, -0.0282, 0), axis=(0, 0, 1), degrees=96)
    crane.put("stainless", side(block(0.0468, 0.0590, -0.0288, A + 0.0050, 0.002), -0.0100, 0.0040), bevel=0.0012)
    crane.put("steel", rod((0, A, 0.0440), (0, A, 0.0950), 0.0030, segs=18), rod((0, A, 0.0930), (0, A, 0.0985), 0.0042, segs=22), bevel=0.0006)
    # Six chambers in the fluted cylinder, and their rounds, held in a moon clip.
    drum = g.moving("Cylinder", pivot=(0, A, 0), axis=(0, 0, 1), degrees=60, parent="Crane")
    c = Carve("stainless", turned_part([(0.0052, 0), (0.0052, 0.0180), (0.0066, 0.0195), (0.0425, 0.0195), (0.0450, 0.0178), (0.0450, 0)], y=A, segs=60))
    rounds = g.moving("Mag", travel=(0, 0, -0.0450), parent="Cylinder")
    for i in range(6):
        a, f = math.radians(30 + i * 60), math.radians(i * 60)
        x, y = math.cos(a) * 0.0117, A + math.sin(a) * 0.0117
        c.cut(tube(-0.01, 0.06, 0.0048, x=x, y=y, segs=24, zone="bore"))
        fx, fy = math.cos(f), math.sin(f)
        c.cut(loft([(A + fy * 0.0232, 0.0170, 0, 0.0052, 0.0052, 0.0052, 2, fx * 0.0232), (A + fy * 0.0226, 0.0300, 0, 0.0056, 0.0056, 0.0056, 2, fx * 0.0226), (A + fy * 0.0226, 0.0480, 0, 0.0056, 0.0056, 0.0056, 2, fx * 0.0226)], segs=20, ends=(0.0050, 0)))
        rounds.put("brass", turned_part([(0.0031, 0), (0.0031, 0.0052), (0.0034, 0.0055), (0.0045, 0.0055), (0.0046, 0.0046), (0.0345, 0.0046), (0.0345, 0)], x=x, y=y, segs=18), bevel=0)
        rounds.put("steel", tube(0.0029, 0.0040, 0.0021, x=x, y=y, segs=12), bevel=0)
        rounds.put("copper", turned_part([(0.0340, 0), (0.0340, 0.0044), (0.0380, 0.0043), (0.0408, 0.0030), (0.0412, 0.0020), (0.0412, 0)], x=x, y=y, segs=16), bevel=0)
    c.into(drum, bevel=0.0006)
    rounds.put("steel", tube(0.0046, 0.0052, 0.0082, y=A, segs=20), bevel=0)
    # Sights, hammer, latch, guard, trigger.
    b.put("blued", side([(0.1240, 0.0185), (0.1490, 0.0240, 0.001), (0.1490, 0.0185)], 0.0017), bevel=0.0004)
    b.put("blued", box(-0.0060, 0.0060, 0.0210, 0.0232, -0.0270, 0.0080), bevel=0.0006)
    eye = clear_sights(b, b, 0.0307, -0.0235, 0.0225, 0.1510, 0.0185, width=0.0165, lean=0.0022)
    # (The hammer rests forward, its spur well under the eye line.)
    c = Carve("blued", side([(-0.0170, -0.0050), (-0.0200, 0.0110, 0.005), (-0.0320, 0.0165, 0.005), (-0.0490, 0.0195, 0.002), (-0.0482, 0.0155, 0.002), (-0.0380, 0.0095, 0.007), (-0.0350, -0.0050)], 0.0036))
    for i in range(4):
        c.cut(rod((-0.01, 0.0197 - i * 0.0005, -0.0465 + i * 0.0026), (0.01, 0.0197 - i * 0.0005, -0.0465 + i * 0.0026), 0.0007, segs=6))
    c.into(b, bevel=0.0009)
    c = Carve("blued", side([(-0.0280, 0.0010, 0.002), (-0.0100, 0.0010, 0.002), (-0.0100, -0.0070, 0.002), (-0.0280, -0.0090, 0.003)], -0.0150, -0.0106))
    for z in row(-0.0265, -0.0120, 0.0026):
        c.cut(box(-0.03, -0.0144, -0.02, 0.01, z - 0.0004, z + 0.0004))
    c.into(b, bevel=0.0009)
    guard(b, -0.0190, 0.0340, -0.0290, -0.0530, "stainless", half_width=0.0056, thick=0.0034, r=0.012)
    trigger(g, 0.0000, -0.0280, 0.0180)
    # A rubber grip with finger grooves.
    g.point("Grip", *pistol_grip(b, (-0.0260, -0.0280), 0.046, 0.090, 25, "checker", half_width=0.0170, groove=0.0022, square=2.5, swell=0.0050, base=0.005, top_up=0.001, top_width=0.0125, flare=0.0012))
    for s_, x0, x1 in both(0.0100, 0.0112):
        screw(b, (s_ * 0.0112, -0.0240, -0.0300), 0.0026, out=s_, kind="slot", zone="blued")
        screw(b, (s_ * 0.0112, -0.0230, 0.0530), 0.0022, out=s_, kind="slot", zone="blued")
    k.text("R", 0.1100, T, 0.0040, "357 MAGNUM")
    k.text("L", 0.1100, T, 0.0036, "NXTBIT ARMS")
    k.text("R", -0.0230, -0.0120, 0.0026, "RECOIL .357")
    g.point("Muzzle", (0, 0, 0.1580))
    g.point("Eye", (0, eye, -0.3300))
    g.point("Rail", (0, 0.0215, 0.0000))
    g.point("Mag", (0, A, 0.0040), (0, 0, 1))
    g.point("Under", (0, -0.0190, 0.1200))
    g.point("Side", (0.0082, -0.0100, 0.1100))
    g.point("Butt", (0, 0, -0.0600))
    return g


# ---------------------------------------------------------------------------- the 93R

def beretta93r():
    g = Firearm("pistol_93r")
    b, k = g.body, g.marks
    # The open-topped slide, the barrel bare in its cut.
    section = [(-0.0132, -0.0080), (0.0132, -0.0080), (0.0132, 0.0050, 0.005), (0.0092, 0.0140, 0.004), (-0.0092, 0.0140, 0.004), (-0.0132, 0.0050, 0.005)]
    outline = [(-0.0700, -0.0080), (0.1500, -0.0080, 0.002), (0.1500, 0.0110, 0.003), (0.1440, 0.0140, 0.003), (-0.0660, 0.0142, 0.004), (-0.0700, 0.0080, 0.002)]
    b.put("barrel", tube(-0.0010, 0.1520, 0.0072, segs=32), bevel=0.0004)
    b.put("steel", tube(0.0100, 0.1460, 0.0032, y=-0.0085, segs=14), bevel=0.0005)
    s = g.moving("Slide", travel=(0, 0, -0.0440))
    c = Carve("blued_main", front(section, -0.071, 0.151))
    c.keep(side(outline, 0.05))
    c.cut(tube(0.0, 0.2, 0.0076, segs=28, zone="bore"), box(-0.0085, 0.0085, -0.05, -0.0040, 0.0040, 0.1430, zone="bore"))
    c.cut(top([(0.0020, -0.0076, 0.002), (0.1240, -0.0076, 0.004), (0.1240, 0.0076, 0.004), (0.0420, 0.0076, 0.002), (0.0420, 0.05), (0.0020, 0.05)], 0.0030, 0.05, zone="bore"))
    for z in row(-0.0650, -0.0400, 0.0036):
        for s_, x0, x1 in both(0.0126, 0.05):
            c.cut(side([(z, -0.0060), (z + 0.0017, -0.0060), (z + 0.0017, 0.0085), (z, 0.0085)], x0, x1))
    c.into(s, bevel=0.0010)
    eye = clear_sights(s, s, 0.0225, -0.0600, 0.0136, 0.1400, 0.0125)
    # The ported barrel nose.
    c = Carve("blued", turned_part([(0.1500, 0), (0.1500, 0.0084), (0.1520, 0.0098), (0.1780, 0.0098), (0.1800, 0.0086), (0.1800, 0)], segs=36))
    bore_hole(c, 0.1800, 0.0050)
    for z in (0.1570, 0.1640, 0.1710):
        c.cut(side(block(z, z + 0.0034, 0.0030, 0.0070, 0.001), 0.03), box(-0.0022, 0.0022, 0.0040, 0.03, z, z + 0.0034))
    c.into(b, bevel=0.0006)
    # Frame, long guard, fold-down front grip.
    c = Carve("blued_main", side([(0.1480, -0.0082, 0.001), (0.1480, -0.0180, 0.004), (0.1400, -0.0230, 0.004), (0.0600, -0.0250, 0.003), (-0.0200, -0.0250, 0.004), (-0.0600, -0.0260, 0.008), (-0.0800, -0.0130, 0.004), (-0.0740, -0.0082, 0.002)], 0.0126))
    for s_, x0, x1 in both(0.0119, 0.03):
        c.cut(side(block(0.0350, 0.1380, -0.0185, -0.0125, 0.002), x0, x1))
    c.into(b, bevel=0.0013)
    guard(b, -0.0210, 0.0670, -0.0230, -0.0520, "blued_main", half_width=0.0056, thick=0.0034, r=0.013)
    trigger(g, 0.0000, -0.0220, 0.0170)
    b.put("blued", side(block(0.0740, 0.1060, -0.0310, -0.0220, 0.003), 0.0075), pin(-0.0092, 0.0092, -0.0275, 0.0900, 0.0036), bevel=0.0010)
    c = Carve("blued", loft([(-0.0260, 0.0900, 90, 0.0070, 0.0105, 0.0105, 3.2), (-0.0400, 0.0905, 90, 0.0078, 0.0100, 0.0100, 3.0), (-0.0620, 0.0908, 90, 0.0078, 0.0092, 0.0092, 3.0), (-0.0820, 0.0905, 90, 0.0072, 0.0078, 0.0078, 3.0)], segs=30, steps=4, ends=(0, 0.004)))
    c.cut(side([(0.0875, -0.0420, 0.002), (0.0935, -0.0420, 0.002), (0.0930, -0.0720, 0.002), (0.0880, -0.0720, 0.002)], 0.03))
    c.into(b, bevel=0.0010)
    well = pistol_mag(g, (-0.0220, -0.0160), 0.052, 18, 0.0108, 0.1330, window=(0.30, 0.74))
    g.point("Grip", *pistol_grip(b, (-0.0220, -0.0160), 0.052, 0.100, 18, "blued_main", half_width=0.0130, square=3.2, base=0.0, top_width=0.0122, cut=(well,)))
    at = raked((-0.0220, -0.0160), 18)
    for s_, x0, x1 in both(0.0118, 0.0168):
        c = Carve("checker", side([(*at(0.0160, 0.0050), 0.005), (*at(0.0950, 0.0040), 0.004), (*at(0.0950, 0.0480), 0.004), (*at(0.0350, 0.0500), 0.012), (*at(0.0160, 0.0380), 0.006)], x0, x1))
        c.into(b, bevel=0.0026, segs=3)
        z, y = at(0.0560, 0.0260)
        b.put("blued", side(circle(z, y, 0.0062, 28), min(s_ * 0.0165, s_ * 0.0171), max(s_ * 0.0165, s_ * 0.0171)), bevel=0.0003)
        for q in (0.0240, 0.0880):
            z, y = at(q, 0.0230)
            screw(b, (s_ * 0.0168, y, z), 0.0028, out=s_, kind="slot", zone="blued")
    # Hammer, selector, slide catch, magazine button.
    c = Carve("blued", side([(-0.0660, -0.0090), (-0.0720, 0.0050, 0.003), (-0.0870, 0.0095, 0.004), (-0.0862, 0.0138, 0.003), (-0.0745, 0.0105, 0.004), (-0.0640, 0.0050)], 0.0036)).cut(pin(-0.01, 0.01, 0.0100, -0.0805, 0.0018))
    c.into(b, bevel=0.0007)
    b.put("blued", side([(-0.0600, -0.0090, 0.002), (-0.0350, -0.0100, 0.002), (-0.0340, -0.0140, 0.002), (-0.0540, -0.0180, 0.004), (-0.0600, -0.0160, 0.002)], -0.0156, -0.0124), side([(-0.0120, -0.0095, 0.001), (0.0260, -0.0105, 0.002), (0.0260, -0.0145, 0.002), (-0.0120, -0.0145, 0.002)], -0.0146, -0.0124), pin(-0.0152, 0.0140, -0.0300, -0.0250, 0.0042), bevel=0.0008)
    k.text("L", 0.0750, -0.0010, 0.0034, "RECOIL 93R")
    k.text("R", 0.0850, -0.0010, 0.0030, "NXTBIT ARMS  9 MM")
    k.dot("L", -0.0280, -0.0110, 0.0010, "white")
    k.dot("L", -0.0280, -0.0150, 0.0010, "red")
    g.point("Muzzle", (0, 0, 0.1800))
    g.point("Eye", (0, eye, -0.3400))
    g.point("Rail", (0, 0.0140, -0.0300))
    g.point("Under", (0, -0.0240, 0.1300))
    g.point("Side", (0.0128, -0.0160, 0.1250))
    g.point("Foregrip", (0, -0.0560, 0.0910), (0, 1, 0))
    a = math.radians(18)
    g.point("Mag", (0, -0.1120, -0.0800), (0, math.cos(a), math.sin(a)))
    g.point("Butt", (0, 0, -0.0750))
    return g


# ---------------------------------------------------------------------------- the Skorpion

def skorpion():
    g = Firearm("pistol_skorpion")
    b, k = g.body, g.marks
    # The machined lower and the pressed cover, open on the right to throw the brass up and out.
    c = Carve("blued_main", side([(-0.0720, -0.0210, 0.004), (0.0900, -0.0210, 0.003), (0.1080, -0.0180, 0.004), (0.1300, -0.0120, 0.004), (0.1300, 0.0040), (-0.0720, 0.0040)], 0.0128))
    c.cut(box(-0.0098, 0.0098, -0.05, -0.0100, 0.0470, 0.0840, zone="bore"))
    for s_, x0, x1 in both(0.0121, 0.03):
        c.cut(side(block(-0.0600, -0.0280, -0.0160, -0.0020, 0.003), x0, x1))
    c.into(b, bevel=0.0013)
    c = Carve("blued_main", front([(-0.0128, 0.0020), (0.0128, 0.0020), (0.0128, 0.0100, 0.006), (0.0085, 0.0165, 0.005), (-0.0085, 0.0165, 0.005), (-0.0128, 0.0100, 0.006)], -0.0720, 0.1300))
    for s_, x0, x1 in both(0.0070, 0.03):       # the slots the cocking knobs run in
        c.cut(side(capsule(-0.0170, 0.0330, 0.0060, 0.0026), x0, x1, zone="bore"))
    c.cut(top(block(0.0350, 0.0660, -0.0060, 0.0060, 0.002), 0.0100, 0.03, zone="bore"))
    c.into(b, bevel=0.0011)
    b.put("steel", rod((0, 0.0040, -0.0600), (0, 0.0040, 0.1000), 0.0086, segs=24), bevel=0.0004)
    bolt = g.moving("Bolt", travel=(0, 0, -0.0450))
    for s_ in (1, -1):
        c = Carve("blued", rod((s_ * 0.0080, 0.0060, 0.0300), (s_ * 0.0160, 0.0060, 0.0300), 0.0030, segs=16), rod((s_ * 0.0142, 0.0060, 0.0300), (s_ * 0.0216, 0.0060, 0.0300), 0.0064, segs=26))
        for i in range(12):
            t = 2 * math.pi * i / 12
            c.cut(rod((s_ * 0.0135, 0.0060 + math.sin(t) * 0.0068, 0.0300 + math.cos(t) * 0.0068), (s_ * 0.0230, 0.0060 + math.sin(t) * 0.0068, 0.0300 + math.cos(t) * 0.0068), 0.0009, segs=6))
        c.into(bolt, bevel=0.0006)
    # The short barrel, and the wire stock folded over the top.
    c = Carve("barrel", turned_part([(0.1280, 0), (0.1280, 0.0096), (0.1340, 0.0096), (0.1350, 0.0076), (0.1540, 0.0076), (0.1550, 0.0068), (0.1550, 0)], segs=32))
    bore_hole(c, 0.1550, 0.0042)
    c.into(b, bevel=0.0004)
    for s_ in (1, -1):
        b.put("steel", rod((s_ * 0.0142, 0.0130, -0.0660), (s_ * 0.0142, 0.0215, 0.0960), 0.0021, segs=12), bevel=0.0003)
        b.put("blued", pin(min(s_ * 0.0120, s_ * 0.0172), max(s_ * 0.0120, s_ * 0.0172), 0.0125, -0.0660, 0.0058), bevel=0.0009)
    c = Carve("blued", front([(-0.0168, 0.0175, 0.002), (-0.0168, 0.0250, 0.003), (0.0168, 0.0250, 0.003), (0.0168, 0.0175, 0.002), (0.0110, 0.0175, 0.001), (0.0110, 0.0205, 0.002), (-0.0110, 0.0205, 0.002), (-0.0110, 0.0175, 0.001)], 0.0930, 0.1040))
    c.cut(box(-0.0040, 0.0040, 0.0230, 0.04, 0.08, 0.12))
    c.into(b, bevel=0.0010)
    # Sights: a hooded post, a two-leaf notch.
    c = Carve("blued", side([(0.1080, 0.0150), (0.1110, 0.0235, 0.002), (0.1260, 0.0235, 0.002), (0.1290, 0.0150)], 0.0066))
    c.into(b, bevel=0.0009)
    for s_, x0, x1 in both(0.0052, 0.0068):
        b.put("blued", side([(0.1150, 0.0225), (0.1165, 0.0325, 0.002), (0.1235, 0.0325, 0.002), (0.1250, 0.0225)], x0, x1), bevel=0.0005)
    c = Carve("blued", side([(-0.0640, 0.0150), (-0.0620, 0.0245, 0.002), (-0.0440, 0.0245, 0.002), (-0.0400, 0.0150)], 0.0080))
    c.into(b, bevel=0.0009)
    eye = clear_sights(b, b, 0.0345, -0.0520, 0.0235, 0.1200, 0.0225, width=0.0152)
    guard(b, -0.0250, 0.0370, -0.0210, -0.0460, "blued_main", half_width=0.0050, thick=0.0026, r=0.011)
    trigger(g, 0.0000, -0.0210, 0.0170)
    g.point("Grip", *pistol_grip(b, (-0.0260, -0.0220), 0.042, 0.090, 12, "walnut_up", half_width=0.0145, square=2.6, swell=0.0045, top_width=0.0120, base=0.006))
    at = raked((-0.0260, -0.0220), 12)
    for s_ in (1, -1):
        z, y = at(0.0450, 0.0210)
        screw(b, (s_ * 0.0150, y, z), 0.0034, out=s_, kind="slot", zone="blued")
    b.put("blued", side([(-0.0460, -0.0060, 0.002), (-0.0260, -0.0070, 0.002), (-0.0260, -0.0110, 0.002), (-0.0460, -0.0140, 0.003)], -0.0152, -0.0118), pin(-0.0148, 0.0148, -0.0160, 0.0400, 0.0034), bevel=0.0008)
    m = g.mag
    M = BananaMag(0.0830, 0.0480, -0.0160, 0.1300, 0.300)
    c = Carve("blued", side(M.strip(0, 1, 0, 1, 14), 0.0092))
    for s_, x0, x1 in both(0.0085, 0.03):
        c.cut(side(M.strip(0.20, 0.42, 0.10, 0.94), x0, x1))
        for t in (0.40, 0.58, 0.76):
            z, y = M.at(0.68, t)
            c.cut(pin(x0, x1, y, z, 0.0015, segs=12, zone="brass"))
    c.cut(box(-0.0074, 0.0074, -0.0230, 0, 0.0500, 0.0815, zone="bore"))
    c.into(m, bevel=0.0009)
    m.put("blued", side(M.floor(0.0026, 0.0040), 0.0108), bevel=0.0011)
    two_rounds(m, 0.0508, -0.0145, 0.0078, 0.0042, 0.0173, 0.0250, 0.98, 0.92)
    k.text("L", 0.0650, -0.0010, 0.0034, "RECOIL SKORPION")
    k.text("L", 0.0650, -0.0070, 0.0026, "7.65 MM  NB-61-0903")
    k.text("R", 0.0800, -0.0040, 0.0030, "NXTBIT ARMS")
    k.text("L", -0.0520, -0.0060, 0.0030, "20", "white")
    k.text("L", -0.0520, -0.0130, 0.0030, "1", "white")
    for z in (-0.0660, 0.1000):
        k.rivet("RL", z, -0.0060, 0.0020)
    g.point("Muzzle", (0, 0, 0.1550))
    g.point("Eye", (0, eye, -0.3200))
    g.point("Rail", (0, 0.0260, -0.0200))
    g.point("Under", (0, -0.0190, 0.1100))
    g.point("Side", (0.0128, -0.0040, 0.1100))
    g.point("Foregrip", (0, -0.0750, 0.0740), (0, 1, -0.28))
    g.point("Mag", (0, -0.0220, 0.0655), (0, 1, 0))
    g.point("Butt", (0, 0, -0.0760))
    return g


# ---------------------------------------------------------------------------- the Desert Eagle

def deagle():
    g = Firearm("pistol_deagle")
    b, k = g.body, g.marks
    # The slide runs back from the breech; the barrel in front of it, with its rail, stays put.
    s = g.moving("Slide", travel=(0, 0, -0.0520))
    c = Carve("stainless", front([(-0.0160, -0.0118), (0.0160, -0.0118), (0.0160, 0.0120, 0.003), (0.0105, 0.0262, 0.002), (-0.0105, 0.0262, 0.002), (-0.0160, 0.0120, 0.003)], -0.0750, 0.0356))
    c.keep(side([(-0.0750, -0.0120), (0.0356, -0.0120), (0.0356, 0.0265), (-0.0640, 0.0265, 0.004), (-0.0750, 0.0120, 0.004)], 0.05))
    c.cut(side(block(-0.0020, 0.05, 0.0085, 0.05), -0.0080, 0.05, zone="bore"), tube(-0.0020, 0.05, 0.0096, y=0.0040, segs=28, zone="bore"))
    for z in row(-0.0690, -0.0360, 0.0044):
        for s_, x0, x1 in both(0.0152, 0.05):
            c.cut(side([(z, -0.0080), (z + 0.0021, -0.0080), (z + 0.0045, 0.0105), (z + 0.0024, 0.0105)], x0, x1))
    c.into(s, bevel=0.0012)
    # Its two arms, running forward under the barrel.
    for s_ in (1, -1):
        s.put("stainless", box(min(s_ * 0.0100, s_ * 0.0156), max(s_ * 0.0100, s_ * 0.0156), -0.0120, -0.0070, 0.0300, 0.1200), bevel=0.0008)
    c = Carve("stainless", front([(-0.0150, -0.0066, 0.001), (0.0150, -0.0066, 0.001), (0.0155, 0.0060, 0.004), (0.0068, 0.0285, 0.002), (-0.0068, 0.0285, 0.002), (-0.0155, 0.0060, 0.004)], 0.0362, 0.1820))
    c.keep(side([(0.0362, -0.0070), (0.1800, -0.0070, 0.003), (0.1820, 0.0060, 0.004), (0.1740, 0.0290, 0.003), (0.0362, 0.0290)], 0.05))
    for s_, x0, x1 in both(0.0148, 0.05):
        c.cut(side(capsule(0.0560, 0.1540, 0.0010, 0.0026), x0, x1))
    c.cut(tube(0.1500, 0.2, 0.0066, segs=28, zone="bore"))
    c.into(b, bevel=0.0014)
    c = Carve("steel", tube(-0.0010, 0.0500, 0.0092, y=0.0040, segs=32), box(-0.0075, 0.0125, 0.0088, 0.0245, 0.0000, 0.0362))
    c.into(b, bevel=0.0008)
    c = Carve("stainless", tube(0.1780, 0.1840, 0.0092, segs=36))
    bore_hole(c, 0.1840, 0.0064)
    c.into(b, bevel=0.0008)
    rail(b, 0.0420, 0.1500, 0.0268, "stainless", scale=0.62)
    s.put("blued", side([(-0.0700, 0.0240), (-0.0660, 0.0315, 0.002), (-0.0500, 0.0315, 0.002), (-0.0440, 0.0240)], 0.0090), bevel=0.0008)
    eye = clear_sights(s, b, 0.0415, -0.0590, 0.0305, 0.1590, 0.0270, width=0.0190)
    # The frame.
    c = Carve("stainless", side([(0.1700, -0.0122, 0.001), (0.1700, -0.0240, 0.006), (0.1600, -0.0300, 0.005), (0.0500, -0.0340, 0.004), (0.0400, -0.0310), (-0.0250, -0.0330, 0.004), (-0.0640, -0.0340, 0.008), (-0.0860, -0.0190, 0.004), (-0.0840, -0.0122, 0.003)], 0.0144))
    for s_, x0, x1 in both(0.0137, 0.03):
        c.cut(side([(0.0560, -0.0170, 0.003), (0.1580, -0.0170, 0.003), (0.1540, -0.0245, 0.004), (0.0560, -0.0275, 0.003)], x0, x1))
    c.into(b, bevel=0.0016)
    guard(b, -0.0230, 0.0480, -0.0310, -0.0590, "stainless", half_width=0.0064, thick=0.0040, r=0.012)
    trigger(g, 0.0000, -0.0300, 0.0185)
    well = pistol_mag(g, (-0.0240, -0.0300), 0.054, 16, 0.0118, 0.1035, inset=(0.0090, 0.0100), round_=(0.0066, 0.0326, 0.0340, 0.98, 0.94))
    g.point("Grip", *pistol_grip(b, (-0.0240, -0.0300), 0.054, 0.100, 16, "checker", half_width=0.0170, groove=0.0010, square=2.7, base=0.0, top_width=0.0140, flare=0.0005, cut=(well,)))
    # Hammer, safety, slide stop, magazine button.
    c = Carve("blued", side([(-0.0700, -0.0120), (-0.0760, 0.0060, 0.003), (-0.0930, 0.0170, 0.004), (-0.0905, 0.0215, 0.003), (-0.0780, 0.0160, 0.004), (-0.0680, 0.0060)], 0.0040)).cut(pin(-0.01, 0.01, 0.0160, -0.0850, 0.0018))
    c.into(b, bevel=0.0008)
    for s_, x0, x1 in both(0.0156, 0.0176):
        s.put("blued", side(circle(-0.0290, 0.0000, 0.0052, 26), x0, x1), bevel=0.0006)
    b.put("blued", side([(-0.0130, -0.0130, 0.001), (0.0260, -0.0145, 0.002), (0.0260, -0.0190, 0.002), (-0.0130, -0.0180, 0.002)], -0.0166, -0.0140), pin(-0.0176, 0.0140, -0.0420, -0.0270, 0.0048), pin(-0.0158, 0.0152, -0.0250, 0.0480, 0.0044), bevel=0.0009)
    k.text("L", 0.1050, 0.0120, 0.0062, "RECOIL .50")
    k.text("R", 0.1050, 0.0120, 0.0050, "NXTBIT ARMS")
    k.text("R", 0.1100, -0.0220, 0.0030, "CAL. .50  NB 50-3390")
    g.point("Muzzle", (0, 0, 0.1840))
    g.point("Eye", (0, eye, -0.3400))
    g.point("Rail", (0, 0.0320, 0.0500))
    g.point("Under", (0, -0.0330, 0.1200))
    g.point("Side", (0.0145, -0.0220, 0.1200))
    a = math.radians(16)
    g.point("Mag", (0, -0.1250, -0.0800), (0, math.cos(a), math.sin(a)))
    g.point("Butt", (0, 0, -0.0780))
    return g


# ---------------------------------------------------------------------------- the RPG-7

def rpg7():
    g = Firearm("rl_rpg7")
    b, k = g.body, g.marks
    # The tube, open at both ends: a flared venturi behind.
    c = Carve("blued", turned_part([(-0.5750, 0), (-0.5750, 0.0465), (-0.5700, 0.0480), (-0.5620, 0.0465), (-0.5200, 0.0385), (-0.4800, 0.0285), (-0.4500, 0.0225), (-0.4300, 0.0212), (0.3500, 0.0205), (0.3540, 0.0240), (0.3780, 0.0240), (0.3800, 0.0225), (0.3800, 0)], segs=48))
    c.cut(turned_part([(-0.60, 0), (-0.60, 0.0480), (-0.5740, 0.0436), (-0.5200, 0.0345), (-0.4500, 0.0180), (-0.3000, 0.0175), (-0.3000, 0)], segs=44, zone="bore"), tube(0.1500, 0.40, 0.0178, segs=36, zone="bore"))
    c.into(b, bevel=0.0008)
    for z in (-0.4300, -0.3000, 0.0600, 0.2600):
        b.put("blued", tube(z - 0.0060, z + 0.0060, 0.0232, segs=40), bevel=0.0012)
    # The wooden heat guard: two halves, strapped on.
    c = Carve("wood", loft([(0, -0.2790, 0, 0.0265, 0.0265, 0.0265, 2), (0, -0.2600, 0, 0.0300, 0.0300, 0.0300, 2), (0, -0.1300, 0, 0.0310, 0.0310, 0.0310, 2), (0, 0.0000, 0, 0.0300, 0.0300, 0.0300, 2), (0, 0.0190, 0, 0.0265, 0.0265, 0.0265, 2)], segs=44, ends=(0.001, 0.001)))
    c.cut(tube(-0.4, 0.2, 0.0206, segs=36), box(-0.05, 0.05, -0.0006, 0.0006, -0.4, 0.2))
    c.into(b, bevel=0.0006)
    for z in (-0.2620, -0.1300, 0.0020):
        b.put("stamped", tube(z - 0.0055, z + 0.0055, 0.0318, segs=44), bevel=0.0009)
        for s_ in (1, -1):
            screw(b, (s_ * 0.0318, 0.0, z), 0.0030, out=s_, kind="slot", zone="steel")
    # The firing group, the grip and the second grip.
    c = Carve("stamped", side([(-0.0700, -0.0180), (-0.0700, -0.0330, 0.008), (-0.0300, -0.0400, 0.006), (0.0420, -0.0400, 0.006), (0.0560, -0.0280, 0.006), (0.0560, -0.0180)], 0.0115))
    c.into(b, bevel=0.0014)
    guard(b, -0.0300, 0.0340, -0.0390, -0.0620, "stamped", half_width=0.0050, thick=0.0022, r=0.010)
    trigger(g, 0.0000, -0.0380, 0.0180)
    c = Carve("blued", side([(-0.0400, -0.0280), (-0.0560, -0.0400, 0.004), (-0.0660, -0.0460, 0.003), (-0.0620, -0.0380, 0.003), (-0.0520, -0.0260)], 0.0034))
    c.into(b, bevel=0.0008)
    g.point("Grip", *pistol_grip(b, (-0.0260, -0.0220), 0.040, 0.095, 10, "wood_up", half_width=0.0150, square=2.6, swell=0.0045, top_width=0.0110))
    b.put("stamped", side([(0.1400, -0.0180), (0.1400, -0.0270, 0.004), (0.2020, -0.0270, 0.004), (0.2020, -0.0180)], 0.0095), tube(0.1440, 0.1560, 0.0226, segs=40), tube(0.1860, 0.1980, 0.0226, segs=40), bevel=0.0011)
    up = pistol_grip(b, (0.1900, -0.0200), 0.034, 0.088, 4, "wood_up", half_width=0.0135, square=2.5, swell=0.004, top_width=0.0095)
    g.point("Foregrip", up[0], up[1])
    # Folding iron sights, and the folded bracket for the optic on the left.
    c = Carve("blued", tube(0.3420, 0.3520, 0.0238, segs=40), side([(0.3430, 0.0190), (0.3500, 0.0420, 0.003), (0.3640, 0.0420, 0.003), (0.3640, 0.0190)], 0.0058))
    c.into(b, bevel=0.0010)
    post_sight(b, 0.3570, 0.0410, 0.0510, ears=(0.0050, 0.0540, 0.0017, 0.0060))
    c = Carve("blued", side([(-0.0420, 0.0280), (-0.0380, 0.0400, 0.003), (-0.0120, 0.0400, 0.003), (-0.0060, 0.0280)], 0.0090))
    c.into(b, bevel=0.0010)
    c = Carve("blued", box(-0.0095, 0.0095, 0.0380, 0.0560, -0.0235, -0.0205))
    c.cut(front(block(-0.0062, 0.0062, 0.0415, 0.0500, 0.0015), -0.05, 0.0), front([(-0.0018, 0.0520, 0.0006), (0.0018, 0.0520, 0.0006), (0.0018, 0.07), (-0.0018, 0.07)], -0.05, 0.0))
    c.into(b, bevel=0.0004)
    b.put("anod_dark", box(-0.0440, -0.0290, -0.0070, 0.0080, -0.1200, -0.0500), box(-0.0500, -0.0420, -0.0100, 0.0110, -0.1080, -0.0620), rod((-0.0470, 0.0100, -0.0850), (-0.0470, 0.0190, -0.0850), 0.0055, segs=22), bevel=0.0014)
    # The sling's rings.
    for z in (0.2600, -0.3000):
        c = Carve("steel", side(block(z - 0.0110, z + 0.0110, -0.0350, -0.0220, 0.003), 0.0014)).cut(side(block(z - 0.0088, z + 0.0088, -0.0328, -0.0242, 0.002), 0.01))
        c.into(b, bevel=0.0004)
    # The grenade: booster down the tube, the warhead with its long nose, the piezo fuze.
    m = g.mag
    m.put("warhead", tube(0.2000, 0.3640, 0.0165, segs=32), bevel=0.0008)
    c = Carve("warhead", turned_part([(0.3600, 0), (0.3600, 0.0185), (0.3640, 0.0195), (0.4100, 0.0195), (0.4200, 0.0210), (0.4440, 0.0405), (0.4520, 0.0425), (0.5560, 0.0425), (0.5560, 0)], segs=48))
    for i in range(6):                           # the booster's vents
        a = math.radians(i * 60 + 30)
        c.cut(rod((math.cos(a) * 0.0130, math.sin(a) * 0.0130, 0.3880), (math.cos(a) * 0.03, math.sin(a) * 0.03, 0.3760), 0.0036, segs=14, zone="bore"))
    c.into(m, bevel=0.0008)
    m.put("steel", tube(0.5550, 0.5640, 0.0432, segs=48), bevel=0.0010)
    m.put("warhead", turned_part([(0.5630, 0), (0.5630, 0.0420), (0.5700, 0.0400), (0.6200, 0.0305), (0.6700, 0.0205), (0.7080, 0.0135), (0.7180, 0.0125), (0.7180, 0)], segs=48), bevel=0.0005)
    m.put("steel", turned_part([(0.7170, 0), (0.7170, 0.0115), (0.7300, 0.0112), (0.7320, 0.0090), (0.7480, 0.0068), (0.7540, 0.0040), (0.7550, 0)], segs=32), bevel=0.0005)
    k.text("RL", 0.5000, 0.0010, 0.0110, "RECOIL HEAT", "white")
    k.text("RL", 0.5000, -0.0160, 0.0070, "LOT 7-0318", "white")
    k.text("L", 0.3000, 0.0000, 0.0045, "NXTBIT ARMS  RPG-7")
    k.text("R", 0.3000, 0.0000, 0.0045, "NB-0761-115")
    g.point("Muzzle", (0, 0, 0.4000))
    g.point("Eye", (0, 0.0520, -0.2600))
    g.point("Rail", (0, 0.0300, -0.1000))
    g.point("Mag", (0, 0, 0.3800), (0, 0, -1))
    g.point("Butt", (0, -0.0200, -0.2200))
    return g


# ---------------------------------------------------------------------------- the M202

def m202():
    g = Firearm("rl_m202")
    b, k = g.body, g.marks
    holes = [(sx * 0.0280, sy * 0.0280) for sx in (-1, 1) for sy in (-1, 1)]
    # Four tubes in one ribbed box.
    c = Carve("olive", front(block(-0.0595, 0.0595, -0.0595, 0.0595, 0.010), -0.3560, 0.3560))
    for s_, x0, x1 in both(0.0582, 0.08):
        for y in (-0.0280, 0.0280):
            c.cut(side(block(-0.2850, -0.0900, y - 0.0190, y + 0.0190, 0.008), x0, x1), side(block(-0.0700, 0.1050, y - 0.0190, y + 0.0190, 0.008), x0, x1), side(block(0.1250, 0.2950, y - 0.0190, y + 0.0190, 0.008), x0, x1))
    for x in (-0.0280, 0.0280):
        for y0, y1 in ((0.0582, 0.08), (-0.08, -0.0582)):
            c.cut(top([(-0.2850, x - 0.0180, 0.008), (-0.1000, x - 0.0180, 0.008), (-0.1000, x + 0.0180, 0.008), (-0.2850, x + 0.0180, 0.008)], y0, y1), top([(0.0200, x - 0.0180, 0.008), (0.2800, x - 0.0180, 0.008), (0.2800, x + 0.0180, 0.008), (0.0200, x + 0.0180, 0.008)], y0, y1))
    for x, y in holes:
        c.cut(tube(0.1800, 0.40, 0.0222, x=x, y=y, segs=36, zone="bore"), tube(-0.40, -0.2000, 0.0222, x=x, y=y, segs=36, zone="bore"))
    c.into(b, bevel=0.0016)
    # The end frames, the latches of the front cover, the hinge, the swept-back handle.
    for z0, z1 in ((-0.3600, -0.3300), (0.3260, 0.3600)):
        c = Carve("olive_steel", front(block(-0.0635, 0.0635, -0.0635, 0.0635, 0.011), z0, z1))
        for x, y in holes:
            c.cut(tube(z0 - 0.05, z1 + 0.05, 0.0232, x=x, y=y, segs=36))
        c.into(b, bevel=0.0024, segs=3)
    for x, y in holes:
        for z in (0.3590, -0.3630):
            c = Carve("blued", tube(z, z + 0.0040, 0.0262, x=x, y=y, segs=40)).cut(tube(z - 0.01, z + 0.02, 0.0220, x=x, y=y, segs=36))
            c.into(b, bevel=0.0009)
    for s_ in (1, -1):
        for y in (-0.0300, 0.0300):
            c = Carve("steel", side([(0.3120, y - 0.0080, 0.002), (0.3480, y - 0.0060, 0.003), (0.3480, y + 0.0060, 0.003), (0.3120, y + 0.0080, 0.002)], min(s_ * 0.0630, s_ * 0.0672), max(s_ * 0.0630, s_ * 0.0672)))
            c.add(pin(min(s_ * 0.0630, s_ * 0.0690), max(s_ * 0.0630, s_ * 0.0690), y, 0.3180, 0.0044))
            c.into(b, bevel=0.0010)
    b.put("steel", rod((-0.0450, -0.0660, 0.3430), (0.0450, -0.0660, 0.3430), 0.0042, segs=18), bevel=0.0006)
    # The clip of four rockets, their noses in the tubes.
    m = g.mag
    for x, y in holes:
        m.put("warhead", turned_part([(0.2000, 0), (0.2000, 0.0195), (0.3820, 0.0195), (0.3820, 0)], x=x, y=y, segs=36), bevel=0.0006)
        m.put("steel", tube(0.3800, 0.3860, 0.0203, x=x, y=y, segs=36), bevel=0.0008)
        m.put("hull", turned_part([(0.3850, 0), (0.3850, 0.0192), (0.3980, 0.0180), (0.4120, 0.0142), (0.4230, 0.0085), (0.4290, 0.0030), (0.4300, 0)], x=x, y=y, segs=36), bevel=0.0002)
    c = Carve("steel", box(-0.0360, 0.0360, -0.0060, 0.0060, 0.3680, 0.3740), box(-0.0060, 0.0060, -0.0360, 0.0360, 0.3680, 0.3740), tube(0.3660, 0.3800, 0.0100, segs=28))
    c.into(m, bevel=0.0011)
    # Trigger housing, grips, shoulder rest.
    c = Carve("blued", side([(-0.0800, -0.0580), (-0.0800, -0.0660, 0.004), (-0.0300, -0.0740, 0.005), (0.0420, -0.0740, 0.005), (0.0560, -0.0660, 0.004), (0.0560, -0.0580)], 0.0130))
    c.into(b, bevel=0.0013)
    guard(b, -0.0300, 0.0340, -0.0730, -0.0960, "blued", half_width=0.0054, thick=0.0026, r=0.010)
    trigger(g, 0.0000, -0.0720, 0.0180)
    g.point("Grip", *pistol_grip(b, (-0.0260, -0.0600), 0.040, 0.095, 10, "stipple", half_width=0.0150, square=2.6, swell=0.0045, groove=0.0010, top_width=0.0125))
    b.put("blued", side([(0.1720, -0.0580), (0.1720, -0.0670, 0.004), (0.2320, -0.0670, 0.004), (0.2320, -0.0580)], 0.0110), bevel=0.0011)
    up = pistol_grip(b, (0.2200, -0.0600), 0.034, 0.088, 4, "stipple", half_width=0.0135, square=2.5, swell=0.004, groove=0.0010, top_width=0.0105)
    g.point("Foregrip", up[0], up[1])
    c = Carve("rubber", side([(-0.3050, -0.0570), (-0.3050, -0.0720, 0.006), (-0.2700, -0.0800, 0.02), (-0.1700, -0.0800, 0.02), (-0.1350, -0.0720, 0.006), (-0.1350, -0.0570)], 0.0320))
    for z in row(-0.2900, -0.1500, 0.0140):
        c.cut(box(-0.05, 0.05, -0.10, -0.0785, z - 0.0020, z + 0.0020))
    c.into(b, bevel=0.0030, segs=3)
    # The folding sights on top, and the strap's rings.
    c = Carve("blued", side([(-0.1000, 0.0580), (-0.0960, 0.0720, 0.003), (-0.0560, 0.0720, 0.003), (-0.0500, 0.0580)], 0.0120))
    c.into(b, bevel=0.0010)
    c = Carve("blued", box(-0.0100, 0.0100, 0.0700, 0.0940, -0.0720, -0.0685))
    c.cut(front(block(-0.0066, 0.0066, 0.0745, 0.0860, 0.0015), -0.1, 0.0), front([(-0.0018, 0.0888, 0.0006), (0.0018, 0.0888, 0.0006), (0.0018, 0.11), (-0.0018, 0.11)], -0.1, 0.0))
    c.into(b, bevel=0.0004)
    c = Carve("blued", side([(0.2880, 0.0575), (0.2960, 0.0800, 0.003), (0.3140, 0.0800, 0.003), (0.3200, 0.0575)], 0.0062))
    c.into(b, bevel=0.0009)
    post_sight(b, 0.3080, 0.0790, 0.0890, ears=(0.0050, 0.0920, 0.0018, 0.0060))
    for z in (-0.3100, 0.3000):
        c = Carve("steel", side(block(z - 0.0140, z + 0.0140, -0.0060, 0.0060, 0.003), -0.0700, -0.0670)).cut(side(block(z - 0.0115, z + 0.0115, -0.0035, 0.0035, 0.002), -0.08, -0.05))
        c.add(box(-0.0690, -0.0590, -0.0020, 0.0020, z - 0.0120, z - 0.0090))
        c.into(b, bevel=0.0005)
    k.text("RL", 0.0170, 0.0310, 0.0100, "NXTBIT ARMS", "white")
    k.text("RL", 0.0170, 0.0180, 0.0070, "RECOIL M202  66 MM", "white")
    k.text("RL", 0.2100, 0.0280, 0.0085, "DANGER", "red")
    k.text("RL", 0.2100, 0.0170, 0.0050, "KEEP CLEAR OF REAR", "white")
    k.text("RL", -0.1880, 0.0280, 0.0060, "BACKBLAST 15 M", "white")
    g.point("Muzzle", (0, 0, 0.3600))
    g.point("Eye", (0, 0.0900, -0.2600))
    g.point("Rail", (0, 0.0600, -0.0500))
    g.point("Mag", (0, 0, 0.3620), (0, 0, -1))
    g.point("Butt", (0, -0.0200, -0.2500))
    return g


# ---------------------------------------------------------------------------- the M32

def m32():
    g = Firearm("gl_m32")
    b, k = g.body, g.marks
    cy, R = -0.0480, 0.0445
    # The drum swings out to the left on a crane to be loaded, and turns a sixth with every round.
    crane = g.moving("Crane", pivot=(-0.0300, -0.1080, 0), axis=(0, 0, 1), degrees=88)
    crane.put("steel", rod((-0.0300, -0.1080, 0.0120), (-0.0300, -0.1080, 0.1480), 0.0058, segs=20), bevel=0.0007)
    c = Carve("anod_dark", front([(-0.0380, -0.1160, 0.007), (-0.0220, -0.1160, 0.007), (0.0110, cy - 0.0060, 0.010), (0.0060, cy + 0.0100, 0.008), (-0.0080, cy + 0.0100, 0.008), (-0.0380, -0.1000, 0.008)], 0.1455, 0.1498))
    c.into(crane, bevel=0.0010)
    drum = g.moving("Cylinder", pivot=(0, cy, 0), axis=(0, 0, 1), degrees=60, parent="Crane")
    c = Carve("anod", turned_part([(0.0115, 0), (0.0115, 0.0660), (0.0140, 0.0685), (0.0240, 0.0685), (0.0260, 0.0670), (0.1300, 0.0670), (0.1320, 0.0685), (0.1425, 0.0685), (0.1450, 0.0660), (0.1450, 0)], y=cy, segs=72))
    for i in range(6):
        a, f = math.radians(90 - i * 60), math.radians(60 - i * 60)
        x, y = math.cos(a) * R, cy + math.sin(a) * R
        c.cut(tube(-0.01, 0.17, 0.0206, x=x, y=y, segs=36, zone="bore"))
        fx, fy = math.cos(f), math.sin(f)
        c.cut(loft([(cy + fy * 0.0720, z, 0, 0.0105, 0.0105, 0.0105, 2, fx * 0.0720) for z in (0.0420, 0.0600, 0.0950, 0.1150)], segs=24, ends=(0.010, 0.010)))
        case = g.moving("Loaded%d" % (i + 1), parent="Cylinder")
        case.put("steel", turned_part([(0.0092, 0), (0.0092, 0.0204), (0.0098, 0.0211), (0.0113, 0.0211), (0.0114, 0.0200), (0.0560, 0.0200), (0.0560, 0)], x=x, y=y, segs=32), bevel=0)
        case.put("copper", tube(0.0089, 0.0096, 0.0055, x=x, y=y, segs=18), bevel=0)
    c.into(drum, bevel=0.0010)
    # The round in the hand: a 40 mm grenade in its case, as it lies in the top chamber.
    r = g.moving("Round", travel=(0, 0, -0.1000), parent="Crane")
    r.put("steel", turned_part([(0.0092, 0), (0.0092, 0.0204), (0.0098, 0.0216), (0.0118, 0.0216), (0.0122, 0.0198), (0.0560, 0.0198), (0.0560, 0)], y=cy + R, segs=36), bevel=0.0003)
    r.put("copper", tube(0.0089, 0.0096, 0.0055, y=cy + R, segs=18), bevel=0)
    r.put("brass", turned_part([(0.0550, 0), (0.0550, 0.0200), (0.0580, 0.0202), (0.0720, 0.0202), (0.0860, 0.0178), (0.0980, 0.0118), (0.1040, 0.0060), (0.1060, 0)], y=cy + R, segs=36), bevel=0.0002)
    # The frame: breech block behind the drum, the arch over it, the yoke in front.
    c = Carve("anod", side([(-0.0850, 0.0300, 0.003), (0.0070, 0.0300), (0.0070, -0.0640, 0.003), (-0.0350, -0.0680, 0.004), (-0.0850, -0.0400, 0.012)], 0.0210))
    for s_, x0, x1 in both(0.0198, 0.03):
        c.cut(side([(-0.0720, 0.0160, 0.004), (-0.0120, 0.0160, 0.004), (-0.0120, -0.0260, 0.004), (-0.0720, -0.0180, 0.006)], x0, x1))
    c.into(b, bevel=0.0018)
    c = Carve("anod", turned_part([(-0.0020, 0), (-0.0020, 0.0600), (0.0000, 0.0620), (0.0070, 0.0620), (0.0070, 0)], y=cy, segs=56))
    c.keep(box(-0.0620, 0.0620, -0.0850, 0.03, -0.1, 0.1))
    c.cut(tube(-0.05, 0.05, 0.0150, x=0.0385, y=cy + 0.0225, segs=30))
    c.into(b, bevel=0.0012)
    c = Carve("anod_dark", front([(-0.0200, 0.0215, 0.002), (0.0200, 0.0215, 0.002), (0.0165, 0.0300, 0.002), (-0.0165, 0.0300, 0.002)], -0.0850, 0.1780))
    c.into(b, bevel=0.0010)
    rail(b, -0.0750, 0.1720, 0.0290, "anod_dark")
    c = Carve("anod", front([(-0.0230, 0.0300, 0.004), (0.0230, 0.0300, 0.004), (0.0280, 0.0000, 0.010), (0.0210, -0.0600, 0.014), (0.0120, -0.1180, 0.010), (-0.0120, -0.1180, 0.010), (-0.0210, -0.0600, 0.014), (-0.0280, 0.0000, 0.010)], 0.1505, 0.1760))
    c.cut(front([(-0.0095, -0.0500, 0.005), (0.0095, -0.0500, 0.005), (0.0060, -0.1020, 0.005), (-0.0060, -0.1020, 0.005)], 0.1600, 0.20))
    c.into(b, bevel=0.0020)
    b.put("steel", rod((0, cy, -0.0040), (0, cy, 0.0112), 0.0082, segs=22), rod((0, cy, 0.1450), (0, cy, 0.1530), 0.0065, segs=20), bevel=0.0008)
    # The rifled barrel and the four-railed guard round it.
    c = Carve("barrel", turned_part([(0.1700, 0), (0.1700, 0.0255), (0.4250, 0.0250), (0.4260, 0.0270), (0.4380, 0.0270), (0.4400, 0.0256), (0.4400, 0)], segs=52))
    c.cut(tube(0.2500, 0.45, 0.0204, segs=40, zone="bore"))
    c.into(b, bevel=0.0009)
    for i in range(6):
        a = math.radians(i * 60)
        b.put("barrel", rod((math.cos(a) * 0.0205, math.sin(a) * 0.0205, 0.3600), (math.cos(a + 0.5) * 0.0205, math.sin(a + 0.5) * 0.0205, 0.4370), 0.0011, segs=6), bevel=0)
    b.put("anod_dark", tube(0.1870, 0.1990, 0.0286, segs=44), bevel=0.0010)          # the nut that holds the guard to it
    c = Carve("anod", front([(-0.0140, -0.0320, 0.002), (0.0140, -0.0320, 0.002), (0.0320, -0.0140, 0.002), (0.0320, 0.0140, 0.002), (0.0140, 0.0320, 0.002), (-0.0140, 0.0320, 0.002), (-0.0320, 0.0140, 0.002), (-0.0320, -0.0140, 0.002)], 0.1950, 0.3800))
    c.cut(tube(0.15, 0.45, 0.0270, segs=44, zone="bore"))
    for i in range(4):
        for z in row(0.2150, 0.3600, 0.0290):
            c.cut(turned(rod((0, 0.02, z), (0, 0.05, z), 0.0055, segs=20), (0, 0, 45 + 90 * i)))
    c.into(b, bevel=0.0010)
    rail(b, 0.2000, 0.3700, 0.0310, "anod_dark")
    rail(b, 0.2000, 0.3700, 0.0310, "anod_dark", face="bottom")
    rail(b, 0.2100, 0.3600, 0.0310, "anod_dark", face="right")
    rail(b, 0.2100, 0.3600, 0.0310, "anod_dark", face="left")
    guard(b, -0.0310, 0.0370, -0.0640, -0.0910, "anod_dark", half_width=0.0062, thick=0.0032, r=0.011)
    b.put("anod_dark", box(-0.0100, 0.0100, -0.0720, -0.0500, -0.0350, 0.0400), bevel=0.0012)
    trigger(g, 0.0000, -0.0700, 0.0170)
    g.point("Grip", *pistol_grip(b, (-0.0260, -0.0650), 0.045, 0.095, 18, "stipple", half_width=0.0145, groove=0.0014, square=2.6, top_width=0.0130))
    up = pistol_grip(b, (0.3300, -0.0415), 0.034, 0.088, 2, "stipple", half_width=0.0135, groove=0.0010, square=2.4, top_width=0.0115)
    g.point("Foregrip", up[0], up[1])
    for s_, x0, x1 in both(0.0205, 0.0245):
        b.put("blued", side([(-0.0440, -0.0320, 0.003), (-0.0220, -0.0310, 0.002), (-0.0210, -0.0360, 0.002), (-0.0440, -0.0400, 0.004)], x0, x1), bevel=0.0010)
    # The sliding stock.
    s = g.stock
    b.put("anod_dark", tube(-0.0980, -0.0820, 0.0190, y=-0.0120, segs=36), bevel=0.0014)
    s.put("anod_dark", tube(-0.2700, -0.0900, 0.0142, y=-0.0120, segs=32), bevel=0.0008)
    c = Carve("poly_main", side([(-0.2000, 0.0100, 0.006), (-0.2200, 0.0190, 0.006), (-0.3280, 0.0240, 0.005), (-0.3360, 0.0200, 0.004), (-0.3360, -0.0800, 0.006), (-0.3200, -0.0850, 0.008), (-0.2700, -0.0500, 0.02), (-0.2100, -0.0360, 0.008), (-0.2000, -0.0300, 0.004)], 0.0205))
    c.cut(side([(-0.2820, -0.0370, 0.006), (-0.3220, -0.0370, 0.006), (-0.3220, -0.0700, 0.006)], 0.05))
    for s_, x0, x1 in both(0.0193, 0.05):
        c.cut(side(block(-0.3180, -0.2150, 0.0020, 0.0110, 0.004), x0, x1))
    c.into(s, bevel=0.0028, segs=3)
    c = Carve("rubber", side([(-0.3350, 0.0235, 0.003), (-0.3460, 0.0210, 0.006), (-0.3475, -0.0300, 0.08), (-0.3460, -0.0830, 0.006), (-0.3350, -0.0840, 0.003)], 0.0210))
    for y in row(-0.0760, 0.0160, 0.0080):
        c.cut(box(-0.05, 0.05, y - 0.0013, y + 0.0013, -0.36, -0.3440))
    c.into(s, bevel=0.0016)
    # The reflex sight on the top rail.
    i = g.irons
    c = Carve("anod_dark", box(-0.0215, 0.0215, 0.0370, 0.0450, -0.0500, 0.0350))
    c.into(i, bevel=0.0014)
    c = Carve("anod_dark", front([(-0.0240, 0.0430, 0.002), (0.0240, 0.0430, 0.002), (0.0240, 0.0760, 0.008), (0.0170, 0.0840, 0.006), (-0.0170, 0.0840, 0.006), (-0.0240, 0.0760, 0.008)], -0.0420, 0.0300))
    c.cut(front([(-0.0205, 0.0465, 0.002), (0.0205, 0.0465, 0.002), (0.0205, 0.0745, 0.006), (0.0150, 0.0808, 0.005), (-0.0150, 0.0808, 0.005), (-0.0205, 0.0745, 0.006)], -0.1, 0.1))
    c.cut(side([(-0.0320, 0.0520, 0.003), (0.0060, 0.0520, 0.003), (-0.0060, 0.0700, 0.003), (-0.0320, 0.0700, 0.003)], 0.05))
    c.into(i, bevel=0.0010)
    i.put("anod_dark", rod((0.0230, 0.0520, 0.0190), (0.0300, 0.0520, 0.0190), 0.0070, segs=28), bevel=0.0010)
    i.put("glow", box(-0.0050, 0.0050, 0.0462, 0.0480, 0.0225, 0.0265), bevel=0)
    for s_ in (1, -1):
        screw(i, (s_ * 0.0215, 0.0405, -0.0300), 0.0030, out=s_)
        screw(i, (s_ * 0.0215, 0.0405, 0.0150), 0.0030, out=s_)
    side_marks(g, "L", -0.0420, 0.0080, "NXTBIT ARMS", "RECOIL M32", "40 MM", "NB 32-0606", 0.0042)
    k.text("R", -0.0420, 0.0040, 0.0050, "40 x 46", "white")
    g.point("Muzzle", (0, 0, 0.4400))
    g.point("Eye", (0, 0.0620, -0.2000))
    g.point("Rail", (0, 0.0395, -0.0200))
    g.point("Under", (0, -0.0415, 0.2600))
    g.point("Side", (0.0415, 0, 0.2900))
    g.point("Butt", (0, -0.0300, -0.3470))
    return g


ALL = {"pistol_m17": m17, "pistol_m1911": m1911, "pistol_357": revolver, "pistol_93r": beretta93r, "pistol_skorpion": skorpion,
       "pistol_deagle": deagle, "rl_rpg7": rpg7, "rl_m202": m202, "gl_m32": m32}

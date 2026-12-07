#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-SA-4.0

"""Generate the Librescoot boot animation Lottie.

Usage: gen-boot-animation.py <assets.json> <out.json>

The logotype raster comes from the Lottie given as the first argument, which
may be the shipped librescoot.json itself. The headlight follows the Figma
layers of Frontlicht (unlit, the kernel logo at 1:1) and frontlicht-all-on
(housing, ring light, ring glow, lamp glow, lamp). The flame and its
reflection come from assets/librescoot-flame.svg (Figma), so the realistic
flame can morph into the real outline point for point.

Three parts, each with its own local timeline:

  1. boot to ring light   unlit headlight (the kernel logo), ring light on
  2. ring light to flame   headlight on, straight on into brighter and bluer;
                           the light forms a flame as the assembly tips back
                           and lands as a line on top of the type with a jolt;
                           the flame bursts out and crystallizes, its
                           reflection growing in with it
  3. logotype              the line scans down through the type, revealing
                           it light grey and fading as it goes; the type
                           swells up to white as the flame settles

The terminal hold loops: the flame keeps flickering, and its light and the
type breathe together.

Hold boundaries sit on multiples of 4 frames so they land on stream frames
when packed at 25 fps.
"""
import json
import math
import os
import sys

FR = 100
W = H = 800
CX = CY = 400

P1 = 40
P1_STATIC = 8            # headlight off, matches the kernel logo
P1_RING_ON = (8, 40)     # ring light on

P2 = 260
P2_LIGHT = (0, 80)       # headlight on, 0.8 s like the real drive-light fade
P2_BLUE = (80, 112)      # straight on into brighter and bluer
P2_HOLD = (112, 120)     # wait here until cued
P2_FALL = (120, 168)     # a jolt, then the assembly tips back and lands as a line
P2_BURST = (164, 196)    # realistic flame bursts out of the fallen lamp
P2_CRYSTAL = (196, 256)  # and settles into the styled flame
P2_SCAN = (168, 192)     # the line scans down through the logotype, revealing it
SHAKE = 7                # jolt at the burst, in composition units, decays over 0.2 s

P3 = 240                 # terminal hold: the flame lives on and its light breathes
LIVE = 0.1               # flame turbulence left once it has crystallized

T2 = P1
T3 = P1 + P2   # start of the terminal hold
OP = P1 + P2 + P3

# Figma frontlicht-all-on, scaled from its 117 px frame so the housing is
# 64 px on the 480 px screen like the kernel logo (Figma Frontlicht at 1:1).
K = 64 / (480 / W) / 53.6004
OFF = 53.6004 / 64       # Frontlicht (unlit) units to frontlicht-all-on units
HOUSING_R = 53.6004 * K
RING_R = 44.826 * K
RING_W = 6.10396 * K
LAMP_GLOW_R = 15.0692 * K
CORE_RX, CORE_RY = 12.0172 * K, 8.9652 * K
LAMP_Z = -30
PIVOT_Y = CY + HOUSING_R  # bottom of the housing, the tipping edge
GROUND_Y = 580           # flame base
TYPE_Y = 657
TYPE_W = 471
TYPE_H = 92
TYPE_TOP = TYPE_Y - TYPE_H // 2 - 4
TYPE_BOTTOM = TYPE_Y + TYPE_H // 2 + 4
LAND_Y = TYPE_TOP        # the assembly lands flat on top of the logotype
LINE_W = TYPE_W + 30
SPREAD = LINE_W / (2 * RING_R + RING_W)
# Glow blurs and strengths fitted against the Figma PNG export of frontlicht-all-on.
TUNE = {"halo_blur": 0.5, "halo_o": 74, "halo_grow": 1.0, "glow_blur": 0.33, "glow_o": 33.5,
        "soft_blur": 0.35, "lamp_blur": 0.59, "glow_dr": 0.75, "glow_w": 1.17}

EASE = {"i": {"x": [0.42], "y": [1]}, "o": {"x": [0.58], "y": [0]}}
EASE_OUT = {"i": {"x": [0.2], "y": [1]}, "o": {"x": [0.3], "y": [0]}}
QUAD = {"i": {"x": [0.515], "y": [0.955]}, "o": {"x": [0.455], "y": [0.03]}}
LINEAR = {"i": {"x": [1], "y": [1]}, "o": {"x": [0], "y": [0]}}

WHITE = [1, 1, 1]
CYAN = [0.235, 0.973, 1.0]


def static(v):
    return {"a": 0, "k": v}


def anim(*keys):
    """keys: (frame, value[, easing]); easing applies to the segment leaving the key."""
    keys = sorted(keys, key=lambda k: k[0])
    # Where two keys share a frame (one segment ending as the next starts), keep the later one.
    keys = [k for n, k in enumerate(keys) if n == len(keys) - 1 or keys[n + 1][0] != k[0]]
    out = []
    for n, key in enumerate(keys):
        frame, value = key[0], key[1]
        k = {"t": frame, "s": value if isinstance(value, (list, dict)) else [value]}
        if n < len(keys) - 1:
            k.update(key[2] if len(key) > 2 else EASE)
        out.append(k)
    return {"a": 1, "k": out}


def prop(v):
    return v if isinstance(v, dict) else static(v)


def transform(o=None, p=None, s=None, a=None, r=None):
    return {"o": o or static(100), "p": p or static([CX, CY]), "s": s or static([100, 100]),
            "a": a or static([0, 0]), "r": r or static(0)}


def blur_fx(sigma):
    """Gaussian blur; sigma in composition units, constant or an anim()."""
    if isinstance(sigma, dict):
        value = {"a": 1, "k": [dict(k, s=[k["s"][0] / 0.21]) for k in sigma["k"]]}
    else:
        value = static(sigma / 0.21)
    return [{"ty": 29, "en": 1, "ef": [{"ty": 0, "v": value}, {"ty": 7, "v": static(1)},
                                       {"ty": 7, "v": static(0)}]}]


def image_layer(name, ref, **ks):
    return {"ty": 2, "nm": name, "refId": ref, "ks": transform(**ks), "ip": 0, "op": OP, "st": 0, "sr": 1}


def shape_layer(name, items, blur=None, **ks):
    layer = {"ty": 4, "nm": name, "shapes": [group(items)], "ks": transform(**ks),
             "ip": 0, "op": OP, "st": 0, "sr": 1}
    if blur is not None:
        layer["ef"] = blur_fx(blur)
    return layer


def group(items):
    return {"ty": "gr", "it": items + [{"ty": "tr", "p": static([0, 0]), "a": static([0, 0]),
                                         "s": static([100, 100]), "r": static(0), "o": static(100)}]}


def ellipse(size, p=(0, 0)):
    size = [size, size] if not isinstance(size, (list, dict)) else size
    return {"ty": "el", "p": prop(list(p) if not isinstance(p, dict) else p), "s": prop(size)}


def fill(rgb, o=100):
    c = rgb if isinstance(rgb, dict) else static(rgb + [1])
    return {"ty": "fl", "c": c, "o": prop(o)}


def stroke(rgb, w, o=100):
    c = rgb if isinstance(rgb, dict) else static(rgb + [1])
    return {"ty": "st", "c": c, "o": prop(o), "w": prop(w), "lc": 2, "lj": 2}


def colour(*keys):
    """Animated colour: keys of (frame, rgb[, easing])."""
    return anim(*[(k[0], list(k[1]) + [1], *k[2:]) for k in keys])


def gradient(kind, start, end, stops, alphas=None, o=100, stroke_w=None, count=None):
    """kind 1 linear, 2 radial. stops: [(pos, rgb)] with alphas [(pos, a)], or an animated
    flat list with its colour stop count."""
    def flat(st, al):
        k = [v for pos, rgb in st for v in [pos, *rgb]]
        if al:
            k += [v for pos, a in al for v in (pos, a)]
        return k
    g = {"p": count or len(stops), "k": stops if isinstance(stops, dict) else static(flat(stops, alphas))}
    item = {"ty": "gs" if stroke_w else "gf", "t": kind, "o": prop(o), "r": 1,
            "s": static(list(start)), "e": static(list(end)), "g": g}
    if stroke_w:
        item.update({"w": prop(stroke_w), "lc": 2, "lj": 2})
    return item


def grey(v):
    return [v, v, v]


def path(verts, ins, outs, closed=False):
    return {"c": closed, "v": verts, "i": ins, "o": outs}


# ---------------------------------------------------------------------------
# Tipping back about the housing's bottom edge foreshortens each layer by
# cos(theta) and moves it by depth * sin(theta): the recess sinks, the dome
# rises above the rim.

def fall_u(f):
    a, b = T2 + P2_FALL[0], T2 + P2_FALL[1]
    return min(max((f - a) / (b - a), 0), 1)


def fall_theta(f):
    return (math.pi / 2) * fall_u(f) ** 2


def pivot_y(f):
    return PIVOT_Y + (LAND_Y - PIVOT_Y) * fall_u(f) ** 2


def spread_x(f):
    """The assembly widens as it tips, so the ring lands as the logotype line."""
    return round(100 * (1 + (SPREAD - 1) * (1 - math.cos(fall_theta(f)))), 2)


def shake(f):
    """Decaying jolt as the assembly hits the line and the flame bursts out."""
    t = f - (T2 + P2_BURST[0])
    if t < 0 or t >= 20:
        return 0.0, 0.0
    a = SHAKE * (1 - t / 20) ** 2
    return a * math.sin(t * 1.9), a * 0.6 * math.cos(t * 2.7)


def shaken(f, base):
    dx, dy = shake(f)
    return [round(base[0] + dx, 2), round(base[1] + dy, 2)]


def fall_frames():
    a, b = T2 + P2_FALL[0], T2 + P2_FALL[1]
    return list(range(a, b, 4)) + [b]


def tilt(z, min_scale=5):
    pos, scale = [], []
    for f in fall_frames():
        th, p = fall_theta(f), pivot_y(f)
        dx, dy = shake(f)
        pos.append((f, [round(CX + dx, 2), round(p + (CY - p) * math.cos(th) - z * math.sin(th) + dy, 2)], LINEAR))
        scale.append((f, [spread_x(f), round(max(100 * math.cos(th), min_scale), 2)], LINEAR))
    return pos, scale


def lamp_screen(f):
    th, p = fall_theta(f), pivot_y(f)
    dx, dy = shake(f)
    return [round(CX + dx, 2), round(p + (CY - p) * math.cos(th) - LAMP_Z * math.sin(th) + dy, 2)]


def light_curve(start, end, peak=100):
    """The real drive-light fade ramps duty linearly; on screen that is duty^(1/2.2)."""
    return [(start + (end - start) * i / 8, round(peak * (i / 8) ** (1 / 2.2), 1), LINEAR) for i in range(9)]


def hardware(name, z, items, appear, gone, blur=None, extra_o=None):
    pos, scale = tilt(z)
    o = extra_o or anim((appear[0], 0), (appear[1], 100), (gone[0], 100), (gone[1], 0))
    return shape_layer(name, items, blur=blur, o=o, p=anim((appear[0], [CX, CY]), *pos),
                       s=anim((appear[0], [94, 94]), (appear[1], [100, 100]), *scale))


def headlight_layers():
    appear = (-1, 0)
    gone = (T2 + P2_FALL[1] - 6, T2 + P2_FALL[1] + 2)
    f0, f1 = T2 + P2_FALL[0], T2 + P2_FALL[1]
    l0, l1 = T2 + P2_LIGHT[0], T2 + P2_LIGHT[1]
    b0, b1 = T2 + P2_BLUE[0], T2 + P2_BLUE[1]
    layers = []

    # Housing: #1F1F1F unlit, #343434 lit, with a faint light spot towards the lower right.
    layers.append(hardware("housing", 0, [
        # Earlier shapes draw on top, so the spot goes first.
        group([ellipse(2 * HOUSING_R),
               gradient(2, (22.3 * K, 27.1 * K), (22.3 * K + 31.7 * K, 27.1 * K), [(0, WHITE), (1, grey(0))],
                        [(0, 1), (1, 0.54)], o=6)]),
        group([ellipse(2 * HOUSING_R), fill(colour((P1_RING_ON[0], grey(0.122)), (l1, grey(0.204))))])],
        appear, gone))

    # Recessed steps: invisible head-on, their rims catch light while tipping.
    for n, (frac, z) in enumerate([(0.8, -8), (0.62, -16), (0.45, -24)]):
        rim = anim((f0, 0), ((f0 + f1) // 2, 35), (f1, 22), (gone[0], 22), (gone[1], 0))
        layers.append(hardware(f"step {n + 1}", z, [ellipse(2 * HOUSING_R * frac),
                                                    stroke(grey(0.55), 2.5)], appear, gone, extra_o=rim))

    # Unlit lamp in its dark recess (Figma Frontlicht); the lit lamp covers it.
    dark = anim((l0, 100), (l1, 0))
    layers.append(hardware("lamp recess", LAMP_Z, [
        group([ellipse(2 * 24.3701 * OFF * K), fill(grey(0.114))]),
        group([ellipse(2 * 28.0142 * OFF * K), fill(grey(0))])], appear, gone, extra_o=dark))
    layers.append(hardware("lamp lens", LAMP_Z, [
        group([ellipse([2 * CORE_RX, 2 * CORE_RY]), fill(grey(0.282))]),
        group([ellipse(2 * LAMP_GLOW_R), fill(grey(0.216))])], appear, gone,
        blur=1.82206 * OFF * K * TUNE["lamp_blur"], extra_o=dark))

    # Ring light. The stroke itself is ring_layer;
    # these are the Figma glow and shading layers around it.
    g0, g1 = P1_RING_ON
    ring_o = anim((g0, 0, LINEAR), (g1, 100), (f1 - 6, 100), (f1 + 2, 0))
    pos, scale = tilt(2, min_scale=3)
    glow = shape_layer("ring glow", [ellipse(2 * (RING_R + TUNE["glow_dr"] * K)),
                                     stroke(WHITE, (RING_W + 2 * 2.67048 * K) * TUNE["glow_w"], TUNE["glow_o"])],
                       blur=3.81498 * K * TUNE["glow_blur"], o=ring_o, p=anim(*pos), s=anim(*scale))
    shading = shape_layer("ring shading", [
        ellipse(2 * RING_R),
        gradient(2, ((45.3061 - 58.6585) * K, (-5.15033 - 58.1783) * K),
                 ((45.3061 - 58.6585) * K + 59.9137 * K, (-5.15033 - 58.1783) * K),
                 [(0, WHITE), (1, grey(0.314))], o=23, stroke_w=RING_W)],
        o=ring_o, p=anim(*pos), s=anim(*scale))
    # Unlit ring shading (Frontlicht), handing over to the lit shading as the ring turns on.
    sc = ((48.0566 - 63.9996) * OFF * K, (-11.1605 - 64.4552) * OFF * K)
    shading_off = shape_layer("ring shading unlit", [
        ellipse(2 * RING_R),
        gradient(2, sc, (sc[0] + 71.5381 * OFF * K, sc[1]), [(0, WHITE), (1, grey(0))], o=23, stroke_w=RING_W)],
        o=anim((g0, 100), (g1, 0)), p=anim(*pos), s=anim(*scale))
    soft = shape_layer("ring soft", [ellipse(2 * RING_R), stroke(grey(0.925), RING_W)],
                       blur=2.57511 * K * TUNE["soft_blur"], o=ring_o, p=anim(*pos), s=anim(*scale))

    # Lamp: glow, wide halo and core. Headlight on follows the real fade;
    # then the light turns brighter and bluer.
    on = light_curve(l0, l1)
    out = [(b0, 100), (f0, 100), (f1 - 4, 0)]
    pos, scale = tilt(LAMP_Z)
    lamp_glow = shape_layer(
        "lamp glow", [ellipse(2 * LAMP_GLOW_R),
                      fill(colour((b0, grey(0.929)), (b1, [0.7, 0.97, 1])))],
        blur=2.80401 * K * TUNE["lamp_blur"], o=anim(*on, *out), p=anim(*pos), s=anim(*scale))
    grow = 15.2599 * K * TUNE["halo_grow"]
    halo_w, halo_h = 2 * (CORE_RX + grow), 2 * (CORE_RY + grow)
    halo = shape_layer(
        "lamp halo", [ellipse(anim((b0, [halo_w, halo_h]), (b1, [halo_w * 1.1, halo_h * 1.25])),
                              p=anim((b0, [0, 0]), (b1, [0, -halo_h * 0.1]))),
                      fill(colour((b0, WHITE), (b1, [0.45, 0.95, 1])))],
        blur=15.2599 * K * TUNE["halo_blur"], o=anim(*light_curve(l0, l1, TUNE["halo_o"]), (b0, TUNE["halo_o"]), (b1, 90), (f0, 90), (f1 - 4, 0)),
        p=anim(*pos), s=anim(*scale))
    core = shape_layer(
        "lamp", [ellipse([2 * CORE_RX, 2 * CORE_RY]), fill(colour((b0, WHITE), (b1, [0.82, 1, 1])))],
        blur=0.743921 * K, o=anim(*on, *out), p=anim(*pos), s=anim(*scale))

    # Acrylic dome: only its silhouette shows, as a faint rim while tipping.
    dpos, dscale = [], []
    for f in fall_frames():
        th, p = fall_theta(f), pivot_y(f)
        base_y = p + (CY - p) * math.cos(th)
        dx, dy = shake(f)
        dpos.append((f, [round(CX + dx, 2), round(base_y - 0.5 * 34 * math.sin(th) + dy, 2)], LINEAR))
        dscale.append((f, [spread_x(f), round(max(100 * (math.cos(th) + 0.5 * 34 / RING_R * math.sin(th)), 6), 2)], LINEAR))
    dome = shape_layer("dome", [ellipse(2 * (RING_R + RING_W)), stroke(WHITE, 2, 100)],
                       blur=1.2, o=anim((f0, 0), ((f0 + f1) // 2, 28), (f1, 18), (f1 + 12, 0)),
                       p=anim(*dpos), s=anim(*dscale))

    under_ring = layers[:4]
    lens = layers[4:6]
    return under_ring + lens + [glow], [shading_off, shading, soft, lamp_glow, halo, core, dome]


def ring_layer():
    """Ring light stroke: unlit grey, lights up, falls with the assembly, flattens to a line."""
    r0, r1 = P1_RING_ON
    land = T2 + P2_FALL[1]
    pos, scale = tilt(2, min_scale=3)
    # The real ring fade is close to a straight ramp in on-screen brightness.
    lit = colour((r0, grey(0.525), LINEAR), (r1, grey(0.96)))
    return shape_layer(
        "ring", [ellipse(2 * RING_R), stroke(lit, RING_W)],
        p=anim((0, [CX, CY]), *pos),
        s=anim(*scale),
        o=anim((land - 2, 100), (land + 2, 0)))


# ---------------------------------------------------------------------------
# The flame: starts as a soft, flickering, realistic flame and converges onto
# the traced outline of the styled flame, then hands over to the raster.

def load_flame():
    """Closed cubic path of flame.svg (the Figma flame) as (start, cp1, cp2) segments."""
    import re
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "librescoot-flame.svg")) as f:
        svg = f.read()
    d = re.search(r'<path d="([^"]+)"', svg).group(1)
    tokens = re.findall(r"[MCZ]|-?\d*\.?\d+(?:e-?\d+)?", d)
    nums = [float(t) for t in tokens if t not in "MCZ"]
    start = (nums[0], nums[1])
    segs, cur = [], start
    for i in range(2, len(nums), 6):
        c1, c2, end = (nums[i], nums[i + 1]), (nums[i + 2], nums[i + 3]), (nums[i + 4], nums[i + 5])
        segs.append((cur, c1, c2, end))
        cur = end
    return segs


def split(seg, parts):
    """Split a cubic into equal-parameter pieces so turbulence has more points to move."""
    out = []
    p0, p1, p2, p3 = seg
    for n in range(parts):
        t0, t1 = n / parts, (n + 1) / parts

        def at(t):
            mt = 1 - t
            return tuple(mt ** 3 * a + 3 * mt * mt * t * b + 3 * mt * t * t * c + t ** 3 * d
                         for a, b, c, d in zip(p0, p1, p2, p3))

        def d_at(t):
            mt = 1 - t
            return tuple(3 * mt * mt * (b - a) + 6 * mt * t * (c - b) + 3 * t * t * (d - c)
                         for a, b, c, d in zip(p0, p1, p2, p3))
        q0, q3 = at(t0), at(t1)
        h = (t1 - t0) / 3
        d0, d1 = d_at(t0), d_at(t1)
        out.append((q0, (q0[0] + d0[0] * h, q0[1] + d0[1] * h), (q3[0] - d1[0] * h, q3[1] - d1[1] * h), q3))
    return out


FLAME_SEGS = [piece for seg in load_flame() for piece in split(seg, 4)]
_samples = [p for seg in load_flame() for t in range(20)
            for p in [split(seg, 20)[t][0]]]
FLAME_BOX = (min(p[0] for p in _samples), max(p[0] for p in _samples),
             min(p[1] for p in _samples), max(p[1] for p in _samples))
FLAME_BASE = ((FLAME_BOX[0] + FLAME_BOX[1]) / 2, FLAME_BOX[3])
# Same on-screen size as the styled flame in the earlier layout.
FLAME_SCALE = 100 * 312.5 / (FLAME_BOX[1] - FLAME_BOX[0])
GRAD_C = (546, 1042.1)   # Figma radial gradient centre and radii
GRAD_RX, GRAD_RY = 568.427, 443.597
GRAD_SY = GRAD_RY / GRAD_RX


def flame_shape(amp, f, seed=0.0, shrink=1.0):
    """Flame outline at frame f with turbulence amp (0 = the Figma outline).

    Coordinates are pre-stretched vertically by 1/GRAD_SY: the group squashes
    them back, which turns the circular Lottie gradient into Figma's ellipse."""
    bx, by = FLAME_BASE
    top = FLAME_BOX[2]
    n = len(FLAME_SEGS)
    verts, ins, outs = [], [], []

    def move(pt, s):
        x, y = pt
        x, y = bx + (x - bx) * shrink, by + (y - by) * shrink
        h = max(0.0, (by - y) / (by - top))
        # Waves run upwards and along the outline; their periods divide 40
        # frames so a 40 frame hold loops seamlessly.
        w1 = math.sin(2 * math.pi * (f / 40 - 1.3 * h + 3 * s + seed))
        w2 = math.sin(2 * math.pi * (f / 20 + 2.1 * h - 5 * s + seed * 1.7))
        w3 = math.sin(2 * math.pi * (3 * f / 40 + h + 7 * s + seed * 0.6))
        x = bx + (x - bx) * (1 - 0.3 * amp * h)
        x += amp * h ** 1.2 * (80 * w1 + 40 * w2)
        y -= amp * h ** 1.5 * (150 + 120 * w3)
        return x, y

    for i, (p0, c1, c2, _) in enumerate(FLAME_SEGS):
        s = i / n
        v = move(p0, s)
        o = move(c1, s)
        prev = FLAME_SEGS[i - 1]
        ii = move(prev[2], s)
        verts.append(v)
        outs.append((o[0] - v[0], o[1] - v[1]))
        ins.append((ii[0] - v[0], ii[1] - v[1]))
    gy = GRAD_C[1]

    def stretch(pt):
        return [round(pt[0], 2), round(gy + (pt[1] - gy) / GRAD_SY, 2)]

    def stretch_d(d):
        return [round(d[0], 2), round(d[1] / GRAD_SY, 2)]
    return path([stretch(v) for v in verts], [stretch_d(t) for t in ins], [stretch_d(t) for t in outs],
                closed=True)


def sample(prop_anim, f):
    """Linear sample of an anim() value (easing ignored)."""
    keys = prop_anim["k"]
    if f <= keys[0]["t"]:
        return keys[0]["s"]
    for a, b in zip(keys, keys[1:]):
        if f <= b["t"]:
            u = (f - a["t"]) / (b["t"] - a["t"])
            return [x + (y - x) * u for x, y in zip(a["s"], b["s"])]
    return keys[-1]["s"]


def screen_blur(scale, *keys):
    """Blur is applied in layer space, so a scaled layer needs its sigma divided
    by its scale to keep the given on-screen sigma."""
    sigma = anim(*keys)
    frames = sorted({k["t"] for k in sigma["k"]} | {k["t"] for k in scale["k"]}
                    | set(range(sigma["k"][0]["t"], sigma["k"][-1]["t"], 4)))
    return anim(*[(f, round(sample(sigma, f)[0] * 100 / max(sample(scale, f)[0], 1), 2), LINEAR) for f in frames])


def squash_group(items):
    """Group that squashes vertically about the gradient centre (see flame_shape)."""
    return {"ty": "gr", "it": items + [{"ty": "tr", "p": static(list(GRAD_C)), "a": static(list(GRAD_C)),
                                         "s": static([100, 100 * GRAD_SY]), "r": static(0), "o": static(100)}]}


def flame_layers(assets):
    b0, b1 = T2 + P2_BLUE[0], T2 + P2_BLUE[1]
    f0, f1 = T2 + P2_FALL[0], T2 + P2_FALL[1]
    u0, u1 = T2 + P2_BURST[0], T2 + P2_BURST[1]
    c0, c1 = T2 + P2_CRYSTAL[0], T2 + P2_CRYSTAL[1]

    h0, h1, hm = T3, T3 + P3, T3 + P3 // 2

    def amp(f):
        if f <= c0:
            return 1.0
        u = min((f - c0) / (c1 - c0), 1)
        return LIVE + (1 - LIVE) * (1 - u) ** 2

    # The flame keeps flickering through the terminal hold. Its waves loop
    # every 40 frames, which divides the hold, so the loop is seamless.
    frames = list(range(f0, h1, 4)) + [h1]
    outer = anim(*[(f, [flame_shape(amp(f), f)], LINEAR) for f in frames])
    inner = anim(*[(f, [flame_shape(amp(f), f, seed=0.37, shrink=0.55)], LINEAR) for f in frames])

    # The flame forms out of the blue lamp light: it starts as wide as the
    # lamp core and so blurred it reads as the glow, then pulls upward.
    lamp = FLAME_SCALE * 2 * CORE_RX / 312.5
    # It rides the lamp down until it reaches its resting place, then stays
    # there while the assembly falls on beneath it.
    pos = [(f, [lamp_screen(f)[0], min(lamp_screen(f)[1] + CORE_RY * math.cos(fall_theta(f)), GROUND_Y)], LINEAR)
           for f in fall_frames()]
    pos += [(f, shaken(f, [CX, GROUND_Y]), LINEAR) for f in range(f1 + 4, u1, 4)] + [(u1, [CX, GROUND_Y])]
    scale = anim((f0, [lamp, lamp * 0.6], EASE_OUT), (f1, [lamp * 1.5, lamp * 1.9]),
                 (u0, [lamp * 1.5, lamp * 1.9], EASE_OUT), (u1, [FLAME_SCALE * 0.98, FLAME_SCALE * 1.12]),
                 (c0 + 20, [FLAME_SCALE, FLAME_SCALE * 1.04]), (c1, [FLAME_SCALE, FLAME_SCALE]),
                 # breathing through the hold
                 (h0, [FLAME_SCALE, FLAME_SCALE]), (hm, [FLAME_SCALE * 1.01, FLAME_SCALE * 1.03]),
                 (h1, [FLAME_SCALE, FLAME_SCALE]))

    # Figma gradient; while the flame is loose its tips fade out.
    r = GRAD_RX
    cols = [0.226, 1, 1, 1, 0.491, 0.627, 0.988, 1, 1, 0.22, 0.973, 1]
    grad = {"a": 1, "k": [dict(k, s=cols + k["s"]) for k in anim(
        (f0, [0.226, 1, 0.491, 1, 1, 0.45]), (c0, [0.226, 1, 0.491, 1, 1, 0.45]),
        (c1, [0.226, 1, 0.491, 1, 1, 1]))["k"]]}
    figma_fill = gradient(2, GRAD_C, (GRAD_C[0] + r, GRAD_C[1]), grad, count=3)
    outer_layer = shape_layer("flame", [], blur=screen_blur(scale, (f0, 12), (f1, 8), (u0, 8), (u1, 7), (c0 + 30, 3), (c1 - 10, 0)),
                              a=static(list(FLAME_BASE)), p=anim(*pos), s=scale,
                              o=anim((f0, 0), (f0 + 16, 100)))
    outer_layer["shapes"] = [squash_group([{"ty": "sh", "ks": outer}, figma_fill])]
    inner_layer = shape_layer("flame core", [], blur=screen_blur(scale, (f0, 14), (f1, 10), (u1, 12), (c1 - 20, 8)),
                              a=static(list(FLAME_BASE)), p=anim(*pos), s=scale,
                              o=anim((f0, 0), (f0 + 16, 85), (c0, 85), (c1 - 16, 0)))
    inner_layer["shapes"] = [squash_group([{"ty": "sh", "ks": inner},
                                           gradient(2, GRAD_C, (GRAD_C[0] + r, GRAD_C[1]),
                                                    [(0, WHITE), (0.5, [0.8, 1, 1]), (1, CYAN)],
                                                    [(0, 1), (0.5, 0.8), (1, 0)])])]

    # Reflection under the flame, from the same Figma frame. It sits where
    # Figma has it relative to the flame and grows in with the burst.
    rc = (536, 1364)
    refl_s = {"a": 1, "k": [dict(k, s=[k["s"][0], k["s"][0]]) for k in scale["k"]]}
    reflection = shape_layer("flame reflection", [], a=static(list(FLAME_BASE)), p=anim(*pos), s=refl_s,
                             o=anim((u0, 0, EASE_OUT), (u1, 30), (c1, 50), (h0, 50), (hm, 64), (h1, 50)))
    reflection["shapes"] = [{"ty": "gr", "it": [
        ellipse(1072, p=rc),
        gradient(2, rc, (rc[0] + 536, rc[1]), [(0, [0.239, 0.973, 1]), (0.106, [0.239, 0.973, 1]),
                                               (1, [0.239, 0.973, 1])], [(0, 1), (0.106, 1), (1, 0)]),
        {"ty": "tr", "p": static(list(rc)), "a": static(list(rc)), "s": static([100, 100 * 91 / 536]),
         "r": static(0), "o": static(100)}]}]

    light = shape_layer(
        "flame light", [ellipse(anim((b0, [60, 60]), (b1, [170, 160]), (f0, [170, 160]), (u0, [190, 280]), (u1, [460, 620])),
                                p=anim((b0, [0, -CORE_RY]), (b1, [0, -CORE_RY]), (f0, [0, -CORE_RY]), (u0, [0, -100]),
                                       (u1, [0, -240]))),
                        fill(CYAN)],
        blur=40, p=anim(*pos), o=anim((b0, 0), (b1, 30), (f0, 30), (f1, 10), (u1, 20), (c1, 12),
                                      (h0, 12), (hm, 28), (h1, 12)))
    return [light, reflection, inner_layer, outer_layer]


# ---------------------------------------------------------------------------
# Part 3: the line switches on into the logotype, like a CRT in reverse.

def logotype_layers():
    """The landed line scans down through the type and reveals it above itself,
    fading at the same rate, so it is gone when it reaches the bottom."""
    s0, s1 = T2 + P2_SCAN[0], T2 + P2_SCAN[1]
    frames = list(range(s0, s1, 4)) + [s1]

    def y_at(f):
        return TYPE_TOP + (TYPE_BOTTOM - TYPE_TOP) * (f - s0) / (s1 - s0)
    line = shape_layer(
        "scan line", [{"ty": "rc", "p": static([0, 0]), "r": static(1.5),
                       "s": anim((s0, [LINE_W, 5], LINEAR), (s1, [LINE_W, 1.5]))}, fill(WHITE)],
        p=anim(*[(f, shaken(f, [CX, y_at(f)]), LINEAR) for f in frames]),
        o=anim((s0 - 2, 0, LINEAR), (s0 + 2, 100, LINEAR), (s1, 0)))

    def band(y):
        x0, x1 = 235.5 - LINE_W / 2, 235.5 + LINE_W / 2
        y0, y1 = TYPE_TOP - TYPE_Y + 46, y - TYPE_Y + 46
        return path([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], [[0, 0]] * 4, [[0, 0]] * 4, closed=True)
    # The type comes in light grey and swells up in two slow breaths, then
    # breathes with the flame light through the terminal hold.
    h1, hm = T3 + P3, T3 + P3 // 2
    pulse = anim((s0, 65, EASE), (s0 + 34, 86, EASE), (s0 + 58, 76, EASE), (T3, 92, EASE),
                 (hm, 100, EASE), (h1, 92))
    logotype = image_layer(
        "librescoot logotype", "6", a=static([235.5, 46]), p=static([CX, TYPE_Y]), o=pulse)
    logotype["hasMask"] = True
    logotype["masksProperties"] = [{"inv": False, "mode": "a", "o": static(100), "x": static(0),
                                    "pt": anim(*[(f, band(y_at(f)), LINEAR) for f in frames])}]
    return [logotype, line]


def build(src):
    assets = {a["id"]: a for a in src["assets"] if "p" in a}
    under, over = headlight_layers()
    bottom_to_top = under + [ring_layer()] + over + flame_layers(assets) + logotype_layers()
    layers = list(reversed(bottom_to_top))
    for i, layer in enumerate(layers, 1):
        layer["ind"] = i
    used = sorted({l["refId"] for l in layers if "refId" in l})
    return {
        "v": "5.7.5", "fr": FR, "ip": 0, "op": OP, "w": W, "h": H, "nm": "librescoot boot",
        "assets": [assets[i] for i in used],
        "layers": layers,
        "markers": [
            {"cm": "exit-ring", "tm": P1, "dr": 8},
            {"cm": "hold-light", "tm": T2 + P2_HOLD[0], "dr": P2_HOLD[1] - P2_HOLD[0]},
            {"cm": "hold-final", "tm": T3, "dr": P3},
        ],
    }


def parts():
    text = T2 + P2_SCAN[0]
    return {"1-boot-to-ring": (0, T2), "2-ring-to-flame": (T2, text), "3-logotype": (text, OP)}


if __name__ == "__main__":
    if sys.argv[1] == "--parts":
        print(json.dumps(parts()))
        sys.exit(0)
    with open(sys.argv[1]) as f:
        source = json.load(f)
    with open(sys.argv[2], "w") as f:
        json.dump(build(source), f, separators=(",", ":"))

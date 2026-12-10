#!/usr/bin/env python3
"""Converts Iso Blaster's "The Null Crown" pack into the 3DO disc's data (takeme/null_crown/).

    tools/convert.py --iso <iso_blaster checkout>      (or ISO_BLASTER=<checkout>)

The engine draws a 480 x 270 full-colour frame in software; the 3DO draws cels. So everything the
engine textures at run time is drawn here once, at the 3DO's scale (two thirds):

  ui/*.img          paintings (title, story cards, stage cards) at 320 x 180, portraits at 48 x 48
  flight/spr.pak    the flight sprites, sized for each view (iso, plan, first person)
  flight/stageN.pak the stage's terrain: every tile and height it uses as one pre-drawn block per
                    view and shadow level, lava in 4 frames, the barrier curtains in 4 frames
  fight/<rig>.pak   a duellist's body parts (pivot = anchor), at 240/270 of the engine's size
  fight/*.img       the arenas' layers and the duellists' portraits at the same scale
  font.bin          the engine's 8x8 font (src/third_party/font8x8_basic.h, public domain)
  sfx/NN.raw        the engine's effects (src/sfx_synth.c via tools/sfxdump.c), 8-bit 11025 Hz
  music/*.mod       the pack's ProTracker modules, unchanged
  data/...          campaign, story, level and fight text files (with the rigs), unchanged;
                    strings.txt

Image files (.img, and every entry of a .pak) are a 16-byte header then big-endian 16-bit
pixels (0RRRRRGGGGGBBBBB, 0 = transparent, black stored as 0x0001):
    'NCI1'  u16 w (even)  u16 h  s16 ax  s16 ay  u32 0
(ax, ay) is the image's anchor: the pixel that goes on the point it is drawn at.
A .pak is  'NCP1'  u32 count  then count x (char name[24], u32 offset), then the images, each
starting on a 4-byte boundary.

The projections must match src/flight.c:
    iso:  screen x = 10 (x + y),  screen y = 5 (x - y) - 12 z      (z in world units)
    plan: screen x = 11 y,        screen y = 11 x
"""
import argparse
import math
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
OUT = PROJ / "takeme" / "null_crown"

ISO_X, ISO_Y, ISO_Z = 10, 5, 12     # see src/flight.h
PLAN = 11
ISO_SCALE = 14.5                    # pixels per world unit for sprites in the iso view (22 * 2/3)
PLAN_SCALE = 11.0
FPV_SCALE = 166.7 / 4               # first person: drawn as seen 4 units away, scaled by 4 / depth
VOID_DEPTH = 0.6                    # slab edges hang this far below 0 over the void

# Tiles: code -> (top texture, side texture); flight_render.c / level.c
TILES = {
    'f': ("floor", "wall_side"), 'd': ("floor_dark", "wall_side"), 'g': ("ground", "rock_side"),
    's': ("sand", "rock_side"), 'p': ("pad", "wall_side"), 'h': ("hazard", "wall_side"),
    'l': ("lava", "rock_side"), 'w': ("wall_top", "wall_side"), 'c': ("rock_top", "rock_side"),
    'e': ("floor", "wall_side"),
}
SHADOW_K = [1.0, 0.72, 0.518, 0.5]  # neighbour shadow products (src/flight.c: top_shadow)


def height_of(tile, h):
    if tile in "le":
        return 0.0
    return 8.0 if h >= 9 else h * 0.5


# ---- pixels ------------------------------------------------------------------------------------

def rgb15(r, g, b):
    v = ((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3)
    return v or 1


def img_bytes(im, ax=0, ay=0, opaque=False):
    """RGBA PIL image -> .img bytes; the width is padded to even with transparent pixels."""
    im = im.convert("RGBA")
    w, h = im.size
    pw = max(4, w + (w & 1))
    px = im.load()
    out = bytearray(b"NCI1" + struct.pack(">HHhhI", pw, h, ax, ay, 0))
    for y in range(h):
        for x in range(pw):
            if x >= w:
                out += b"\0\0"
                continue
            r, g, b, a = px[x, y]
            out += struct.pack(">H", rgb15(r, g, b) if (opaque or a >= 128) else 0)
    return bytes(out)


def write_pak(path, entries):
    """entries: list of (name, img_bytes)."""
    head = 8 + 28 * len(entries)
    off, table, blobs = head, b"", b""
    for name, data in entries:
        assert len(name) < 24, name
        pad = (-off) % 4
        blobs += b"\0" * pad
        off += pad
        table += name.encode().ljust(24, b"\0") + struct.pack(">I", off)
        blobs += data
        off += len(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"NCP1" + struct.pack(">I", len(entries)) + table + blobs)


def shade_rgb(c, k):
    return tuple(min(255, int(v * k + 0.5)) for v in c[:3])


# ---- the 2D art --------------------------------------------------------------------------------

def paintings(pack):
    ui = pack / "data" / "art" / "ui"
    n = 0
    for f in sorted(ui.glob("*.png")):
        im = Image.open(f).convert("RGBA")
        if f.stem.startswith("portrait_"):
            im = im.resize((48, 48), Image.LANCZOS)
        elif f.stem == "cockpit":
            continue                          # first-person cockpit: later
        else:
            im = im.resize((320, 180), Image.LANCZOS)
        (OUT / "ui").mkdir(parents=True, exist_ok=True)
        (OUT / "ui" / (f.stem + ".img")).write_bytes(img_bytes(im, opaque=not f.stem.startswith("portrait_")))
        n += 1
    return n


def fit(im, h_px):
    """Scales a sprite to h_px tall (keeping its aspect), with a hard alpha edge."""
    w = max(1, round(im.width * h_px / im.height))
    h = max(1, round(h_px))
    im = im.convert("RGBA").resize((w, h), Image.LANCZOS)
    return im


def crop_alpha(im):
    box = im.getbbox()
    return (im.crop(box), box) if box else (im, (0, 0, im.width, im.height))


def sprite_entry(name, im, anchor):
    """anchor: 'bottom' (ground objects: bottom centre) or 'centre'. Crops empty margins and keeps
    the anchor where it was in the uncropped image."""
    w, h = im.size
    full_ax, full_ay = w // 2, (h if anchor == "bottom" else h // 2)
    c, (x0, y0, _, _) = crop_alpha(im)
    return name, img_bytes(c, full_ax - x0, full_ay - y0)


# flight.c: billboard heights in world units (iso multiplies by 1.3 except the player)
SPR_SIZE = {"turret": 1.15, "fuel": 1.15, "radar": 1.5, "silo": 1.15, "missile": 1.0, "fighter": 1.15,
            "pod": 0.7, "boss": 3.4, "player": 1.5, "asteroid": 1.3}
GROUND = {"turret", "fuel", "radar", "silo", "boss"}


def flight_sprites(pack):
    spr = pack / "data" / "art" / "spr"
    ents = []
    for base, size in SPR_SIZE.items():
        for view in ("iso", "plan", "fpv"):
            if base == "asteroid":
                src = Image.open(spr / "asteroid.png")
            elif base == "player" and view == "fpv":
                src = Image.open(spr / "player_rear.png")
            else:
                src = Image.open(spr / f"{base}_{view}.png")
            if view == "plan" and base != "asteroid":
                src = src.rotate(-90, expand=True)       # nose up -> facing right
            if view == "iso":
                h = size * (1.3 if base != "player" else 1.0) * ISO_SCALE
                anchor = "bottom" if base in GROUND else "centre"
            elif view == "fpv":
                h = (0.62 if base == "player" else size) * FPV_SCALE
                anchor = "bottom" if base in GROUND else "centre"
            else:
                h = size * PLAN_SCALE
                anchor = "centre"
            ents.append(sprite_entry(f"{base}_{view[0]}", fit(src, h), anchor))
    # shots, explosions, shadow: drawn scaled by the cel engine, so kept a little larger
    for name, h in (("bullet_player", 12), ("bullet_enemy", 12)):
        ents.append(sprite_entry(name, fit(Image.open(spr / f"{name}.png"), h), "centre"))
    ex = Image.open(spr / "explosion.png").convert("RGBA")
    fw = ex.width // 8
    for k in range(8):
        fr = ex.crop((k * fw, 0, (k + 1) * fw, ex.height)).resize((32, 32), Image.LANCZOS)
        ents.append(sprite_entry(f"explode{k}", fr, "centre"))
    ents.append(iso_shadow(Image.open(spr / "shadow.png")))
    ents.append(sprite_entry("shadow_p", Image.open(spr / "shadow.png").convert("RGBA").resize((11, 11), Image.LANCZOS), "centre"))
    write_pak(OUT / "flight" / "spr.pak", ents)
    return len(ents)


def iso_shadow(src):
    """The shadow texture laid flat on the iso floor: a unit square centred on the anchor."""
    src = src.convert("RGBA").resize((32, 32), Image.LANCZOS)
    w, h = 2 * ISO_X + 2, 2 * ISO_Y + 2
    im = Image.new("RGBA", (w, h))
    sp, dp = src.load(), im.load()
    cx, cy = w / 2, h / 2
    for py in range(h):
        for px in range(w):
            # screen (dx, dy) from the centre -> world (u, v) with x -> (10, 5), y -> (10, -5)
            dx, dy = px + 0.5 - cx, py + 0.5 - cy
            u = (dx / ISO_X + dy / ISO_Y) / 2          # world x
            v = (dx / ISO_X - dy / ISO_Y) / 2          # world y
            if -0.5 <= u < 0.5 and -0.5 <= v < 0.5:
                dp[px, py] = sp[int((u + 0.5) * 32), int((0.5 - v) * 32)]
    return sprite_entry("shadow_i", im, "centre")


# ---- terrain blocks ----------------------------------------------------------------------------

def tex(pack, name, size=16):
    """A 64x64 texture reduced so that nearest sampling at ~10-20 px per tile doesn't sparkle."""
    return Image.open(pack / "data" / "art" / "tex" / f"{name}.png").convert("RGBA").resize((size, size), Image.LANCZOS)


def iso_block(top_tex, side_tex, top, top_k, lava_shift=0.0):
    """One cell as the iso view shows it: the top face at height `top` and the two faces the
    camera sees (+x and -y) down to -VOID_DEPTH. Pixels are assigned by their centres, so blocks
    tile without gaps. Anchor: the projection of the cell's (0, 0, 0) corner."""
    ztop = ISO_Z * top
    zbot = ISO_Z * -VOID_DEPTH
    x0, x1 = 0, 2 * ISO_X
    y0 = math.floor(-ISO_Y - ztop)
    y1 = math.ceil(ISO_Y - zbot)
    w, h = x1 - x0, y1 - y0
    im = Image.new("RGBA", (w, h))
    dp = im.load()
    tt, st = top_tex.load(), side_tex.load()
    T = top_tex.width
    # light: flight_render.c side_shade(): +x face 0.5, -y face 0.675
    for py in range(h):
        for px in range(w):
            sx, sy = px + 0.5 + x0, py + 0.5 + y0
            # top face: sx = 10(x + y), sy = 5(x - y) - ztop
            u = (sx / ISO_X + (sy + ztop) / ISO_Y) / 2
            v = (sx / ISO_X - (sy + ztop) / ISO_Y) / 2
            if 0 <= u < 1 and 0 <= v < 1:
                tu = int(((u + lava_shift) % 1) * T)
                c = tt[tu, int((1 - v) * T) % T]
                dp[px, py] = shade_rgb(c, top_k) + (255,)
                continue
            if sx < ISO_X:     # -y face (y = 0): x = sx/10, z from sy = 5x - 12z
                x = sx / ISO_X
                z = (ISO_Y * x - sy) / ISO_Z
                if -VOID_DEPTH <= z < top:
                    c = st[int((1 - x) * T) % T, int((top - z) * T) % T]
                    dp[px, py] = shade_rgb(c, 0.675) + (255,)
            else:              # +x face (x = 1): y = sx/10 - 1, sy = 5(1 - y) - 12z
                y = sx / ISO_X - 1
                z = (ISO_Y * (1 - y) - sy) / ISO_Z
                if 0 <= y < 1 and -VOID_DEPTH <= z < top:
                    c = st[int((1 - y) * T) % T, int((top - z) * T) % T]
                    dp[px, py] = shade_rgb(c, 0.5) + (255,)
    return im, -x0, -y0


def plan_block(top_tex, top_k, lava_shift=0.0):
    t = top_tex.resize((PLAN, PLAN), Image.LANCZOS).load()
    im = Image.new("RGBA", (PLAN, PLAN))
    dp = im.load()
    s = int(lava_shift * PLAN)
    for y in range(PLAN):
        for x in range(PLAN):
            # screen x = 11 y (world), screen y = 11 x (world): texture u along world x, v along y
            dp[x, y] = shade_rgb(t[(y + s) % PLAN, PLAN - 1 - x], top_k) + (255,)
    return im


def curtain(barrier_tex, rail_tex, h, frame):
    """A barrier cell's curtain (flight_render.c flight_draw_barriers): a vertical sheet across
    the cell at y + 0.5 from height h/2 up to the ceiling, drawn additively, plus its rail."""
    bottom, ceil = h * 0.5, 5.0
    zt, zb = ISO_Z * ceil, ISO_Z * bottom
    # the plane y = 0.5: sx = 10(x + 0.5), sy = 5(x - 0.5) - 12 z, x in [0, 1)
    x0, x1 = ISO_X // 2, ISO_X // 2 + ISO_X
    y0 = math.floor(-ISO_Y / 2 - zt)
    y1 = math.ceil(ISO_Y / 2 - zb) + 2
    im = Image.new("RGBA", (x1 - x0, y1 - y0))
    dp, bt = im.load(), barrier_tex.load()
    T = barrier_tex.width
    flick = 0.75 + 0.25 * math.sin(frame * 1.6)
    for py in range(y1 - y0):
        for px in range(x1 - x0):
            sx, sy = px + 0.5 + x0, py + 0.5 + y0
            x = sx / ISO_X - 0.5
            z = (ISO_Y * (x - 0.5) - sy) / ISO_Z
            if 0 <= x < 1 and bottom <= z < ceil:
                u = (x + frame * 0.25) % 1
                c = bt[int(u * T), int(((z - bottom) * 0.5) % 1 * T)]
                dp[px, py] = shade_rgb(c, flick) + (255,)
            elif 0 <= x < 1 and bottom - 0.12 <= z < bottom:
                dp[px, py] = (150, 160, 175, 255)        # the emitter rail
    return im, -x0, -y0


def level_blocks(path):
    """(tile, height digit) pairs a level uses."""
    text = path.read_text()
    toks = text.split("map:", 1)[1].split()
    return sorted({(t[0], t[1]) for t in toks if len(t) == 4 and t[0] != '.'})


def stage_paks(pack):
    lv = pack / "data" / "levels"
    out = []
    for f in sorted(lv.glob("stage*.lvl")):
        ents = []
        for tile, hd in level_blocks(f):
            top_name, side_name = TILES[tile]
            top = height_of(tile, int(hd))
            tt, st = tex(pack, top_name), tex(pack, side_name)
            frames = 4 if tile == 'l' else 1
            for fr in range(frames):
                shift = fr / 4.0
                for k, sk in enumerate(SHADOW_K if tile != 'l' else [1.0]):
                    top_k = 1.15 if tile == 'l' else max(0.5, (1 + 0.05 * min(top, 6)) * sk)
                    im, ax, ay = iso_block(tt, st, top, top_k, shift)
                    suffix = f"{k}" if frames == 1 else f"{k}f{fr}"
                    ents.append((f"i{tile}{hd}{suffix}", img_bytes(im, ax, ay)))
                    ents.append((f"p{tile}{hd}{suffix}", img_bytes(plan_block(tt, top_k, shift), 0, 0)))
            if tile == 'e':
                bt, rt = tex(pack, "barrier", 32), tex(pack, "metal_panel")
                for fr in range(4):
                    im, ax, ay = curtain(bt, rt, int(hd), fr)
                    ents.append((f"c{hd}f{fr}", img_bytes(im, ax, ay)))
        write_pak(OUT / "flight" / f"{f.stem}.pak", ents)
        out.append((f.stem, len(ents)))
    return out


# ---- everything else ---------------------------------------------------------------------------

# ---- the duels (fight mode) -----------------------------------------------------------------------

FIGHT_ZOOM = 240 / 270              # src/fight.c ZOOM: the engine's 270 lines fill the 3DO's 240
FP_NAMES = ["pelvis", "torso", "head", "arm_b", "fore_b", "thigh_b", "shin_b",
            "arm_f", "fore_f", "thigh_f", "shin_f", "weapon", "shield", "offhand", "tail"]
LIMBS = ["arm_b", "fore_b", "thigh_b", "shin_b", "arm_f", "fore_f", "thigh_f", "shin_f"]


def read_rig(path):
    rig = {"scale": 1.0, "joints": 1.0, "parts": {}, "sheet_w": 0, "sheet_h": 0}
    cw = ch = 64
    for line in path.read_text().splitlines():
        t = line.split("#")[0].split()
        if not t:
            continue
        if t[0] == "sheet" and len(t) >= 4:
            rig["sheet"], rig["sheet_w"], rig["sheet_h"] = t[1], int(t[2]), int(t[3])
        elif t[0] == "cell" and len(t) >= 3:
            cw, ch = int(t[1]), int(t[2])
        elif t[0] == "scale":
            rig["scale"] = float(t[1])
        elif t[0] == "joints" and len(t) >= 2:
            rig["joints"] = 0.0 if t[1] == "sharp" else (float(t[2]) if len(t) >= 3 else 1.0)
        elif t[0] == "part" and len(t) >= 8 and t[1] in FP_NAMES:
            q = {"col": int(t[2]), "row": int(t[3]), "px": float(t[4]), "py": float(t[5]),
                 "tx": float(t[6]), "ty": float(t[7]), "sc": 1, "sr": 1, "shade": 1.0, "hidden": False}
            k = 8
            while k < len(t):
                if t[k] == "span":
                    q["sc"], q["sr"] = int(t[k + 1]), int(t[k + 2]); k += 2
                elif t[k] == "aux":
                    k += 2
                elif t[k] in ("hurt", "shade"):
                    if t[k] == "shade":
                        q["shade"] = float(t[k + 1])
                    k += 1
                elif t[k] == "hidden":
                    q["hidden"] = True
                k += 1
            q["cx"], q["cy"], q["cw"], q["ch"] = q["col"] * cw, q["row"] * ch, q["sc"] * cw, q["sr"] * ch
            rig["parts"][t[1]] = q
    if not rig["sheet_w"]:
        rig["sheet_w"], rig["sheet_h"] = 4 * cw, 3 * ch
    return rig


def key_magenta(im):
    """doll.c fimg_key_magenta: magenta becomes transparent, its fringe pulled towards neutral."""
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            r, g, b, a = px[x, y]
            if r > 190 and b > 190 and g < 110:
                px[x, y] = (0, 0, 0, 0)
            elif r > 150 and b > 150 and g < 80 and a:
                m = (r + b) // 2 - g
                px[x, y] = (max(0, min(255, r - m // 2)), g, max(0, min(255, b - m // 2)), a)


def round_joints(im, rig):
    """doll.c rig_round_joints: each limb's cut ends are rounded into a disc the width of the limb,
    so two parts meeting at an elbow or a knee read as one joint at any angle."""
    if rig["joints"] <= 0:
        return
    px = im.load()
    W, H = im.size
    k = W / rig["sheet_w"]

    def at(x, y):
        return px[x, y] if 0 <= x < W and 0 <= y < H else (0, 0, 0, 0)

    def opaque(c):
        return c[3] >= 128

    def limb_width(cx, cy, nx, ny, x0, y0, x1, y1):
        w = 0
        for side in (-1, 1):
            t = 0
            while t < 64:
                x, y = math.floor(cx + side * nx * (t + 1)), math.floor(cy + side * ny * (t + 1))
                if x < x0 or y < y0 or x >= x1 or y >= y1 or not opaque(at(x, y)):
                    break
                t += 1
            w += t
        return w + 1

    def round_end(p, ex, ey, dx, dy, amount):
        x0, y0 = int(p["cx"] * k), int(p["cy"] * k)
        x1, y1 = int((p["cx"] + p["cw"]) * k), int((p["cy"] + p["ch"]) * k)
        cx, cy, nx, ny = ex * k + x0, ey * k + y0, -dy, dx
        ln = math.hypot(p["tx"] - p["px"], p["ty"] - p["py"]) * k
        if ln < 4:
            return
        inn = min(ln * 0.25, 8 * k)
        w = limb_width(cx + dx * inn, cy + dy * inn, nx, ny, x0, y0, x1, y1)
        r = 0.5 * w * amount
        if r < 1.5:
            return
        o = -(0.5 * w - 2)
        while o <= 0.5 * w - 2:
            sx, sy = cx + nx * o - dx * (r + 2), cy + ny * o - dy * (r + 2)
            t0 = -1
            for t in range(int(2 * r) + 6):
                x, y = math.floor(sx + dx * t), math.floor(sy + dy * t)
                if x < x0 or y < y0 or x >= x1 or y >= y1:
                    continue
                if opaque(px[x, y]):
                    t0 = t
                    break
            if t0 >= 0:
                ic = at(math.floor(sx + dx * (t0 + 3)), math.floor(sy + dy * (t0 + 3)))
                if opaque(ic):
                    lin = ic[0] * 3 + ic[1] * 6 + ic[2]
                    for t in range(t0, t0 + 2):
                        x, y = math.floor(sx + dx * t), math.floor(sy + dy * t)
                        if x < x0 or y < y0 or x >= x1 or y >= y1:
                            continue
                        c = px[x, y]
                        l = c[0] * 3 + c[1] * 6 + c[2]
                        if opaque(c) and l * 10 < lin * 6:
                            px[x, y] = (ic[0], ic[1], ic[2], 255)
            o += 0.5
        for y in range(math.floor(cy - r - 1), math.ceil(cy + r + 1) + 1):
            for x in range(math.floor(cx - r - 1), math.ceil(cx + r + 1) + 1):
                if x < x0 or y < y0 or x >= x1 or y >= y1:
                    continue
                d = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
                if d > r or opaque(px[x, y]):
                    continue
                c, found = None, -1
                for t in range(1, int(3 * r) + 4):
                    q = at(math.floor(x + 0.5 + dx * t), math.floor(y + 0.5 + dy * t))
                    if not opaque(q):
                        continue
                    if found < 0:
                        found = t
                    c = q
                    if t - found >= 2:
                        break
                if found < 0:
                    continue
                if d > r - 1.2:
                    c = (c[0] * 45 // 100, c[1] * 45 // 100, c[2] * 45 // 100, 255)
                px[x, y] = (c[0], c[1], c[2], 255)

    done = []
    for name in LIMBS:
        p = rig["parts"].get(name)
        if not p or p["hidden"]:
            continue
        dup = any(q["cx"] == p["cx"] and q["cy"] == p["cy"] and q["px"] == p["px"] and q["py"] == p["py"] for q in done)
        done.append(p)
        if dup:
            continue
        dx, dy = p["tx"] - p["px"], p["ty"] - p["py"]
        L = math.hypot(dx, dy)
        if L < 1:
            continue
        dx, dy = dx / L, dy / L
        round_end(p, p["px"], p["py"], dx, dy, rig["joints"])
        if name in ("arm_b", "arm_f", "thigh_b", "thigh_f"):
            round_end(p, p["tx"], p["ty"], -dx, -dy, rig["joints"])


def fighter_pak(pack, rig_rel):
    """fight/<rig>.pak: every visible part, cut from the sheet, at the 3DO's scale, with the
    rig's shade baked in; the anchor is the part's pivot (the joint it turns round)."""
    rig = read_rig(pack / "data" / rig_rel)
    sheet = Image.open(pack / "data" / rig["sheet"]).convert("RGBA")
    key_magenta(sheet)
    round_joints(sheet, rig)
    k = sheet.width / rig["sheet_w"]
    z = rig["scale"] * FIGHT_ZOOM
    entries = []
    for name in FP_NAMES:
        p = rig["parts"].get(name)
        if not p or p["hidden"]:
            continue
        cell = sheet.crop((round(p["cx"] * k), round(p["cy"] * k),
                           round((p["cx"] + p["cw"]) * k), round((p["cy"] + p["ch"]) * k)))
        w, h = max(1, round(p["cw"] * z)), max(1, round(p["ch"] * z))
        im = cell.resize((w, h), Image.LANCZOS)
        if p["shade"] != 1.0:
            px = im.load()
            for y in range(h):
                for x in range(w):
                    c = px[x, y]
                    px[x, y] = shade_rgb(c, p["shade"]) + (c[3],)
        entries.append((name, img_bytes(im, round(p["px"] * z), round(p["py"] * z))))
    write_pak(OUT / "fight" / (Path(rig_rel).stem + ".pak"), entries)
    return len(entries)


def fights(pack):
    """The duels: each fighter's parts, the arenas' layers and the portraits at the 3DO's scale."""
    n = 0
    rigs, layers, portraits = set(), set(), set()
    for f in sorted((pack / "data" / "fights").glob("*.fight")):
        for line in f.read_text().splitlines():
            t = line.split("#")[0].split()
            if len(t) >= 2 and t[0] == "rig":
                rigs.add(t[1])
            elif len(t) >= 2 and t[0] == "layer":
                layers.add(t[1])
            elif len(t) >= 2 and t[0] == "portrait":
                portraits.add(t[1])
    for r in sorted(rigs):
        n += fighter_pak(pack, r)
    (OUT / "fight").mkdir(parents=True, exist_ok=True)
    for rel in sorted(layers | portraits):
        im = Image.open(pack / "data" / rel).convert("RGBA")
        im = im.resize((round(im.width * FIGHT_ZOOM), round(im.height * FIGHT_ZOOM)), Image.LANCZOS)
        solid = im.getchannel("A").getextrema()[0] == 255
        (OUT / "fight" / (Path(rel).stem + ".img")).write_bytes(img_bytes(im, opaque=solid))
        n += 1
    return n


def font(iso):
    src = (iso / "src" / "third_party" / "font8x8_basic.h").read_text()
    rows = re.findall(r"\{\s*((?:0x[0-9A-Fa-f]{2}\s*,\s*){7}0x[0-9A-Fa-f]{2})\s*\}", src)
    glyphs = [bytes(int(v, 16) for v in r.split(",")) for r in rows]
    assert len(glyphs) >= 128, len(glyphs)
    # font8x8_basic stores each row least significant bit first (leftmost pixel = bit 0)
    (OUT / "font.bin").write_bytes(b"".join(glyphs[32:128]))


def sfx(iso):
    exe = PROJ / "build" / "sfxdump"
    exe.parent.mkdir(exist_ok=True)
    cc = shutil.which("cc") or shutil.which("gcc")
    subprocess.run([cc, "-O1", "-I", str(iso / "src"), "-o", str(exe), str(HERE / "sfxdump.c"),
                    str(iso / "src" / "sfx_synth.c"), "-lm"], check=True)
    d = OUT / "sfx"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    n = subprocess.run([str(exe), str(d)], check=True, capture_output=True, text=True).stdout.strip()
    return int(n)


def copy_text(pack):
    data = pack / "data"
    dst = OUT / "data"
    if dst.exists():
        shutil.rmtree(dst)
    for sub in ("story", "levels", "fights"):
        (dst / sub).mkdir(parents=True)
        for f in sorted((data / sub).glob("*")):
            if f.is_file():
                shutil.copy(f, dst / sub / f.name)
    (dst / "art" / "fight").mkdir(parents=True)
    for f in sorted((data / "art" / "fight").glob("*.rig")):
        shutil.copy(f, dst / "art" / "fight" / f.name)
    shutil.copy(data / "campaign.txt", dst / "campaign.txt")
    shutil.copy(pack / "strings.txt", dst / "strings.txt")
    m = OUT / "music"
    if m.exists():
        shutil.rmtree(m)
    m.mkdir()
    for f in sorted((data / "music").glob("*.mod")):
        shutil.copy(f, m / f.name)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--iso", default=os.environ.get("ISO_BLASTER"), help="Iso Blaster checkout")
    a = ap.parse_args()
    if not a.iso:
        sys.exit("give --iso <iso_blaster checkout> or set ISO_BLASTER")
    iso = Path(a.iso).expanduser().resolve()
    pack = iso / "games" / "null_crown"
    if not (pack / "game.txt").exists():
        sys.exit(f"{pack} is not the Null Crown pack")
    OUT.mkdir(parents=True, exist_ok=True)
    print("paintings", paintings(pack))
    print("flight sprites", flight_sprites(pack))
    for stem, n in stage_paks(pack):
        print(stem, n, "blocks")
    print("fight images", fights(pack))
    font(iso)
    print("effects", sfx(iso))
    copy_text(pack)
    print("done ->", OUT)


if __name__ == "__main__":
    main()

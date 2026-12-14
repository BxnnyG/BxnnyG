"""Renders the bxnnycraft world as one animated SVG: a floating island at night.

Every block face is an affine copy of a 16x16 pixel texture (orthographic
projection keeps faces parallelograms, so a <use> with a matrix is exact).
Light is baked per face: moonlight from a fixed direction, plus warm light
from torches that falls off with distance. The camera sways from side to
side; each step is its own frame and CSS shows one at a time.
"""
import base64, math, random, struct, zlib

N = 8
FRAMES, SWAY, PERIOD = 48, math.radians(38), 9.0   # frames per sweep, max yaw offset, seconds per sweep
PITCH = math.radians(30)
S = 46
W, H = 860, 620
CX, CY = W / 2, 262
C = N / 2
MOON = (-0.35, -0.55, 0.76)
TRANSPARENT = {"water", "glass"}
SPRITES = {"torch"}
EMIT = {"torch": 1.0}                      # light sources and their strength
FONT = "ui-monospace,'JetBrains Mono',Menlo,Consolas,monospace"

# ------------------------------------------------------------------ textures

def _png(px):
    raw = b"".join(b"\x00" + bytes(c for p in row for c in p) for row in px)
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))

def _hex(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))

def _noise(seed, palette, weights=None):
    r = random.Random(seed)
    cols = [_hex(c) for c in palette]
    return [[r.choices(cols, weights)[0] for _ in range(16)] for _ in range(16)]

def _ore(seed, base, spots):
    px = _noise(seed, ["#7f8287", "#8d9095", "#71747a", "#9a9da2"], [4, 4, 3, 1])
    r = random.Random(seed + 1)
    for _ in range(4):
        x, y = r.randint(1, 12), r.randint(1, 12)
        for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1), (2, 1)):
            if r.random() < .85:
                px[y + dy][x + dx] = _hex(r.choice(spots))
    return px

def _textures():
    t = {}
    t["grass_top"] = _noise(1, ["#5d9e3a", "#6aad42", "#78bb4c", "#4f8c32"], [4, 4, 2, 2])
    dirt = _noise(2, ["#8b5e3c", "#79502f", "#9a6b45", "#6b4528"], [4, 3, 2, 2])
    t["dirt"] = dirt
    side = [row[:] for row in dirt]
    r = random.Random(3)
    for x in range(16):
        for y in range(r.choice((2, 3, 3, 4, 5))):
            side[y][x] = _hex(r.choice(["#5d9e3a", "#6aad42", "#4f8c32"]))
    t["grass_side"] = side
    t["stone"] = _noise(4, ["#7f8287", "#8d9095", "#71747a", "#9a9da2"], [4, 4, 3, 1])
    t["sand"] = _noise(5, ["#e3d29a", "#d9c68a", "#ecdcaa", "#cdb97c"], [4, 3, 2, 1])
    t["water"] = _noise(6, ["#2f6fd0", "#3a7fe0", "#2a63bd", "#4a8ff0"], [4, 3, 3, 1])
    wood = [[_hex("#5c4026" if x % 5 in (0, 3) else "#6e4d2e" if x % 2 else "#7a5634") for x in range(16)] for _ in range(16)]
    t["wood_side"] = wood
    top = _noise(7, ["#a8824e", "#b58f59", "#9c7644"])
    for i in range(16):
        for j in range(16):
            d = max(abs(i - 7.5), abs(j - 7.5))
            if int(d) in (2, 5):
                top[i][j] = _hex("#8a6538")
            if d > 7:
                top[i][j] = _hex("#5c4026")
    t["wood_top"] = top
    t["leaves"] = _noise(8, ["#2f7a2a", "#3a8d33", "#245f20", "#4a9e3f", "#1c4a19"], [4, 3, 3, 1, 1])
    glass = [[(0, 0, 0, 0)] * 16 for _ in range(16)]
    for i in range(16):
        glass[0][i] = glass[15][i] = glass[i][0] = glass[i][15] = (220, 245, 255, 255)
    for x, y in ((3, 3), (4, 4), (4, 3), (11, 10), (12, 11)):
        glass[y][x] = (255, 255, 255, 220)
    t["glass"] = glass
    gold = _noise(9, ["#f5c63a", "#ffd84a", "#e0ab25", "#fff0a0"], [4, 4, 2, 1])
    for i in range(16):
        gold[0][i] = gold[15][i] = gold[i][0] = gold[i][15] = _hex("#c98f1a")
    t["gold"] = gold
    tnt = _noise(10, ["#c8382b", "#d94a3a", "#b02e22"])
    for y in range(6, 10):
        for x in range(16):
            tnt[y][x] = _hex("#e8e8e8")
    for x, y in ((3, 7), (4, 7), (5, 7), (4, 8), (7, 7), (7, 8), (8, 7), (9, 8), (9, 7), (11, 7), (12, 7), (13, 7), (12, 8)):
        tnt[y][x] = _hex("#222222")
    t["tnt_side"] = tnt
    t["tnt_top"] = _noise(11, ["#c8382b", "#d94a3a", "#b02e22"])
    t["coal_ore"] = _ore(12, None, ["#2a2a2a", "#3a3a3a"])
    t["iron_ore"] = _ore(13, None, ["#d8af93", "#c4977a"])
    t["diamond_ore"] = _ore(14, None, ["#5ee8e0", "#a8fff8", "#2fc4bd"])
    t["deep"] = _noise(15, ["#4a4b55", "#3f4049", "#555662", "#383942"], [4, 4, 2, 2])
    for k in range(7):
        r = random.Random(20 + k)
        fall = []
        for yy in range(16):
            a = int(235 * (1 - (k * 16 + yy) / (7 * 16)) ** 1.3)
            fall.append([(*_hex(r.choice(["#3a7fe0", "#5a9cf0", "#2f6fd0", "#9cc8ff"])), a) for _ in range(16)])
        t[f"fall{k}"] = fall
    return t

TEX = _textures()

def tex_for(block, normal):
    up = normal[2] == 1
    return {
        "grass": "grass_top" if up else "grass_side",
        "wood": "wood_top" if up else "wood_side",
        "tnt": "tnt_top" if up else "tnt_side",
    }.get(block, block if block in TEX else "stone")  # fall0..fall6 pass through

# ------------------------------------------------------------------ lighting

def _norm(v):
    l = math.sqrt(sum(c * c for c in v)); return tuple(c / l for c in v)
MOON = _norm(MOON)

def light_of(normal, center, lights):
    lam = max(0.0, sum(a * b for a, b in zip(normal, MOON)))
    moon = 0.38 + 0.50 * lam + (0.06 if normal[2] == 1 else 0)
    warm = 0.0
    for (lx, ly, lz), strength in lights:
        d = math.dist(center, (lx, ly, lz))
        warm += strength * max(0.0, 1 - d / 4.2) ** 1.8
    return moon, min(1.0, warm)

def lit_texture(name, moon, warm):
    """Moonlit (cool, dim) texture with warm torchlight mixed in."""
    out = []
    for row in TEX[name]:
        line = []
        for p in row:
            r, g, b = p[:3]
            a = p[3] if len(p) == 4 else 255
            r2 = r * moon * 0.78 + r * warm * 0.75 + 46 * warm
            g2 = g * moon * 0.86 + g * warm * 0.42 + 14 * warm
            b2 = b * moon * 1.12 + b * warm * 0.10
            line.append((min(255, int(r2)), min(255, int(g2)), min(255, int(b2)), a))
        out.append(line)
    return out

# ------------------------------------------------------------------ geometry

FACES = [
    ((0, 0, 1),  [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]),
    ((1, 0, 0),  [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)]),
    ((-1, 0, 0), [(0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)]),
    ((0, 1, 0),  [(1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)]),
    ((0, -1, 0), [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)]),
]

def underside(x, y):
    """The rock the island hangs from: deeper in the middle, with ores."""
    r = random.Random(x * 31 + y * 17)
    d = math.hypot(x + .5 - C, y + .5 - C)
    depth = max(1, min(8, int(round(8.2 - d * 1.75 + r.uniform(-.6, .6)))))
    col = []
    for k in range(depth):
        if k == 0:
            col.append("dirt")
        elif k >= 4:
            col.append("deep")
        else:
            col.append(r.choices(["stone", "coal_ore", "iron_ore", "diamond_ore"], [10, 2, 1.2, .5])[0])
    return col   # col[0] is z = -1, col[1] is z = -2, ...

def build(w):
    under = {(x, y): underside(x, y) for x in range(N) for y in range(N)}

    def at(x, y, z):
        if not (0 <= x < N and 0 <= y < N):
            return None
        if z < 0:
            u = under[(x, y)]
            return u[-z - 1] if -z - 1 < len(u) else None
        col = w["cols"][x][y]
        return col[z] if z < len(col) else None

    lights, sprites, faces = [], [], []
    zmin = -max(len(u) for u in under.values())
    for x in range(N):
        for y in range(N):
            for z in range(zmin, len(w["cols"][x][y])):
                b = at(x, y, z)
                if b in EMIT:
                    lights.append(((x + .5, y + .5, z + .6), EMIT[b]))
    for x in range(N):
        for y in range(N):
            for z in range(zmin, len(w["cols"][x][y])):
                b = at(x, y, z)
                if not b:
                    continue
                if b in SPRITES:
                    sprites.append((x + .5, y + .5, z, b)); continue
                for n, quad in FACES:
                    nb = at(x + n[0], y + n[1], z + n[2])
                    if nb and nb not in SPRITES and (nb not in TRANSPARENT or nb == b):
                        continue
                    pts = [(x + a, y + c, z + d) for a, c, d in quad]
                    center = tuple(sum(p[i] for p in pts) / 4 + n[i] * .5 for i in range(3))
                    moon, warm = light_of(n, center, lights)
                    faces.append((b, n, pts, round(moon, 1), round(warm * 5) / 5))
    # water at the rim spills over the edge
    for x in range(N):
        for y in range(N):
            col = w["cols"][x][y]
            if not col or col[-1] != "water":
                continue
            z0 = len(col) - 1
            for n, quad in FACES[1:]:
                if 0 <= x + n[0] < N and 0 <= y + n[1] < N:
                    continue
                for k in range(7):
                    z = z0 - 1 - k
                    pts = [(x + a + n[0] * .04, y + c + n[1] * .04, z + d) for a, c, d in quad]
                    faces.append((f"fall{k}", n, pts, 0.9, 0.0))
    return faces, sprites, lights, under

# ------------------------------------------------------------------ projection

def project(p, yaw):
    x, y, z = p[0] - C, p[1] - C, p[2]
    cs, sn = math.cos(yaw), math.sin(yaw)
    rx, ry = x * cs - y * sn, x * sn + y * cs
    return (CX + rx * S,
            CY + (ry * math.sin(PITCH) - z * math.cos(PITCH)) * S,
            ry * math.cos(PITCH) + z * math.sin(PITCH))

def facing(n, yaw):
    ny = n[0] * math.sin(yaw) + n[1] * math.cos(yaw)
    return ny * math.cos(PITCH) + n[2] * math.sin(PITCH) > 1e-6

def frame(faces, sprites, yaw, tex_ids):
    items = []
    for b, n, pts, moon, warm in faces:
        if not facing(n, yaw):
            continue
        q = [project(p, yaw) for p in pts]
        depth = sum(p[2] for p in q) / 4
        # side faces: texture top-left at the upper corner (pts[3]), u along the top edge, v downward
        if n[2] == 0:
            o, u, v = q[3], q[2], q[0]
        else:
            o, u, v = q[0], q[1], q[3]
        ux, uy, vx, vy = u[0] - o[0], u[1] - o[1], v[0] - o[0], v[1] - o[1]
        e = 0.015   # grow faces a hair so no seams show between them
        ox, oy = o[0] - (ux + vx) * e, o[1] - (uy + vy) * e
        k = 1 + 2 * e
        tid = tex_ids[(tex_for(b, n), moon, warm)]
        items.append((depth, f'<use href="#{tid}" transform="matrix({ux*k:.2f} {uy*k:.2f} {vx*k:.2f} {vy*k:.2f} {ox:.1f} {oy:.1f})"/>'))
    for x, y, z, b in sprites:
        bx, by, dep = project((x, y, z), yaw)
        tx, ty, _ = project((x, y, z + .62), yaw)
        items.append((dep + .45,
                      f'<path d="M{bx-2.5:.1f} {by:.1f}H{bx+2.5:.1f}L{tx+2.5:.1f} {ty:.1f}H{tx-2.5:.1f}Z" fill="#6b4a2b"/>'
                      f'<rect class="flame" x="{tx-4:.1f}" y="{ty-8:.1f}" width="8" height="8" fill="#ffd36b"/>'
                      f'<rect x="{tx-2:.1f}" y="{ty-5:.1f}" width="4" height="4" fill="#fff3c4"/>'))
        items.append((dep + 60, f'<circle cx="{tx:.0f}" cy="{ty:.0f}" r="110" fill="url(#halo)"/>'))
    items.sort(key=lambda t: t[0])
    return "".join(s for _, s in items)

# ------------------------------------------------------------------ scene

def sway_css():
    """Frames play 0..F-1 and back again. Frame i is shown in slot i and in
    slot 2F-2-i of one loop, so each frame gets its own keyframes."""
    slots = 2 * FRAMES - 2
    total = PERIOD * 2
    css = [f".f{{opacity:0;animation:{total}s steps(1,end) infinite}}"]
    for i in range(FRAMES):
        on = sorted({i, (slots - i) % slots})
        kf = {0.0: 0}
        for s in on:
            kf[100 * s / slots] = 1
            kf.setdefault(100 * (s + 1) / slots, 0)
        kf[100.0] = kf.get(100.0, 0) if 0 not in on else 1
        body = "".join(f"{p:.3f}%{{opacity:{v}}}" for p, v in sorted(kf.items()))
        css.append(f".k{i}{{animation-name:k{i}}}@keyframes k{i}{{{body}}}")
    return "".join(css)


def render(w, caption):
    faces, sprites, lights, under = build(w)
    tex_ids, defs = {}, []
    for b, n, pts, moon, warm in faces:
        key = (tex_for(b, n), moon, warm)
        if key not in tex_ids:
            tid = f"t{len(tex_ids)}"
            tex_ids[key] = tid
            data = base64.b64encode(_png(lit_texture(*key))).decode()
            op = ' opacity=".72"' if key[0] == "water" else ""
            defs.append(f'<image id="{tid}" width="1" height="1" preserveAspectRatio="none"{op} href="data:image/png;base64,{data}"/>')

    rnd = random.Random(5)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="bxnnycraft: a floating voxel island at night, built by visitors">',
           "<style>"
           "image{image-rendering:pixelated;image-rendering:crisp-edges}"
           + sway_css() +
           ".flame{animation:fl .4s steps(2) infinite}@keyframes fl{50%{fill:#ff9d3b}}"
           ".tw{animation:tw 3.2s ease-in-out infinite}@keyframes tw{50%{opacity:.15}}"
           ".fly{animation:fly 7s ease-in-out infinite alternate}"
           "@keyframes fly{0%{transform:translate(0,0);opacity:.2}35%{opacity:1}70%{opacity:.4}100%{transform:translate(var(--dx),var(--dy));opacity:.9}}"
           ".halo{animation:hb 2.4s ease-in-out infinite}@keyframes hb{50%{opacity:.75}}"
           "</style>",
           "<defs>"
           '<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#050816"/><stop offset=".65" stop-color="#0d1430"/><stop offset="1" stop-color="#1a1f45"/></linearGradient>'
           '<radialGradient id="halo"><stop offset="0" stop-color="#ffb04a" stop-opacity=".38"/><stop offset=".5" stop-color="#ff8a2a" stop-opacity=".1"/><stop offset="1" stop-color="#ff8a2a" stop-opacity="0"/></radialGradient>'
           '<radialGradient id="moonhalo"><stop offset="0" stop-color="#cfd8ff" stop-opacity=".22"/><stop offset="1" stop-color="#cfd8ff" stop-opacity="0"/></radialGradient>'
           '<radialGradient id="fly"><stop offset="0" stop-color="#e8ff9a"/><stop offset=".35" stop-color="#c8ff5a" stop-opacity=".6"/><stop offset="1" stop-color="#c8ff5a" stop-opacity="0"/></radialGradient>'
           '<radialGradient id="mist" cx=".5" cy="1" r=".7"><stop offset="0" stop-color="#3a4a9a" stop-opacity=".35"/><stop offset="1" stop-color="#3a4a9a" stop-opacity="0"/></radialGradient>'
           + "".join(defs) + "</defs>",
           f'<rect width="{W}" height="{H}" fill="url(#sky)"/>',
           f'<rect width="{W}" height="{H}" fill="url(#mist)"/>']
    # stars: little pixel crosses and dots
    for _ in range(70):
        x, y = rnd.randint(8, W - 8), rnd.randint(8, int(H * .7))
        s = rnd.choice((1, 1, 1, 2))
        d = f"{rnd.random()*3.2:.2f}"
        if s == 2 and rnd.random() < .4:
            out.append(f'<g class="tw" style="animation-delay:{d}s" fill="#dfe6ff"><rect x="{x-1}" y="{y-3}" width="2" height="6"/><rect x="{x-3}" y="{y-1}" width="6" height="2"/></g>')
        else:
            out.append(f'<rect class="tw" style="animation-delay:{d}s" x="{x}" y="{y}" width="{s}" height="{s}" fill="#c9d3ff"/>')
    # square pixel moon
    mx, my, ms = W - 128, 58, 44
    out.append(f'<circle cx="{mx+ms/2}" cy="{my+ms/2}" r="120" fill="url(#moonhalo)"/>')
    out.append(f'<rect x="{mx}" y="{my}" width="{ms}" height="{ms}" fill="#eef1ff"/>')
    for cx, cy, cs in ((8, 10, 8), (26, 6, 6), (22, 26, 10), (6, 30, 5), (34, 30, 4)):
        out.append(f'<rect x="{mx+cx}" y="{my+cy}" width="{cs}" height="{cs}" fill="#c9cfe8"/>')
    # the island, swaying
    for i in range(FRAMES):
        t = i / (FRAMES - 1)
        yaw = math.pi / 4 - SWAY * math.cos(math.pi * t)     # eased: slow at the ends
        out.append(f'<g class="f k{i}">{frame(faces, sprites, yaw, tex_ids)}</g>')
    # fireflies drifting around the island
    for _ in range(14):
        x, y = rnd.randint(int(CX - 260), int(CX + 260)), rnd.randint(150, 470)
        out.append(f'<circle class="fly" style="--dx:{rnd.randint(-60,60)}px;--dy:{rnd.randint(-40,40)}px;animation-delay:-{rnd.random()*7:.2f}s;animation-duration:{rnd.uniform(5,9):.1f}s" '
                   f'cx="{x}" cy="{y}" r="7" fill="url(#fly)"/>')
    out.append(f'<text x="28" y="{H-26}" font-family="{FONT}" font-size="13" letter-spacing="2" fill="#8f9bd6">{caption}</text>')
    out.append("</svg>")
    return "".join(out), under

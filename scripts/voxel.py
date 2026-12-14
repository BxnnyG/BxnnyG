"""bxnnycraft: a tiny shared voxel world that lives in a GitHub profile.

  python3 scripts/voxel.py init            fresh world
  python3 scripts/voxel.py apply           apply one move from the env (ISSUE_BODY, ISSUE_USER)
  python3 scripts/voxel.py render          write assets/world-{day,night}.svg and the README block

A move is a GitHub issue made from .github/ISSUE_TEMPLATE/voxel.yml.
Rules: place stacks a block on a column, dig takes the top one off,
tnt blows the top block off the 3x3 around it.
"""
import json, os, re, sys, random
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORLD = os.path.join(ROOT, "world", "world.json")
README = os.path.join(ROOT, "README.md")
REPO = os.environ.get("REPO", "BxnnyG/BxnnyG")
RAW = f"https://raw.githubusercontent.com/{REPO}/main"
PAGE = os.environ.get("PAGE", f"https://{REPO.split('/')[0].lower()}.github.io/{REPO.split('/')[1]}/")
N, MAXH = 8, 7

# name: (top, left, right, emoji)
BLOCKS = {
    "grass":  ("#6fbf4a", "#8a5a34", "#6e4628", "🟩"),
    "dirt":   ("#9a6a42", "#7f5634", "#664428", "🟫"),
    "stone":  ("#9aa0a6", "#7d8288", "#65696e", "⬜"),
    "sand":   ("#e8d68f", "#cfbd75", "#b5a462", "🟨"),
    "water":  ("#3b8fe8", "#2f74c0", "#255c9a", "🟦"),
    "wood":   ("#b98a52", "#6b4a2b", "#573b22", "🪵"),
    "leaves": ("#3f9a3a", "#2f7d2c", "#266523", "🌳"),
    "glass":  ("#d8f3ff", "#b6e3f5", "#9ad0e6", "🧊"),
    "gold":   ("#ffd84a", "#e0b62e", "#c39a1f", "🟧"),
    "torch":  ("#ffb347", "#6b4a2b", "#573b22", "🔥"),
    "tnt":    ("#d94a3a", "#c03a2c", "#a02f23", "🧨"),
}
PLACEABLE = [b for b in BLOCKS if b != "tnt"]

# ---------------------------------------------------------------- world

def init():
    rnd = random.Random(7)
    cols = [[[] for _ in range(N)] for _ in range(N)]
    for x in range(N):
        for y in range(N):
            h = 1 + (1 if x + y > 6 else 0) + (1 if x > 4 and y > 3 else 0)
            col = ["stone"] * max(0, h - 2) + ["dirt"] * (h > 1) + ["grass"]
            if x < 2 and y > 4:
                col = ["sand", "water"] if (x, y) != (1, 5) else ["sand"]
            cols[x][y] = col
    cols[5][1] = cols[5][1] + ["wood", "wood", "leaves"]
    cols[3][6] = cols[3][6] + ["torch"]
    return {"cols": cols, "moves": 0, "builders": {}, "log": []}

def load():
    with open(WORLD, encoding="utf-8") as f:
        return json.load(f)

def save(w):
    os.makedirs(os.path.dirname(WORLD), exist_ok=True)
    with open(WORLD, "w", encoding="utf-8") as f:
        json.dump(w, f, separators=(",", ":"))

def parse_form(body):
    """Issue forms render as '### Label\\n\\nvalue' sections."""
    out = {}
    for m in re.finditer(r"^###\s*(.+?)\s*$\n+(.+?)\s*$", body or "", re.M):
        out[m.group(1).strip().lower()] = m.group(2).strip().lower()
    return out

def apply(w, form, user):
    try:
        x, y = int(form.get("x", "")), int(form.get("y", ""))
    except ValueError:
        return False, "x and y have to be numbers from 0 to 7."
    if not (0 <= x < N and 0 <= y < N):
        return False, f"({x}, {y}) is outside the world: x and y go from 0 to {N-1}."
    action = form.get("action", "place")
    block = form.get("block", "grass").split()[0].strip("`*")
    col = w["cols"][x][y]

    if action.startswith("dig"):
        if not col:
            return False, f"Nothing left to dig at ({x}, {y})."
        gone = col.pop()
        msg = f"dug up **{gone}** at ({x}, {y})"
    elif block == "tnt":
        hit = 0
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                c = w["cols"][x + dx][y + dy] if 0 <= x + dx < N and 0 <= y + dy < N else None
                if c:
                    c.pop(); hit += 1
        msg = f"💥 blew up **{hit} blocks** around ({x}, {y})"
    elif block in PLACEABLE:
        if len(col) >= MAXH:
            return False, f"({x}, {y}) is already at the build limit of {MAXH}."
        col.append(block)
        msg = f"placed **{block}** at ({x}, {y})"
    else:
        return False, f"Unknown block `{block}`. Try one of: {', '.join(BLOCKS)}."

    w["moves"] += 1
    w["builders"][user] = w["builders"].get(user, 0) + 1
    w["log"] = ([{"user": user, "msg": msg,
                  "at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")}] + w["log"])[:5]
    return True, msg

# ---------------------------------------------------------------- render
# A turntable: the world is drawn from FRAMES camera angles with a real
# 3D projection (orthographic, fixed pitch), and CSS flips through them.

import math

FRAMES, SPIN = 72, 14.0          # frames per turn, seconds per turn
PITCH = math.radians(32)         # camera elevation
S = 50                           # pixels per block
W, HH = 820, 640
CX, CY = W / 2, 400
C = N / 2
LIGHT = (-0.45, -0.55, 0.70)     # fixed in the world, so shading turns with it
TRANSPARENT = {"water", "glass"}
SPRITES = {"torch"}

def _norm(v):
    l = math.sqrt(sum(c * c for c in v)); return tuple(c / l for c in v)
LIGHT = _norm(LIGHT)

def shade(hexc, f):
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c * f))) for c in (r, g, b))

def block_at(w, x, y, z):
    if not (0 <= x < N and 0 <= y < N) or z < 0:
        return None
    col = w["cols"][x][y]
    return col[z] if z < len(col) else None

# faces as (normal, 4 corners as offsets of the unit cube)
FACES = [
    ((0, 0, 1),  [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]),
    ((1, 0, 0),  [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)]),
    ((-1, 0, 0), [(0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)]),
    ((0, 1, 0),  [(1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)]),
    ((0, -1, 0), [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)]),
]

def exposed_faces(w):
    """Every face that could ever be seen, with its world-space data."""
    out, sprites = [], []
    for x in range(N):
        for y in range(N):
            for z, b in enumerate(w["cols"][x][y]):
                if b in SPRITES:
                    sprites.append((x + .5, y + .5, z, b)); continue
                for n, quad in FACES:
                    nb = block_at(w, x + n[0], y + n[1], z + n[2])
                    if nb and nb not in SPRITES and (nb not in TRANSPARENT or nb == b):
                        continue
                    out.append((b, n, [(x + a, y + c, z + d) for a, c, d in quad]))
    return out, sprites

def project(p, yaw):
    x, y, z = p[0] - C, p[1] - C, p[2]
    cs, sn = math.cos(yaw), math.sin(yaw)
    rx, ry = x * cs - y * sn, x * sn + y * cs
    sx = CX + rx * S
    sy = CY + (ry * math.sin(PITCH) - z * math.cos(PITCH)) * S
    depth = ry * math.cos(PITCH) + z * math.sin(PITCH)
    return sx, sy, depth

def facing(n, yaw):
    cs, sn = math.cos(yaw), math.sin(yaw)
    ny = n[0] * sn + n[1] * cs
    return ny * math.cos(PITCH) + n[2] * math.sin(PITCH) > 1e-6

def frame(w, faces, sprites, yaw, night):
    items = []
    dim = 0.5 if night else 1.0
    for b, n, quad in faces:
        if not facing(n, yaw):
            continue
        pts = [project(p, yaw) for p in quad]
        depth = sum(p[2] for p in pts) / 4
        top, side, _, _ = BLOCKS[b]
        lit = (0.55 + 0.45 * max(0, sum(a * c for a, c in zip(n, LIGHT)))) * dim
        col = shade(top if n[2] == 1 else side, lit)
        d = "M" + "L".join(f"{p[0]:.0f} {p[1]:.0f}" for p in pts) + "Z"
        op = ' fill-opacity=".7"' if b in TRANSPARENT else ""
        s = f'<path d="{d}" fill="{col}"{op}/>'
        if b == "grass" and n[2] == 0:   # green rim on the sides
            a, bb, c2, d2 = pts
            k = 0.22
            p3 = (d2[0] + (a[0] - d2[0]) * k, d2[1] + (a[1] - d2[1]) * k)
            p2 = (c2[0] + (bb[0] - c2[0]) * k, c2[1] + (bb[1] - c2[1]) * k)
            s += f'<path d="M{d2[0]:.0f} {d2[1]:.0f}L{c2[0]:.0f} {c2[1]:.0f}L{p2[0]:.0f} {p2[1]:.0f}L{p3[0]:.0f} {p3[1]:.0f}Z" fill="{shade("#5aa83a", lit)}"/>'
        if b == "tnt" and n[2] == 0:
            mx = sum(p[0] for p in pts) / 4; my = sum(p[1] for p in pts) / 4
            s += f'<text x="{mx:.0f}" y="{my+4:.0f}" font-size="11" text-anchor="middle" fill="#fff" font-family="monospace" font-weight="700">TNT</text>'
        items.append((depth, s))
        if b == "gold" and n[2] == 1 and night:
            mx = sum(p[0] for p in pts) / 4; my = sum(p[1] for p in pts) / 4
            items.append((depth + 50, f'<circle cx="{mx:.0f}" cy="{my:.0f}" r="40" fill="url(#gold)"/>'))
    for x, y, z, b in sprites:
        bx, by, dep = project((x, y, z), yaw)
        tx, ty, _ = project((x, y, z + 0.6), yaw)
        s = (f'<line x1="{bx:.0f}" y1="{by:.0f}" x2="{tx:.0f}" y2="{ty:.0f}" stroke="{shade("#7a5530", dim)}" stroke-width="6"/>'
             f'<circle class="flame" cx="{tx:.0f}" cy="{ty-3:.0f}" r="6" fill="#ffd36b"/>')
        items.append((dep + 0.4, s))
        if night:
            items.append((dep + 50, f'<circle cx="{tx:.0f}" cy="{ty:.0f}" r="95" fill="url(#torch)"/>'))
    # mark the (0,0) corner so you can find your way around
    ox, oy, od = project((0, 0, 0), yaw)
    items.append((od - 0.01, f'<text x="{ox:.0f}" y="{oy+18:.0f}" font-size="13" text-anchor="middle" fill="{"#9fb0d8" if night else "#24415a"}" font-family="monospace">0,0</text>'))
    items.sort(key=lambda t: t[0])
    return "".join(s for _, s in items)

def render(w, night):
    faces, sprites = exposed_faces(w)
    sky = ("#0b1026", "#1b2450") if night else ("#8fd3ff", "#e6f6ff")
    step = SPIN / FRAMES
    pct = 100 / FRAMES
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {HH}" width="{W}" height="{HH}" role="img" '
           f'aria-label="bxnnycraft world, turning, {"night" if night else "day"}">',
           "<style>"
           f".f{{opacity:0;animation:spin {SPIN}s steps(1,end) infinite}}"
           f"@keyframes spin{{0%{{opacity:1}}{pct:.4f}%,100%{{opacity:0}}}}"
           ".flame{animation:flick .35s steps(2) infinite}@keyframes flick{50%{fill:#ff8f2b}}"
           ".star{animation:tw 2.8s ease-in-out infinite}@keyframes tw{50%{opacity:.2}}"
           ".cloud{animation:drift 40s linear infinite}@keyframes drift{from{transform:translateX(-160px)}to{transform:translateX(900px)}}"
           "</style>",
           f'<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{sky[0]}"/><stop offset="1" stop-color="{sky[1]}"/></linearGradient>'
           '<radialGradient id="torch"><stop offset="0" stop-color="#ffb347" stop-opacity=".5"/><stop offset="1" stop-color="#ffb347" stop-opacity="0"/></radialGradient>'
           '<radialGradient id="gold"><stop offset="0" stop-color="#ffe066" stop-opacity=".45"/><stop offset="1" stop-color="#ffe066" stop-opacity="0"/></radialGradient></defs>',
           f'<rect width="{W}" height="{HH}" rx="14" fill="url(#sky)"/>']
    rnd = random.Random(3)
    if night:
        out.append(f'<circle cx="{W-80}" cy="70" r="26" fill="#f4f1d0"/><circle cx="{W-69}" cy="63" r="23" fill="{sky[0]}"/>')
        for _ in range(55):
            out.append(f'<circle class="star" style="animation-delay:{rnd.random()*3:.2f}s" cx="{rnd.randint(10, W-10)}" '
                       f'cy="{rnd.randint(10, 200)}" r="{rnd.choice((0.8, 1.2, 1.7))}" fill="#fff"/>')
    else:
        out.append(f'<circle cx="{W-80}" cy="70" r="28" fill="#fff3a6"/>')
        for i, (cx, cy) in enumerate(((40, 60), (260, 120), (480, 50))):
            out.append(f'<g class="cloud" style="animation-delay:-{i*13}s" fill="#fff" opacity=".9">'
                       f'<rect x="{cx}" y="{cy}" width="90" height="18"/><rect x="{cx+18}" y="{cy-13}" width="46" height="15"/></g>')
    # soft shadow under the island
    out.append(f'<ellipse cx="{CX}" cy="{CY + C*S*math.sin(PITCH)*1.45:.0f}" rx="{C*S*1.45:.0f}" ry="{C*S*0.42:.0f}" fill="#000" opacity=".18"/>')
    for i in range(FRAMES):
        yaw = 2 * math.pi * i / FRAMES + math.pi / 4
        out.append(f'<g class="f" style="animation-delay:{i*step - SPIN:.3f}s">{frame(w, faces, sprites, yaw, night)}</g>')
    out.append(f'<text x="22" y="{HH-20}" font-size="14" fill="{"#c8d3f5" if night else "#24415a"}" font-family="monospace">'
               f'bxnnycraft · {w["moves"]} moves · {len(w["builders"])} builders</text>')
    out.append("</svg>")
    return "".join(out)

def readme_block(w):
    def link(x, y, emoji):
        return f"[{emoji}](https://github.com/{REPO}/issues/new?template=voxel.yml&title=voxel+{x}%2C{y}&x={x}&y={y})"
    head = "| y \\ x | " + " | ".join(str(x) for x in range(N)) + " |"
    rows = [head, "|:-:|" + ":-:|" * N]
    for y in range(N):
        cells = []
        for x in range(N):
            col = w["cols"][x][y]
            cells.append(link(x, y, BLOCKS[col[-1]][3] if col else "⬛") + (f"<sub>{len(col)}</sub>" if col else ""))
        rows.append(f"| **{y}** | " + " | ".join(cells) + " |")
    log = "\n".join(f"- `{e['at']}` @{e['user']} {e['msg']}" for e in w["log"]) or "- nobody yet. be the first!"
    top = sorted(w["builders"].items(), key=lambda kv: -kv[1])[:5]
    lead = " · ".join(f"**@{u}** {n}" for u, n in top) or "—"
    ver = f'{w["moves"]}-{datetime.now(timezone.utc):%Y%m%d%H%M%S}'
    return ("<!--VOXEL:START-->\n"
            f'<a href="{PAGE}"><picture>\n'
            f'  <source media="(prefers-color-scheme: dark)" srcset="{RAW}/assets/world-night.svg?v={ver}">\n'
            f'  <img alt="bxnnycraft: a voxel world built by visitors" src="{RAW}/assets/world-day.svg?v={ver}" width="100%">\n'
            "</picture></a>\n\n"
            f"<p align=\"center\"><a href=\"{PAGE}\"><b>🎮 Open in 3D</b></a>: drag to turn, click a column to build</p>\n\n"

            "<details>\n<summary><b>🧱 Place a block</b> (click a tile, pick a block, submit)</summary>\n<br>\n\n"
            + "\n".join(rows) +
            "\n\n<sub>Emoji = top block, small number = height. 🧨 TNT clears the top of the 3×3 around it. "
            "Switch GitHub to dark mode and it's night: torches and gold glow.</sub>\n\n</details>\n\n"
            f"**Last moves**\n{log}\n\n**Top builders** {lead}\n"
            "<!--VOXEL:END-->")

def write_all(w):
    os.makedirs(os.path.join(ROOT, "assets"), exist_ok=True)
    for night, name in ((False, "world-day.svg"), (True, "world-night.svg")):
        with open(os.path.join(ROOT, "assets", name), "w", encoding="utf-8") as f:
            f.write(render(w, night))
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    with open(os.path.join(ROOT, "docs", "world.json"), "w", encoding="utf-8") as f:
        json.dump({"cols": w["cols"], "moves": w["moves"], "repo": REPO}, f, separators=(",", ":"))
    with open(README, encoding="utf-8") as f:
        text = f.read()
    text = re.sub(r"<!--VOXEL:START-->.*?<!--VOXEL:END-->", lambda _: readme_block(w), text, flags=re.S)
    with open(README, "w", encoding="utf-8") as f:
        f.write(text)

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "render"
    if cmd == "init":
        w = init(); save(w); write_all(w)
    elif cmd == "apply":
        w = load()
        ok, msg = apply(w, parse_form(os.environ.get("ISSUE_BODY", "")), os.environ.get("ISSUE_USER", "someone"))
        if ok:
            save(w); write_all(w)
        # tell the workflow what happened
        with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as f:
            f.write(f"ok={'true' if ok else 'false'}\nmsg={msg}\n")
        print(("OK " if ok else "NO ") + msg)
    else:
        write_all(load())

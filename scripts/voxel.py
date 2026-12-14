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

A, H = 26, 26            # half tile width, cube height
OX, OY = 8 * A + 40, MAXH * H + 40  # origin of tile (0,0) top corner

def iso(x, y, z):
    return OX + (x - y) * A, OY + (x + y) * A / 2 - z * H

def shade(hexc, f):
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c * f))) for c in (r, g, b))

def cube(x, y, z, name, night):
    top, left, right, _ = BLOCKS[name]
    f = 0.55 if night else 1.0
    px, py = iso(x, y, z + 1)           # top corner of the top face
    T = f"{px},{py} {px+A},{py+A/2} {px},{py+A} {px-A},{py+A/2}"
    L = f"{px-A},{py+A/2} {px},{py+A} {px},{py+A+H} {px-A},{py+A/2+H}"
    R = f"{px+A},{py+A/2} {px},{py+A} {px},{py+A+H} {px+A},{py+A/2+H}"
    if name == "torch":   # a stick standing on the block below, not a cube
        bx, by = px, py + A + A / 2 - 6
        s = f'<rect x="{bx-3}" y="{by-20}" width="6" height="20" fill="{shade("#7a5530", f)}"/><circle class="flame" cx="{bx}" cy="{by-23}" r="5" fill="#ffd36b"/>'
        if night:
            s += f'<circle class="glow" cx="{bx}" cy="{by-10}" r="80" fill="url(#torch)"/>'
        return s
    op = ' fill-opacity=".72"' if name in ("water", "glass") else ""
    cls = ' class="water"' if name == "water" else ""
    s = (f'<g{cls}><polygon points="{L}" fill="{shade(left, f)}"{op}/>'
         f'<polygon points="{R}" fill="{shade(right, f)}"{op}/>'
         f'<polygon points="{T}" fill="{shade(top, f)}"{op}/></g>')
    if name == "grass":   # grass overhang on the sides
        s += (f'<polygon points="{px-A},{py+A/2} {px},{py+A} {px},{py+A+5} {px-A},{py+A/2+5}" fill="{shade("#5aa83a", f)}"/>'
              f'<polygon points="{px+A},{py+A/2} {px},{py+A} {px},{py+A+5} {px+A},{py+A/2+5}" fill="{shade("#4e9532", f)}"/>')
    if name == "tnt":
        s += f'<text x="{px}" y="{py+A+H*0.7}" font-size="9" text-anchor="middle" fill="#fff" font-family="monospace" font-weight="700">TNT</text>'
    if name == "gold" and not night:
        s += f'<polygon class="shine" points="{px-6},{py+A/2} {px},{py+A/2-3} {px+6},{py+A/2} {px},{py+A/2+3}" fill="#fff8d0"/>'
    if name == "gold" and night:
        s += f'<circle class="glow" cx="{px}" cy="{py+A/2}" r="34" fill="url(#gold)"/>'
    return s

def render(w, night):
    W, Hh = 2 * OX, OY + N * A + 40
    sky = ("#0b1026", "#1b2450") if night else ("#8fd3ff", "#e6f6ff")
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {Hh}" width="{W}" height="{Hh}" role="img" '
           f'aria-label="bxnnycraft world, {"night" if night else "day"}">',
           "<style>"
           ".water{animation:wave 3s ease-in-out infinite}@keyframes wave{50%{opacity:.75}}"
           ".flame{animation:flick .35s steps(2) infinite}@keyframes flick{50%{fill:#ff8f2b}}"
           ".glow{animation:glow 2.2s ease-in-out infinite}@keyframes glow{50%{opacity:.6}}"
           ".star{animation:tw 2.8s ease-in-out infinite}@keyframes tw{50%{opacity:.2}}"
           ".cloud{animation:drift 40s linear infinite}@keyframes drift{from{transform:translateX(-140px)}to{transform:translateX(560px)}}"
           ".shine{animation:sh 2.5s ease-in-out infinite}@keyframes sh{0%,70%,100%{opacity:0}80%{opacity:1}}"
           "</style>",
           f'<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{sky[0]}"/><stop offset="1" stop-color="{sky[1]}"/></linearGradient>'
           '<radialGradient id="torch"><stop offset="0" stop-color="#ffb347" stop-opacity=".55"/><stop offset="1" stop-color="#ffb347" stop-opacity="0"/></radialGradient>'
           '<radialGradient id="gold"><stop offset="0" stop-color="#ffe066" stop-opacity=".45"/><stop offset="1" stop-color="#ffe066" stop-opacity="0"/></radialGradient></defs>',
           f'<rect width="{W}" height="{Hh}" rx="14" fill="url(#sky)"/>']
    rnd = random.Random(3)
    if night:
        out.append(f'<circle cx="{W-70}" cy="55" r="20" fill="#f4f1d0"/><circle cx="{W-62}" cy="50" r="18" fill="{sky[0]}"/>')
        for i in range(40):
            out.append(f'<circle class="star" style="animation-delay:{rnd.random()*3:.2f}s" cx="{rnd.randint(10, W-10)}" '
                       f'cy="{rnd.randint(10, 140)}" r="{rnd.choice((0.8, 1.2, 1.6))}" fill="#fff"/>')
    else:
        out.append(f'<circle cx="{W-70}" cy="55" r="22" fill="#fff3a6"/>')
        for i, (cx, cy) in enumerate(((40, 50), (220, 90), (380, 40))):
            out.append(f'<g class="cloud" style="animation-delay:-{i*13}s" fill="#fff" opacity=".9">'
                       f'<rect x="{cx}" y="{cy}" width="70" height="14"/><rect x="{cx+14}" y="{cy-10}" width="36" height="12"/></g>')

    cells = sorted(((x, y) for x in range(N) for y in range(N)), key=lambda p: (p[0] + p[1], p[0]))
    for x, y in cells:
        for z, b in enumerate(w["cols"][x][y]):
            out.append(cube(x, y, z, b, night))
    # coordinates along the near edges
    for i in range(N):
        tx, ty = iso(i + 0.5, N, 0); out.append(f'<text x="{tx-14}" y="{ty+16}" font-size="11" fill="{"#9fb0d8" if night else "#3b5770"}" font-family="monospace">x{i}</text>')
        tx, ty = iso(N, i + 0.5, 0); out.append(f'<text x="{tx+6}" y="{ty+16}" font-size="11" fill="{"#9fb0d8" if night else "#3b5770"}" font-family="monospace">y{i}</text>')
    out.append(f'<text x="18" y="{Hh-16}" font-size="12" fill="{"#c8d3f5" if night else "#24415a"}" font-family="monospace">'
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
    return ("<!--VOXEL:START-->\n"
            "<picture>\n"
            f'  <source media="(prefers-color-scheme: dark)" srcset="assets/world-night.svg">\n'
            f'  <img alt="bxnnycraft: a voxel world built by visitors" src="assets/world-day.svg" width="100%">\n'
            "</picture>\n\n"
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

"""bxnnycraft: a tiny shared voxel world that lives in a GitHub profile.

  python3 scripts/voxel.py init            fresh world
  python3 scripts/voxel.py apply           apply one move from the env (ISSUE_BODY, ISSUE_USER)
  python3 scripts/voxel.py render          write assets/world.svg, docs/world.json and the README block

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
    """A hilly island: a rise in the back corner, a pond with a beach in front,
    a stone outcrop and one tree."""
    cols = [[[] for _ in range(N)] for _ in range(N)]
    for x in range(N):
        for y in range(N):
            h = 1 + int(max(0, 2.6 - 0.55 * ((x - 6) ** 2 + (y - 1.5) ** 2) ** .5))  # hill around (6, 1)
            h += 1 if (x, y) in {(2, 1), (3, 1), (2, 2)} else 0
            col = ["stone"] * max(0, h - 2) + ["dirt"] * (h > 1) + ["grass"]
            cols[x][y] = col
    for x, y in ((0, 5), (1, 5), (0, 6), (1, 6), (2, 6), (0, 7), (1, 7)):
        cols[x][y] = ["water"]
    for x, y in ((2, 5), (3, 6), (2, 7), (3, 7), (0, 4), (1, 4)):
        cols[x][y] = ["sand"]
    cols[7][3] = ["stone", "stone", "stone"]
    cols[7][4] = ["stone", "stone"]
    cols[2][2] = cols[2][2] + ["wood", "wood", "leaves"]
    cols[4][5] = cols[4][5] + ["torch"]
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

# ---------------------------------------------------------------- output

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as R

def readme_block(w):
    def link(x, y, emoji):
        return f"[{emoji}](https://github.com/{REPO}/issues/new?template=voxel.yml&title=voxel+{x}%2C{y}&x={x}&y={y})"
    rows = ["| | " + " | ".join(f"x{x}" for x in range(N)) + " |", "|:-:|" + ":-:|" * N]
    for y in range(N):
        cells = []
        for x in range(N):
            col = w["cols"][x][y]
            cells.append(link(x, y, BLOCKS[col[-1]][3] if col else "⬛"))
        rows.append(f"| y{y} | " + " | ".join(cells) + " |")
    ver = f'{w["moves"]}-{datetime.now(timezone.utc):%Y%m%d%H%M%S}'
    last = w["log"][0] if w["log"] else None
    last_txt = (f' · last: <a href="https://github.com/{last["user"]}">@{last["user"]}</a> {last["msg"].replace("**", "")}'
                if last else " · nobody has built yet")
    top = sorted(w["builders"].items(), key=lambda kv: -kv[1])[:5]
    lead = " · ".join(f"@{u} ({n})" for u, n in top) or "nobody yet"
    legend = " ".join(f"{BLOCKS[b][3]} {b}" for b in BLOCKS)
    return ("<!--VOXEL:START-->\n"
            f'<a href="{PAGE}"><img src="{RAW}/assets/world.svg?v={ver}" width="100%" alt="bxnnycraft: a floating voxel island anyone can build on"></a>\n\n'
            f'<p align="center"><sub><b>B X N N Y C R A F T</b> · an island anyone can build on · '
            f'<a href="{PAGE}"><b>walk around in 3D ↗</b></a>{last_txt}</sub></p>\n\n'
            "<details>\n<summary><sub><b>place a block</b>: pick a tile, choose a block, submit the issue</sub></summary>\n<br>\n\n"
            + "\n".join(rows) +
            f"\n\n<sub>{legend}<br>🧨 TNT clears the top of the 3×3 around it. Top builders: {lead}</sub>\n\n</details>\n"
            "<!--VOXEL:END-->")

def write_all(w):
    os.makedirs(os.path.join(ROOT, "assets"), exist_ok=True)
    svg, under = R.render(w, f"{w['moves']} MOVES · {len(w['builders'])} BUILDERS")
    with open(os.path.join(ROOT, "assets", "world.svg"), "w", encoding="utf-8") as f:
        f.write(svg)
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    with open(os.path.join(ROOT, "docs", "world.json"), "w", encoding="utf-8") as f:
        json.dump({"cols": w["cols"], "under": [[under[(x, y)] for y in range(N)] for x in range(N)],
                   "moves": w["moves"], "repo": REPO, "log": w["log"]}, f, separators=(",", ":"))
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

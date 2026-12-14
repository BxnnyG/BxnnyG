"""Rewrite the block between the ACTIVITY markers in README.md with the
public repos that were pushed to most recently."""
import json, os, re, subprocess
from datetime import datetime, timezone

owner = os.environ["OWNER"]
repos = json.loads(subprocess.check_output(
    ["gh", "api", f"users/{owner}/repos?sort=pushed&per_page=20"]))
repos = [r for r in repos if not r["fork"] and r["name"] != owner][:5]

def ago(ts):
    d = datetime.now(timezone.utc) - datetime.fromisoformat(ts.replace("Z", "+00:00"))
    s = d.total_seconds()
    for unit, n in (("d", 86400), ("h", 3600), ("min", 60)):
        if s >= n:
            return f"{int(s // n)} {unit} ago"
    return "just now"

lines = [f"- `{ago(r['pushed_at']):>9}` · **[{r['name']}]({r['html_url']})**"
         + (f" — {r['description']}" if r["description"] else "") for r in repos]
block = "<!--ACTIVITY:START-->\n" + "\n".join(lines) + "\n<!--ACTIVITY:END-->"

readme = open("README.md", encoding="utf-8").read()
new = re.sub(r"<!--ACTIVITY:START-->.*?<!--ACTIVITY:END-->", block, readme, flags=re.S)
open("README.md", "w", encoding="utf-8").write(new)
print(block)

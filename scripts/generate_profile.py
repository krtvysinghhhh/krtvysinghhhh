#!/usr/bin/env python3
from html import escape
import json
import os
import sys
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

OWNER = "krtvysinghhhh"
REPOS = ["Mars", "Fleon", "Hawk", "Esprit"]
ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets" / "generated"
README = ROOT / "README.md"

PALETTES = {
    "dark": ("#fff1de", "#c2b9ba", ["#242932", "#844958", "#ce7164", "#f69b71", "#ffce8b"]),
    "light": ("#322530", "#63535a", ["#eee9e7", "#ffc78c", "#eb8863", "#be5450", "#783751"]),
}
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif"


def gh_request(url, token=None, method="GET", data=None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-generator",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def fetch_contributions(token):
    # rolling 12 months
    to = datetime.now(timezone.utc)
    frm = to - timedelta(days=365)
    query = """
    query($login:String!, $from:DateTime!, $to:DateTime!) {
      user(login:$login) {
        contributionsCollection(from:$from, to:$to) {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays { date contributionCount weekday }
            }
          }
        }
      }
    }
    """
    payload = {"query": query, "variables": {"login": OWNER, "from": frm.isoformat(), "to": to.isoformat()}}
    res = gh_request("https://api.github.com/graphql", token=token, method="POST", data=payload)
    if "errors" in res:
        raise RuntimeError(res["errors"])
    cal = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    return cal


def fetch_languages(token):
    agg = {}
    per = {}
    for repo in REPOS:
        data = gh_request(f"https://api.github.com/repos/{OWNER}/{repo}/languages", token=token)
        per[repo] = data
        for k, v in data.items():
            agg[k] = agg.get(k, 0) + int(v)
    return agg, per


def level_for(count):
    if count <= 0: return 0
    if count == 1: return 1
    if count <= 3: return 2
    if count <= 6: return 3
    return 4


def nameplate(theme):
    ink, _, colors = PALETTES[theme]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="336" height="60" viewBox="0 0 336 60" role="img" aria-label="Kartavya Singh">
  <defs>
    <linearGradient id="sun" x2="0" y2="1">
      <stop stop-color="{colors[4]}"/>
      <stop offset="1" stop-color="{colors[2]}"/>
    </linearGradient>
  </defs>
  <path d="M3 32a19 19 0 0 1 38 0Z" fill="url(#sun)"/>
  <path d="M1 36h42m-35 5h28m-21 5h14" stroke="{colors[2]}" stroke-width="2" stroke-linecap="round"/>
  <text x="58" y="42" fill="{ink}" font-family="Georgia, 'Times New Roman', serif" font-size="39" letter-spacing="-1">Kartavya <tspan font-style="italic">Singh</tspan></text>
</svg>"""


def chart(height, title, theme):
    ink, muted, levels = PALETTES[theme]
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="756" height="{height}" '
        f'viewBox="0 0 756 {height}" role="img" aria-label="{title}" '
        f'font-family="{FONT}" font-size="14" fill="{muted}">',
        f'<text x="1" y="20" fill="{ink}" font-weight="600">{title}</text>',
    ]


def render_activity(cal, theme):
    colors = PALETTES[theme][2]
    parts = chart(168, "Contributions over the past year", theme)
    active = 0
    last_month, last_label = None, -3
    for i, week in enumerate(cal["weeks"][-53:]):
        x = 8 + i * 14
        for day in week["contributionDays"]:
            date = datetime.strptime(day["date"], "%Y-%m-%d")
            if date.month != last_month:
                last_month = date.month
                if i - last_label >= 3 and i < 52 and (i or date.day <= 14):
                    parts.append(f'<text x="{x-5}" y="51" font-size="12">{date:%b}</text>')
                    last_label = i
            count = day["contributionCount"]
            active += count > 0
            y = 68 + day["weekday"] * 14
            parts.append(f'<circle cx="{x}" cy="{y}" r="5" fill="{colors[level_for(count)]}">'
                         f'<title>{date:%Y-%m-%d}: {count} contributions</title></circle>')
    total = cal["totalContributions"]
    parts.append(f'<text x="751" y="20" text-anchor="end">{total:,} contributions · {active} active days</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def render_languages(agg, theme):
    parts = chart(100, "Languages across the four projects", theme)
    colors = PALETTES[theme][2][1:][::-1]
    ranked = sorted(agg.items(), key=lambda pair: (-pair[1], pair[0]))
    items = ranked[:3]
    if len(ranked) > 3:
        items.append(("Other", sum(value for _, value in ranked[3:])))
    total = sum(agg.values()) or 1
    offset = 0
    for index, (name, value) in enumerate(items):
        width = 750 * value / total
        color = colors[index]
        label = f"{escape(name)} {value / total:.1%}"
        parts.append(f'<rect x="{3+offset:.2f}" y="39" width="{width:.2f}" height="10" fill="{color}">'
                     f'<title>{label} ({value} bytes)</title></rect>')
        offset += width
        x = 8 + index * 189
        parts.append(f'<circle cx="{x}" cy="74" r="5" fill="{color}"/>')
        parts.append(f'<text x="{x+13}" y="79">{label}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def fmt_bytes_per_project(per):
    lines = []
    for repo in REPOS:
        data = per.get(repo, {})
        total = sum(data.values()) or 1
        items = sorted(data.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        if not items:
            lines.append(f"- **{repo}**: no language data")
            continue
        parts = [f"{name} {val*100/total:.0f}%" for name, val in items]
        lines.append(f"- **{repo}**: " + ", ".join(parts))
    return "\n".join(lines)


def picture(name, alt):
    return f"""<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/generated/{name}-dark.svg">
  <img alt="{alt}" src="assets/generated/{name}-light.svg">
</picture>"""


def build_readme(per, updated_at):
    return f"""{picture("name", "Kartavya Singh")}

I build AI infrastructure, programming tools and native apps for Apple platforms.

### Selected work

**[Mars](https://github.com/{OWNER}/Mars)** &ensp; A native AI workspace for macOS built with Rust and Swift.

**[Fleon](https://github.com/{OWNER}/Fleon)** &ensp; A programming language and its compiler toolchain.

**[Hawk](https://github.com/{OWNER}/Hawk)** &ensp; A music player for iPhone and iPad with local playback and streaming.

**[Esprit](https://github.com/{OWNER}/Esprit)** &ensp; A local-first developer workspace written in Rust.

<details>
<summary>Activity and languages</summary>

{picture("activity", "GitHub contributions over the past year")}

{picture("languages", "Share of code by language across Mars, Fleon, Hawk and Esprit")}

#### Top languages by project

{fmt_bytes_per_project(per)}

<sub>Based on GitHub language byte counts · Updated {updated_at:%d %b %Y} UTC</sub>

</details>
"""


def main():
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        # try gh auth token
        try:
            import subprocess
            r = subprocess.run(["gh","auth","token"], capture_output=True, text=True, timeout=10)
            if r.returncode == 0:
                token = r.stdout.strip()
        except Exception:
            token = None
    if not token:
        print("No token available", file=sys.stderr)
        sys.exit(2)

    ASSETS.mkdir(parents=True, exist_ok=True)

    # fetch
    try:
        cal = fetch_contributions(token)
        agg, per = fetch_languages(token)
    except Exception as e:
        print(f"Fetch failed: {e}", file=sys.stderr)
        # preserve last valid generated assets
        if (ASSETS / "activity-dark.svg").exists():
            print("Preserving existing generated assets.", file=sys.stderr)
            sys.exit(0)
        raise

    now = datetime.now(timezone.utc)
    for theme in PALETTES:
        (ASSETS / f"name-{theme}.svg").write_text(nameplate(theme))
        (ASSETS / f"activity-{theme}.svg").write_text(render_activity(cal, theme))
        (ASSETS / f"languages-{theme}.svg").write_text(render_languages(agg, theme))

    README.write_text(build_readme(per, now))
    print("generated")


if __name__ == "__main__":
    main()

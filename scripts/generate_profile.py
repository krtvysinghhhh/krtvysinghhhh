#!/usr/bin/env python3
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

# restrained palette by activity level (0..4)
PALETTES = {
    "dark": {
        "bg": "#0f1115",
        "text": "#d7d3cd",
        "muted": "#8a8680",
        "empty": "#1f242b",
        "levels": ["#1f242b", "#3a4a43", "#5a7467", "#7ea08d", "#a8cbb7"],
        "border": "#2a2f36",
    },
    "light": {
        "bg": "#fbfaf7",
        "text": "#1f2328",
        "muted": "#6a6864",
        "empty": "#e8e5df",
        "levels": ["#e8e5df", "#cfdad3", "#a9bfb2", "#7f9f8f", "#5f8272"],
        "border": "#dddad4",
    },
}

LANG_COLORS = {
    "Rust": "#dea584",
    "Swift": "#F05138",
    "Python": "#3572A5",
    "Shell": "#89e051",
    "C": "#555555",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "Ruby": "#701516",
    "PowerShell": "#012456",
    "Makefile": "#427819",
    "Just": "#384d54",
    "Batchfile": "#C1F12E",
    "HTML": "#e34c26",
    "CSS": "#663399",
    "Objective-C": "#438eff",
}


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


def fetch_repo_meta(token):
    meta = []
    for repo in REPOS:
        r = gh_request(f"https://api.github.com/repos/{OWNER}/{repo}", token=token)
        # latest commit
        try:
            commits = gh_request(f"https://api.github.com/repos/{OWNER}/{repo}/commits?per_page=1", token=token)
            latest = commits[0] if commits else {}
            sha = latest.get("sha", "")[:7]
            msg = ((latest.get("commit", {}).get("message", "")).splitlines() or [""])[0]
            date = latest.get("commit", {}).get("committer", {}).get("date", "")[:10]
        except Exception:
            sha, msg, date = "", "", ""
        # release
        try:
            rel = gh_request(f"https://api.github.com/repos/{OWNER}/{repo}/releases?per_page=1", token=token)
            release = rel[0].get("tag_name") if rel else ""
        except Exception:
            release = ""
        # CI status (latest default-branch workflow run) - best effort
        ci = ""
        try:
            runs = gh_request(f"https://api.github.com/repos/{OWNER}/{repo}/actions/runs?per_page=1", token=token)
            items = runs.get("workflow_runs", [])
            if items:
                c = items[0].get("conclusion") or items[0].get("status") or ""
                ci = c
        except Exception:
            ci = ""
        meta.append({
            "name": repo,
            "description": r.get("description") or "",
            "html_url": r.get("html_url"),
            "pushed_at": (r.get("pushed_at") or "")[:10],
            "language": r.get("language") or "",
            "topics": [t for t in (r.get("topics") or [])],
            "homepage": r.get("homepage") or "",
            "release": release,
            "ci": ci,
            "latest_sha": sha,
            "latest_date": date,
            "latest_msg": msg,
        })
    return meta


def level_for(count):
    if count <= 0: return 0
    if count == 1: return 1
    if count <= 3: return 2
    if count <= 6: return 3
    return 4


def render_activity(cal, theme):
    p = PALETTES[theme]
    weeks = cal["weeks"]
    # trim/pad to last 53 weeks
    weeks = weeks[-53:]
    cols = len(weeks)
    rows = 7
    dot = 10
    gap = 4
    left = 44
    top = 36
    w = left + cols * (dot + gap) + 16
    h = top + rows * (dot + gap) + 40

    # month labels
    month_labels = []
    last_month = None
    for i, week in enumerate(weeks):
        # use first day of week
        days = week.get("contributionDays", [])
        if not days:
            continue
        d = datetime.strptime(days[0]["date"], "%Y-%m-%d")
        m = d.strftime("%b")
        if m != last_month:
            month_labels.append((i, m))
            last_month = m

    total = cal.get("totalContributions", 0)
    # active days
    active = 0
    for week in weeks:
        for day in week.get("contributionDays", []):
            if day.get("contributionCount", 0) > 0:
                active += 1

    parts = []
    parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Contribution activity">')
    parts.append(f'<rect width="{w}" height="{h}" fill="{p["bg"]}" rx="10"/>')
    parts.append(f'<text x="{left}" y="20" font-size="12" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" fill="{p["muted"]}">Contributions (last 12 months)</text>')

    # weekday labels
    for idx, label in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        y = top + idx * (dot + gap) + dot - 1
        parts.append(f'<text x="10" y="{y}" font-size="10" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" fill="{p["muted"]}">{label}</text>')

    # month labels
    for i, m in month_labels:
        x = left + i * (dot + gap)
        parts.append(f'<text x="{x}" y="{top-8}" font-size="10" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" fill="{p["muted"]}">{m}</text>')

    # dots
    for i, week in enumerate(weeks):
        for day in week.get("contributionDays", []):
            wd = int(day.get("weekday", 0))
            cnt = int(day.get("contributionCount", 0))
            lvl = level_for(cnt)
            cx = left + i * (dot + gap) + dot/2
            cy = top + wd * (dot + gap) + dot/2
            color = p["levels"][lvl]
            # circle
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{dot/2:.1f}" fill="{color}"><title>{day.get("date")}: {cnt} contributions</title></circle>')

    # footer
    fy = top + rows * (dot + gap) + 22
    parts.append(f'<text x="{left}" y="{fy}" font-size="11" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" fill="{p["muted"]}">{total} contributions · {active} active days</text>')

    # legend
    lx = w - 170
    parts.append(f'<text x="{lx}" y="{fy}" font-size="10" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" fill="{p["muted"]}">Less</text>')
    for j in range(5):
        cx = lx + 32 + j * (dot + gap)
        parts.append(f'<circle cx="{cx:.1f}" cy="{fy-3:.1f}" r="{dot/2:.1f}" fill="{p["levels"][j]}"/>')
    parts.append(f'<text x="{lx + 32 + 5*(dot+gap)}" y="{fy}" font-size="10" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" fill="{p["muted"]}">More</text>')

    parts.append('</svg>')
    return "\n".join(parts)

def pick_color(name):
    if name in LANG_COLORS:
        return LANG_COLORS[name]
    # deterministic fallback
    h = sum(ord(c) for c in name) % 360
    return f"hsl({h}, 25%, 55%)"


def render_languages(agg, per, theme):
    p = PALETTES[theme]
    total = sum(agg.values()) or 1
    # sort desc
    items = sorted(agg.items(), key=lambda kv: (-kv[1], kv[0]))
    # merge very small into "Other" if > 8
    if len(items) > 8:
        head = items[:7]
        other = sum(v for _, v in items[7:])
        items = head + [("Other", other)]
    w = 860
    bar_x = 24
    bar_y = 52
    bar_w = w - 48
    bar_h = 14
    legend_y = 96
    # compute legend rows
    cols = 4
    row_h = 20
    rows_n = (len(items) + cols - 1) // cols
    h = legend_y + rows_n * row_h + 36

    parts = []
    parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Language distribution across Mars, Fleon, Hawk, Esprit">')
    parts.append(f'<rect width="{w}" height="{h}" fill="{p["bg"]}" rx="10"/>')
    parts.append(f'<text x="{bar_x}" y="28" font-size="12" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" fill="{p["muted"]}">Language distribution (Mars · Fleon · Hawk · Esprit)</text>')

    # bar
    x = bar_x
    for name, val in items:
        seg = bar_w * (val / total)
        if seg <= 0: continue
        color = pick_color(name)
        parts.append(f'<rect x="{x:.2f}" y="{bar_y}" width="{seg:.2f}" height="{bar_h}" fill="{color}"><title>{name}: {val} bytes ({val*100/total:.2f}%)</title></rect>')
        x += seg
    # border
    parts.append(f'<rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" fill="none" stroke="{p["border"]}" rx="3"/>')

    # legend
    for idx, (name, val) in enumerate(items):
        col = idx % cols
        row = idx // cols
        lx = bar_x + col * ((bar_w) / cols)
        ly = legend_y + row * row_h
        pct = val * 100 / total
        color = pick_color(name)
        parts.append(f'<circle cx="{lx+5:.1f}" cy="{ly-4:.1f}" r="4.5" fill="{color}"/>')
        parts.append(f'<text x="{lx+14}" y="{ly}" font-size="11" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" fill="{p["text"]}">{escape(name)} <tspan fill="{p["muted"]}">{pct:.1f}%</tspan></text>')

    parts.append('</svg>')
    return "\n".join(parts)


def escape(s):
    return s.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')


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


def build_readme(meta, agg, per, cal, updated_at):
    total_bytes = sum(agg.values()) or 1
    # main languages for summary
    top = sorted(agg.items(), key=lambda kv: (-kv[1], kv[0]))
    # project cards
    project_lines = {
        "Mars": "Native AI workspace and inference infrastructure.",
        "Fleon": "Programming language and compiler toolchain.",
        "Hawk": "Native music playback and streaming for Apple platforms.",
        "Esprit": "Local-first developer workspace and intelligence infrastructure.",
    }
    # Verified primary stacks (editorial, kept accurate); language chart remains API-driven.
    stack_lines = {
        "Mars": "Rust, Swift",
        "Fleon": "Rust, C, Python tooling",
        "Hawk": "Swift, SwiftUI",
        "Esprit": "Rust",
    }
    # build project blocks
    rows = []
    for m in meta:
        name = m["name"]
        desc = project_lines.get(name, m.get("description",""))
        # derive tech (verified editorial label; chart uses API bytes)
        lang_str = stack_lines.get(name) or (m.get("language") or "")
        # status from CI/release
        status = "active"
        if m.get("release"):
            status = f"release {m['release']}"
        # keep compact
        rows.append(f"| [{name}]({m['html_url']}) | {desc} | {lang_str} | {status} |")
    projects_table = "\n".join([
        "| Project | Description | Primary stack | Status |",
        "| --- | --- | --- | --- |",
        *rows
    ])

    # per-project distribution (compact)
    per_project = fmt_bytes_per_project(per)

    # aggregate summary line
    agg_parts = []
    for name, val in top[:5]:
        agg_parts.append(f"{name} {val*100/total_bytes:.1f}%")
    agg_line = " · ".join(agg_parts)

    updated = updated_at.strftime("%Y-%m-%d %H:%M UTC")

    readme = f"""# Kartavya Singh

Building systems, exploring intelligence.

Systems programming · AI infrastructure · Native software

## Projects

{projects_table}

## Activity

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/generated/activity-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/generated/activity-light.svg">
  <img alt="Contribution activity for the last 12 months" src="assets/generated/activity-light.svg">
</picture>

## Language distribution

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/generated/languages-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/generated/languages-light.svg">
  <img alt="Language distribution across Mars, Fleon, Hawk, and Esprit" src="assets/generated/languages-light.svg">
</picture>

Aggregate (Mars, Fleon, Hawk, Esprit): {agg_line}

<details>
<summary>Per project</summary>

{per_project}

</details>

## Notes

- Contribution and language visuals are generated from GitHub API data.
- Language totals use GitHub repository language bytes for the four projects above.
- GitHub language stats can lag after a default-branch change; values shown are API-sourced.
- Last refresh: {updated}

"""
    return readme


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
        meta = fetch_repo_meta(token)
    except Exception as e:
        print(f"Fetch failed: {e}", file=sys.stderr)
        # preserve last valid generated assets
        if (ASSETS / "activity-dark.svg").exists():
            print("Preserving existing generated assets.", file=sys.stderr)
            sys.exit(0)
        raise

    now = datetime.now(timezone.utc)
    (ASSETS / "activity-dark.svg").write_text(render_activity(cal, "dark"))
    (ASSETS / "activity-light.svg").write_text(render_activity(cal, "light"))
    (ASSETS / "languages-dark.svg").write_text(render_languages(agg, per, "dark"))
    (ASSETS / "languages-light.svg").write_text(render_languages(agg, per, "light"))

    readme = build_readme(meta, agg, per, cal, now)
    README.write_text(readme)
    print("generated")


if __name__ == "__main__":
    main()

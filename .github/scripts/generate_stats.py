"""Generate the profile stats cards (light + dark) as SVG.

Reads public data from the GitHub GraphQL API and writes:
  dist/stats-light.svg, dist/stats-dark.svg
  dist/languages-light.svg, dist/languages-dark.svg

Usage: GITHUB_TOKEN=... python generate_stats.py <username> <out_dir>
Standard library only.
"""
import collections
import json
import os
import sys
import urllib.request
from xml.sax.saxutils import escape

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    contributionsCollection {
      totalCommitContributions
      contributionCalendar { totalContributions }
    }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      nodes {
        name
        languages(first: 10) { edges { size node { name } } }
      }
    }
  }
}
"""

THEMES = {
    "light": {
        "bg": "#fcf9f4", "border": "#3a2a1a26", "ink": "#0b0b0b", "soft": "#4a4038",
        "faint": "#6f655b", "accent": "#725858", "track": "#efe8dd",
        "bars": ["#725858", "#185c4b", "#283584", "#8f877d", "#a03f2f", "#c2a38a"],
    },
    "dark": {
        "bg": "#141414", "border": "#f5f5f524", "ink": "#f5f5f5", "soft": "#b3b3b3",
        "faint": "#808080", "accent": "#c2abaa", "track": "#1f1f1f",
        "bars": ["#987a79", "#5cbc9c", "#8c97e0", "#a3a3a3", "#e2806e", "#d9c2a7"],
    },
}

SERIF = "'Source Serif 4', 'Source Serif Pro', Georgia, 'Times New Roman', serif"
SANS = "Inter, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"


def fetch(login, token):
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-stats-generator"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]


def summarise(user, login):
    repos = [r for r in user["repositories"]["nodes"] if r["name"].lower() != login.lower()]
    langs = collections.Counter()
    for r in repos:
        for e in r["languages"]["edges"]:
            langs[e["node"]["name"]] += e["size"]
    cc = user["contributionsCollection"]
    return {
        "projects": len(repos),
        "contributions": cc["contributionCalendar"]["totalContributions"],
        "commits": cc["totalCommitContributions"],
        "since": user["createdAt"][:4],
        "languages": langs,
    }


def card(width, height, t, eyebrow, inner):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(eyebrow)}">
  <style>
    .eyebrow {{ font: 600 11px {SANS}; letter-spacing: 1.8px; fill: {t['accent']}; text-transform: uppercase; }}
    .num {{ font: 600 30px {SERIF}; fill: {t['ink']}; }}
    .label {{ font: 400 12.5px {SANS}; fill: {t['soft']}; }}
    .legend {{ font: 500 12.5px {SANS}; fill: {t['ink']}; }}
    .pct {{ font: 400 12.5px {SANS}; fill: {t['faint']}; }}
    .rise {{ animation: rise .7s ease-out both; }}
    @keyframes rise {{ from {{ transform: translateY(6px); }} to {{ transform: translateY(0); }} }}
  </style>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="14" fill="{t['bg']}" stroke="{t['border']}"/>
  <text x="28" y="38" class="eyebrow">{escape(eyebrow)}</text>
{inner}
</svg>
"""


def stats_svg(s, t):
    items = [
        (str(s["projects"]), "Public projects"),
        (str(s["contributions"]), "Contributions, last 12 months"),
        (str(s["commits"]), "Commits, last 12 months"),
        (s["since"], "Building on GitHub since"),
    ]
    cells = []
    for i, (num, label) in enumerate(items):
        col, row = i % 2, i // 2
        x, y = 28 + col * 210, 86 + row * 68
        delay = f"{i * 0.12:.2f}s"
        cells.append(
            f'  <g class="rise" style="animation-delay:{delay}">'
            f'<text x="{x}" y="{y}" class="num">{escape(num)}</text>'
            f'<text x="{x}" y="{y + 22}" class="label">{escape(label)}</text></g>')
    return card(440, 210, t, "At a glance", "\n".join(cells))


def languages_svg(s, t):
    total = sum(s["languages"].values()) or 1
    top = s["languages"].most_common(5)
    rest = total - sum(v for _, v in top)
    if rest > 0:
        top.append(("Other", rest))
    bar_x, bar_y, bar_w, bar_h = 28, 58, 384, 10
    parts = [f'  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" fill="{t["track"]}"/>',
             f'  <clipPath id="bar"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5"/></clipPath>',
             '  <g clip-path="url(#bar)">']
    x = bar_x
    for i, (name, size) in enumerate(top):
        w = bar_w * size / total
        parts.append(
            f'    <rect x="{x:.2f}" y="{bar_y}" width="{w:.2f}" height="{bar_h}" fill="{t["bars"][i]}">'
            f'<animate attributeName="width" from="0" to="{w:.2f}" dur="0.9s" begin="{i * 0.12:.2f}s" fill="freeze"/></rect>')
        x += w
    parts.append("  </g>")
    for i, (name, size) in enumerate(top):
        col, row = i % 2, i // 2
        lx, ly = 28 + col * 210, 104 + row * 30
        pct = f"{size / total * 100:.1f}%"
        parts.append(
            f'  <g class="rise" style="animation-delay:{0.3 + i * 0.08:.2f}s">'
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5" fill="{t["bars"][i]}"/>'
            f'<text x="{lx + 18}" y="{ly}" class="legend">{escape(name)}</text>'
            f'<text x="{lx + 190}" y="{ly}" class="pct" text-anchor="end">{pct}</text></g>')
    return card(440, 210, t, "Languages across public repos", "\n".join(parts))


def main():
    login, out = sys.argv[1], sys.argv[2]
    token = os.environ["GITHUB_TOKEN"]
    s = summarise(fetch(login, token), login)
    os.makedirs(out, exist_ok=True)
    for mode, t in THEMES.items():
        with open(os.path.join(out, f"stats-{mode}.svg"), "w") as f:
            f.write(stats_svg(s, t))
        with open(os.path.join(out, f"languages-{mode}.svg"), "w") as f:
            f.write(languages_svg(s, t))
    print(json.dumps({k: v for k, v in s.items() if k != "languages"}), dict(s["languages"]))


if __name__ == "__main__":
    main()

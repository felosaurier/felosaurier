"""Baut assets/stats.svg und assets/languages.svg aus der GitHub GraphQL API.

Im Workflow:   GITHUB_TOKEN und GITHUB_REPOSITORY_OWNER sind gesetzt
Lokal testen:  python scripts/build_stats.py --data daten.json
Braucht nur die Python-Standardbibliothek.
"""
import base64
import json
import os
import sys
import urllib.request
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "scripts" / "fonts"

BLUE, BAR = "#0f2c4c", "#24466b"
PEACH, WHITE, MUTED = "#f3c99c", "#f4f1ec", "#a3b1c3"
LANG_COLORS = ["#f3c99c", "#7fb2e5", "#e58f7b", "#9fd0b5", "#c9b6e4", "#8e9db0"]
W, H = 410, 230  # darunter bleiben 8 px frei als Abstand am Handy
# Breite der Ziffern 0 bis 9 in Poppins Bold, relativ zur Schriftgröße
DIGIT_WIDTH = [0.652, 0.376, 0.571, 0.605, 0.677, 0.65, 0.637, 0.535, 0.648, 0.615]

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        languages(first: 20, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
  }
}
"""


def fetch(login, token):
    """Holt die Rohdaten und bringt sie in ein einfaches Format."""
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"Bearer {token}", "User-Agent": login},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors") or not (result.get("data") or {}).get("user"):
        sys.exit(f"GitHub API Fehler: {result.get('errors') or result}")

    user = result["data"]["user"]
    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = []
    for week in calendar["weeks"]:
        for day in week["contributionDays"]:
            days.append([day["date"], day["contributionCount"]])

    languages = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            languages[name] = languages.get(name, 0) + edge["size"]

    return {
        "total": calendar["totalContributions"],
        "days": days,
        "repos": user["repositories"]["totalCount"],
        "languages": languages,
    }


def longest_streak(days):
    best = current = 0
    for _, count in days:
        current = current + 1 if count > 0 else 0
        best = max(best, current)
    return best


def font_css():
    css = ""
    for weight in (500, 700):
        data = base64.b64encode((FONTS / f"poppins-{weight}.woff2").read_bytes()).decode()
        css += (
            f"@font-face{{font-family:Poppins;font-weight:{weight};"
            f"src:url(data:font/woff2;base64,{data}) format('woff2')}}"
        )
    return css


def card(title, description, css, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H + 8}" width="{W}" height="{H + 8}" role="img" aria-labelledby="t d">
<title id="t">{escape(title)}</title>
<desc id="d">{escape(description)}</desc>
<style>{font_css()}
text{{font-family:Poppins,'Segoe UI',Helvetica,Arial,sans-serif;font-weight:500}}
.b{{font-weight:700}}
{css}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
<rect width="{W}" height="{H}" rx="12" fill="{BLUE}"/>
{body}
</svg>
"""


def odometer(value, x, y, size, uid):
    """Zahl, deren Ziffern wie bei einem Kilometerzähler einrollen."""
    step = size * 1.3
    total = size * sum(DIGIT_WIDTH[int(char)] for char in str(value))
    out = (
        f'<clipPath id="{uid}"><rect x="{x - 2}" y="{y - size * 0.95:.1f}" '
        f'width="{total + 6:.1f}" height="{size * 1.15:.1f}"/></clipPath>'
        f'<g clip-path="url(#{uid})">'
    )
    for i, char in enumerate(str(value)):
        digit = int(char)
        width = size * DIGIT_WIDTH[digit]
        # Spalte mit 0 bis zur Zielziffer, Endposition ist der Normalzustand
        column = "".join(
            f'<text class="b" x="{x + width / 2:.1f}" y="{y - (digit - n) * step:.1f}" '
            f'font-size="{size}" text-anchor="middle" fill="{WHITE}">{n}</text>'
            for n in range(digit + 1)
        )
        out += (
            f'<g class="roll" style="--from:{digit * step:.1f}px;animation-delay:{i * 0.12:.2f}s">'
            f"{column}</g>"
        )
        x += width
    return out + "</g>"


def smooth_path(points):
    """Kurve mit waagrechten Tangenten, schießt nie unter die Nulllinie."""
    d = f"M{points[0][0]:.1f},{points[0][1]:.1f}"
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        mid = (x0 + x1) / 2
        d += f"C{mid:.1f},{y0:.1f} {mid:.1f},{y1:.1f} {x1:.1f},{y1:.1f}"
    return d


def render_stats(data):
    days = data["days"]
    active = sum(1 for _, count in days if count > 0)
    numbers = [
        (data["total"], "Contributions"),
        (active, "aktive Tage"),
        (longest_streak(days), "Tage am Stück"),
    ]
    body = f'<text class="b" x="24" y="36" font-size="15" fill="{PEACH}">Letzte 12 Monate</text>'
    for i, (value, label) in enumerate(numbers):
        x = [24, 160, 278][i]
        body += odometer(value, x, 82, 34, f"n{i}")
        body += f'<text x="{x}" y="103" font-size="13" fill="{MUTED}">{label}</text>'

    # Contributions pro Woche als Kurve. Von hinten gezählt, damit der letzte
    # Punkt immer volle 7 Tage hat und nicht wie ein Einbruch aussieht.
    start = len(days) % 7
    weeks = [sum(count for _, count in days[i:i + 7]) for i in range(start, len(days), 7)]
    top, base, left, right = 124, 196, 24, W - 24
    peak = max(max(weeks), 1)
    gap = (right - left) / (len(weeks) - 1)
    points = [(left + i * gap, base - (base - top) * w / peak) for i, w in enumerate(weeks)]
    line = smooth_path(points)
    body += (
        f'<path class="area" d="{line}L{right},{base}L{left},{base}Z" fill="{PEACH}" fill-opacity=".16"/>'
        f'<path d="M{left},{base}H{right}" stroke="{BAR}"/>'
        f'<path class="line" pathLength="100" d="{line}" fill="none" stroke="{PEACH}" '
        f'stroke-width="2" stroke-linejoin="round"/>'
        f'<circle class="dot" cx="{points[-1][0]:.1f}" cy="{points[-1][1]:.1f}" r="4" fill="{WHITE}"/>'
    )
    months = ["Jän", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
    for part in (0, 1 / 3, 2 / 3, 1):
        day = date.fromisoformat(days[round((len(days) - 1) * part)][0])
        anchor = {0: "start", 1: "end"}.get(part, "middle")
        body += (
            f'<text x="{left + (right - left) * part:.1f}" y="215" font-size="12" '
            f'text-anchor="{anchor}" fill="{MUTED}">{months[day.month - 1]} {day.year % 100}</text>'
        )
    css = """.roll{animation:roll 1.4s cubic-bezier(.2,.8,.2,1) both}
@keyframes roll{from{transform:translateY(var(--from))}}
.line{stroke-dasharray:100;animation:draw 2.6s ease-out both}
@keyframes draw{from{stroke-dashoffset:100}to{stroke-dashoffset:0}}
.area{animation:fade 1.2s 1.8s both}
@keyframes fade{from{opacity:0}}
.dot{transform-box:fill-box;transform-origin:center;animation:fade .3s 2.5s both,beat 2.4s 2.8s infinite}
@keyframes beat{50%{transform:scale(1.6);opacity:.6}}"""
    summary = ", ".join(f"{value} {label}" for value, label in numbers)
    return card("GitHub-Aktivität der letzten 12 Monate", summary, css, body)


def render_languages(data):
    ranked = sorted(data["languages"].items(), key=lambda item: -item[1])
    total = sum(data["languages"].values()) or 1
    top = ranked[:5]
    rest = sum(size for _, size in ranked[5:])
    if rest / total >= 0.005:
        top.append(("Andere", rest))

    body = (
        f'<text class="b" x="24" y="36" font-size="15" fill="{PEACH}">Sprachen</text>'
        f'<text x="{W - 24}" y="36" font-size="13" text-anchor="end" fill="{MUTED}">'
        f'{data["repos"]} öffentliche Repos</text>'
    )
    peak = top[0][1] if top else 1
    row = 170 / max(len(top), 5)
    for i, (name, size) in enumerate(top):
        y = 68 + i * row
        width = max(200 * size / peak, 3)
        percent = f"{100 * size / total:.1f}".replace(".", ",")
        body += (
            f'<text x="24" y="{y:.1f}" font-size="14" fill="{WHITE}">{escape(name)}</text>'
            f'<rect x="120" y="{y - 9:.1f}" width="200" height="8" rx="4" fill="{BAR}"/>'
            f'<rect class="bar" style="animation-delay:{0.15 * i:.2f}s" x="120" y="{y - 9:.1f}" '
            f'width="{width:.1f}" height="8" rx="4" fill="{LANG_COLORS[i]}"/>'
            f'<text x="{W - 24}" y="{y:.1f}" font-size="13" text-anchor="end" fill="{MUTED}">{percent} %</text>'
        )
    css = """.bar{transform-box:fill-box;transform-origin:left;animation:grow 1.3s cubic-bezier(.2,.8,.2,1) both}
@keyframes grow{from{transform:scaleX(0)}}"""
    summary = ", ".join(f"{name} {100 * size / total:.1f} %" for name, size in top)
    return card("Sprachen in den öffentlichen Repos", summary, css, body)


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--data":
        data = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    else:
        data = fetch(os.environ["GITHUB_REPOSITORY_OWNER"], os.environ["GITHUB_TOKEN"])
    (ROOT / "assets").mkdir(exist_ok=True)
    (ROOT / "assets" / "stats.svg").write_text(render_stats(data), encoding="utf-8")
    (ROOT / "assets" / "languages.svg").write_text(render_languages(data), encoding="utf-8")


if __name__ == "__main__":
    main()

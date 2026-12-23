"""Generate self-contained GitHub profile visuals from public repository data."""

import json
import os
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

OWNER = "Aketirani"
REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = REPO_ROOT / "images"
FEATURED_REPOSITORIES = {
    "active-noise-cancellation": "Adaptive noise cancellation",
    "audio-mnist": "Gender recognition by voice analysis",
    "employee-attrition": "Employee attrition prediction",
    "airflow-weather": "Weather data pipeline",
    "dashboard-stock": "Stock market dashboard",
    "aketirani": "GitHub profile and automated visuals",
}
LANGUAGE_COLORS = {
    "Python": "#3572A5",
    "MATLAB": "#e16737",
    "Jupyter Notebook": "#DA5B0B",
    "JavaScript": "#f1e05a",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Shell": "#89e051",
    "Dockerfile": "#384d54",
    "SVG": "#ff9900",
}
FALLBACK_COLORS = ["#9b8cff", "#55b8a8", "#f0a760", "#76c2ff", "#d18ad9"]
COMMIT_COLORS = ["#2d333b", "#0e4429", "#006d32", "#26a641", "#39d353"]
BG, BORDER, GOLD, WHITE, MUTED = "#161b22", "#30363d", "#e3b341", "#e6edf3", "#a7b0be"


def github_request(path, payload=None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{OWNER}-profile",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode() if payload is not None else None
    if data:
        headers["Content-Type"] = "application/json"
    request = Request("https://api.github.com" + path, data=data, headers=headers)
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def repositories():
    result, page = [], 1
    while True:
        batch = github_request(f"/users/{OWNER}/repos?type=owner&per_page=100&page={page}")
        result.extend(r for r in batch if not r["private"])
        if len(batch) < 100:
            return result
        page += 1


def svg_text(x, y, value, size=13, fill=WHITE, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" fill="{fill}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')


def svg_card(width, height, title, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">'
            f'<title>{escape(title)}</title><rect x="0.5" y="0.5" width="{width-1}" '
            f'height="{height-1}" rx="12" fill="{BG}" stroke="{BORDER}"/>'
            '<g font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Arial,sans-serif">'
            + body + '</g></svg>\n')


def percentage(value, total):
    percent = 100 * value / total
    return "<0.1%" if 0 < percent < 0.1 else f"{percent:.1f}%"


def repo_card(name, description, stars, languages, height):
    icon = (f'<g transform="translate(20 20)" fill="none" stroke="{GOLD}" stroke-width="1.7" '
            'stroke-linecap="round" stroke-linejoin="round"><path d="M3 2h13v16H3a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2z M1 14h15 M5 2v12 M6 18v3l3-2 3 2v-3"/></g>')
    languages = {name: size for name, size in languages.items() if size > 0}
    body = icon + svg_text(48, 34, name, 15, GOLD, 650)
    body += svg_text(330, 34, f"★ {stars}", 14, GOLD, 650, "end")
    body += svg_text(20, 62, description, 13, WHITE)
    total = sum(languages.values())
    top = sorted(languages.items(), key=lambda item: (-item[1], item[0]))[:5]
    remainder = total - sum(value for _, value in top)
    if remainder:
        top.append(("Other", remainder))
    pos = 20
    for i, (language, value) in enumerate(top):
        width = 310 * value / total
        color = LANGUAGE_COLORS.get(language, FALLBACK_COLORS[i % len(FALLBACK_COLORS)])
        body += f'<rect x="{pos:.3f}" y="84" width="{width:.3f}" height="8" fill="{color}"/>'
        pos += width
        x, y = 20 + (i % 2) * 157, 113 + (i // 2) * 18
        display = language if len(language) <= 16 else language[:15] + "…"
        body += f'<circle cx="{x+4}" cy="{y-4}" r="4" fill="{color}"/>'
        body += svg_text(x+13, y, f"{display} {percentage(value, total)}", 10.5, MUTED)
    if not top:
        body += svg_text(20, 113, "No language data available", 12, MUTED)
    return svg_card(350, height, f"{name}, {stars} stars, language breakdown by code bytes", body)


COMMIT_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      commitContributionsByRepository(maxRepositories: 100) {
        repository { isPrivate }
        contributions(first: 100) {
          nodes { occurredAt commitCount isRestricted }
          pageInfo { hasNextPage }
        }
      }
    }
  }
}
"""


def commit_history_graphql(start, end):
    """Count GitHub-recognized commits, excluding restricted/private contributions."""
    counts = Counter()
    cursor = start
    while cursor <= end:
        stop = min(end, cursor + timedelta(days=89))
        result = github_request("/graphql", {"query": COMMIT_QUERY, "variables": {
            "login": OWNER, "from": f"{cursor.isoformat()}T00:00:00Z",
            "to": f"{stop.isoformat()}T23:59:59Z"}})
        if result.get("errors") or not result.get("data"):
            raise RuntimeError("GraphQL contribution data unavailable")
        rows = result["data"]["user"]["contributionsCollection"]["commitContributionsByRepository"]
        if len(rows) >= 100:
            raise RuntimeError("GraphQL repository limit reached")
        for entry in rows:
            if entry["repository"]["isPrivate"]:
                continue
            if entry["contributions"]["pageInfo"]["hasNextPage"]:
                raise RuntimeError("GraphQL contribution pagination required")
            for day in entry["contributions"]["nodes"]:
                d = date.fromisoformat(day["occurredAt"][:10])
                if not day["isRestricted"] and start <= d <= end:
                    counts[d] += day["commitCount"]
        cursor = stop + timedelta(days=1)
    return counts


def commit_history_rest(public, start, end):
    """Fallback: user-authored commits on owned public repositories' default branches."""
    counts, seen = Counter(), set()
    for name in sorted(public):
        page = 1
        while True:
            query = urlencode({"author": OWNER, "since": f"{start.isoformat()}T00:00:00Z",
                               "until": f"{end.isoformat()}T23:59:59Z", "per_page": 100,
                               "page": page})
            try:
                rows = github_request(f"/repos/{OWNER}/{quote(name, safe='')}/commits?{query}")
            except HTTPError as exc:
                if exc.code == 409:  # Empty repository
                    break
                raise
            for row in rows:
                if row["sha"] in seen:
                    continue
                seen.add(row["sha"])
                d = date.fromisoformat(row["commit"]["author"]["date"][:10])
                if start <= d <= end:
                    counts[d] += 1
            if len(rows) < 100:
                break
            page += 1
    return counts


def commit_card(counts, start, end, source):
    width, height = 700, 205
    body = svg_text(20, 31, "Commit activity", 19, GOLD, 650)
    total = sum(counts.values())
    label = f"{total:,} " + ("commit" if total == 1 else "commits")
    body += svg_text(680, 31, label, 16, WHITE, 650, "end")
    body += svg_text(20, 51, f"Last 365 days · {source}", 11, MUTED)
    first = start - timedelta(days=(start.weekday()+1) % 7)
    days = (end - first).days + 1
    cell, step, x0, y0 = 9, 12, 42, 79
    last_month = None
    for offset in range(days):
        d = first + timedelta(days=offset)
        week, weekday = divmod(offset, 7)
        if weekday == 0 and d.month != last_month:
            body += svg_text(x0+week*step, 71, d.strftime("%b"), 9, MUTED)
            last_month = d.month
        if d < start:
            continue
        n = counts[d]
        level = 0 if n == 0 else 1 if n <= 2 else 2 if n <= 5 else 3 if n <= 9 else 4
        x, y = x0+week*step, y0+weekday*step
        body += (f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" fill="{COMMIT_COLORS[level]}">'
                 f'<title>{d.isoformat()}: {n} {"commit" if n == 1 else "commits"}</title></rect>')
    for row, day_label in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        body += svg_text(20, y0+row*step+8, day_label, 8, MUTED)
    body += svg_text(20, 186, f"{start:%d %b %Y} – {end:%d %b %Y}", 10, MUTED)
    body += svg_text(570, 186, "Less", 10, MUTED)
    for i, color in enumerate(COMMIT_COLORS):
        body += f'<rect x="{598+i*12}" y="177" width="9" height="9" rx="2" fill="{color}"/>'
    body += svg_text(680, 186, "More", 10, MUTED, 400, "end")
    return svg_card(width, height, f"{label} in the past year", body)


def main():
    public = {r["name"]: r for r in repositories()}
    missing = set(FEATURED_REPOSITORIES) - public.keys()
    if missing:
        raise RuntimeError("Featured repositories missing or no longer public: " + ", ".join(sorted(missing)))
    cards = {}
    language_sets = {name: github_request(f"/repos/{OWNER}/{name}/languages") for name in FEATURED_REPOSITORIES}
    max_items = max(min(len(data), 6) for data in language_sets.values())
    height = 130 + max(0, ((max_items - 1) // 2) * 18)
    for name, description in FEATURED_REPOSITORIES.items():
        repo = public[name]
        cards[f"repos/{name}.svg"] = repo_card(name, description, repo["stargazers_count"],
                                        language_sets[name], height)
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=364)
    try:
        counts = commit_history_graphql(start, end)
        source = "public GitHub commit contributions"
    except (HTTPError, URLError, RuntimeError, KeyError, TypeError, ValueError) as exc:
        print(f"Contribution API unavailable ({type(exc).__name__}); using public repository commits")
        counts = commit_history_rest(public, start, end)
        source = "owned public repositories · default branches"
    cards["github_stats.svg"] = commit_card(counts, start, end, source)
    for name, content in cards.items():
        path = OUTPUT_DIR / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


if __name__ == "__main__":
    main()

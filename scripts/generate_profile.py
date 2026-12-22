"""Generate self-contained GitHub profile visuals from public repository data."""
import argparse
import json
import os
from collections import Counter
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen

OWNER = "Aketirani"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "profile"
PROJECTS = {
    "active-noise-cancellation": ("Adaptive noise cancellation", "MATLAB", "#e16737"),
    "audio-mnist": ("Gender recognition by voice analysis", "Python", "#3572A5"),
    "employee-attrition": ("Employee attrition prediction", "Python", "#3572A5"),
    "airflow-weather": ("Weather data pipeline", "Python", "#3572A5"),
    "dashboard-stock": ("Stock market dashboard", "Python", "#3572A5"),
}
COLORS = {"Python": "#3572A5", "MATLAB": "#e16737", "Jupyter Notebook": "#DA5B0B",
          "JavaScript": "#f1e05a", "HTML": "#e34c26", "CSS": "#563d7c",
          "Shell": "#89e051", "Dockerfile": "#384d54"}
PALETTE = ["#9b8cff", "#55b8a8", "#f0a760", "#76c2ff", "#d18ad9"]
BG, BORDER, GOLD, WHITE, MUTED = "#1F222E", "#394052", "#F8D866", "#f3f5fa", "#b9c1d1"

def get(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Aketirani-profile",
               "X-GitHub-Api-Version": "2022-11-28"}
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    with urlopen(Request("https://api.github.com" + path, headers=headers), timeout=30) as response:
        return json.load(response)

def repositories():
    result, page = [], 1
    while True:
        batch = get(f"/users/{OWNER}/repos?type=owner&per_page=100&page={page}")
        result.extend(r for r in batch if not r["private"])
        if len(batch) < 100:
            return result
        page += 1

def txt(x, y, value, size=13, fill=WHITE, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" fill="{fill}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')

def svg(width, height, title, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">'
            f'<title>{escape(title)}</title><rect x="0.5" y="0.5" width="{width-1}" '
            f'height="{height-1}" rx="12" fill="{BG}" stroke="{BORDER}"/>'
            '<g font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Arial,sans-serif">'
            + body + '</g></svg>\n')

def repo_card(name, description, language, color, stars=None, forks=None):
    icon = (f'<g transform="translate(20 20)" fill="none" stroke="{GOLD}" stroke-width="1.7" '
            'stroke-linecap="round" stroke-linejoin="round"><path d="M3 2h13v16H3a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2z M1 14h15 M5 2v12 M6 18v3l3-2 3 2v-3"/></g>')
    title = txt(48, 34, name, 16, GOLD, 650)
    detail = txt(20, 64, description, 13, WHITE)
    lang = f'<circle cx="25" cy="99" r="5" fill="{color}"/>' + txt(37, 103, language, 12, MUTED, 500)
    metrics = ""
    if stars is not None and forks is not None:
        metrics = (txt(216, 103, f"★ {stars}", 12, MUTED, 500) + txt(286, 103, f"Forks {forks}", 12, MUTED, 500))
    else:
        metrics = txt(330, 103, "View project ›", 12, GOLD, 500, "end")
    return svg(350, 124, name, icon + title + detail + lang + metrics)

def stats_card(public_count, featured_count, languages, stars=None, forks=None, seed=False):
    heading = txt(20, 32, "GitHub Stats", 19, GOLD, 650)
    body = heading + txt(20, 57, "Public repository activity", 12, MUTED)
    values = [("Public repos", public_count), ("Featured", featured_count)] if seed else [
        ("Public repos", public_count), ("Stars", stars), ("Forks", forks)]
    for i, (label, value) in enumerate(values):
        x = 20 + i * (310 / len(values))
        body += txt(x, 91, value, 23, WHITE, 700) + txt(x, 108, label, 11, MUTED)
    body += f'<path d="M20 124H330" stroke="{BORDER}"/>'
    body += txt(20, 147, "Featured languages" if seed else "Top languages", 15, GOLD, 650)
    body += txt(20, 164, "By featured project count" if seed else "By code bytes · public, non-fork repos", 10, MUTED)
    total = sum(languages.values())
    top = sorted(languages.items(), key=lambda p: (-p[1], p[0]))[:5]
    remaining = total - sum(value for _, value in top)
    if remaining:
        top.append(("Other", remaining))
    pos = 20
    for i, (name, value) in enumerate(top):
        w = 310 * value / total if total else 0
        color = COLORS.get(name, PALETTE[i % len(PALETTE)])
        body += f'<rect x="{pos:.3f}" y="178" width="{w:.3f}" height="9" fill="{color}"/>'
        pos += w
        x, y = 20 + (i % 2) * 157, 211 + (i // 2) * 21
        display = name if len(name) <= 16 else name[:15] + "…"
        body += f'<circle cx="{x+4}" cy="{y-4}" r="4" fill="{color}"/>'
        body += txt(x+13, y, f"{display} {value/total:.1%}", 10, WHITE)
    if not top:
        body += txt(20, 208, "No language data available", 12, MUTED)
    return svg(350, 232 + max(0, ((len(top)-1)//2)*21), "Public GitHub statistics", body)

def main(seed=False):
    OUT.mkdir(parents=True, exist_ok=True)
    if seed:
        # Initial snapshot: six public repos, five featured projects.
        # Deliberately omit stars/forks and byte counts until GitHub provides them.
        public = {name: {"language": language} for name, (_, language, _) in PROJECTS.items()}
        public[OWNER.lower()] = {"language": None}
        languages = Counter(language for _, language, _ in PROJECTS.values())
    else:
        public = {r["name"]: r for r in repositories()}
        languages = Counter()
        for name, r in public.items():
            if name.lower() != OWNER.lower() and not r["fork"]:
                languages.update(get(f"/repos/{OWNER}/{name}/languages"))

    missing = set(PROJECTS) - public.keys()
    if missing:
        raise RuntimeError("Featured repositories missing or no longer public: " + ", ".join(sorted(missing)))
    for name, (description, default_language, default_color) in PROJECTS.items():
        repo = public[name]
        language = repo.get("language") or default_language
        color = COLORS.get(language, default_color)
        card = repo_card(name, description, language, color, repo.get("stargazers_count"), repo.get("forks_count"))
        (OUT / f"{name}.svg").write_text(card, encoding="utf-8")
    stats = stats_card(len(public), len(PROJECTS), languages,
                       sum(r.get("stargazers_count", 0) for r in public.values()),
                       sum(r.get("forks_count", 0) for r in public.values()), seed)
    (OUT / "github-stats.svg").write_text(stats, encoding="utf-8")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", action="store_true", help="Render initial, explicitly labeled snapshot")
    main(parser.parse_args().seed)

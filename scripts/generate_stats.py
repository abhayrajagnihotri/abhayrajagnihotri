"""Build assets/stats.svg from live GitHub data. Uses only the standard library."""
import datetime as dt
import json
import os
import urllib.request
from html import escape

USER = os.environ.get("GH_USER", "abhayrajagnihotri")

QUERY = """
query($login:String!, $after:String) {
  user(login:$login) {
    name
    followers { totalCount }
    repositories(first:100, after:$after, ownerAffiliations:OWNER, privacy:PUBLIC, isFork:false) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { stargazerCount languages(first:20) { edges { size node { name color } } } }
    }
    contributionsCollection {
      totalCommitContributions totalIssueContributions totalPullRequestContributions
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""


def fetch():
    after, repos = None, []
    while True:
        body = json.dumps({"query": QUERY, "variables": {"login": USER, "after": after}})
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=body.encode(),
            headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
        )
        with urllib.request.urlopen(req, timeout=30) as res:
            data = json.load(res)
        if data.get("errors"):
            raise SystemExit(data["errors"])
        user = data["data"]["user"]
        page = user["repositories"]
        repos += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return user, repos
        after = page["pageInfo"]["endCursor"]


def esc(v):
    return escape(str(v))


def text(x, y, value, size=15, fill="#c9d1d9", extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" {extra}>{esc(value)}</text>'


def card(x, y, w, h, title, icon=""):
    out = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="#161b22" stroke="#30363d" stroke-width="1"/>'
    label = f"{icon} {title}" if icon else title
    out += text(x + 24, y + 38, label, 17, "#58a6ff", 'font-weight="700"')
    out += f'<line x1="{x + 24}" y1="{y + 50}" x2="{x + w - 24}" y2="{y + 50}" stroke="#30363d" stroke-width="1"/>'
    return out


def bar_row(x, y, w, label, value, display, goal, color, icon=""):
    """value: numeric for bar calculation. display: string shown as label."""
    filled = int(w * min(value / max(goal, 1), 1))
    label_text = f"{icon}  {label}" if icon else label
    out = text(x, y, label_text, 14, "#8b949e")
    out += text(x + w, y, display, 14, "#e6edf3", 'text-anchor="end" font-weight="700"')
    out += f'<rect x="{x}" y="{y + 8}" width="{w}" height="6" rx="3" fill="#21262d"/>'
    out += f'<rect x="{x}" y="{y + 8}" width="{filled}" height="6" rx="3" fill="{color}"/>'
    return out


def chart(x, y, w, h, values, labels):
    top_val = max(values + [1])
    step = w / max(len(values) - 1, 1)
    pts = [(x + i * step, y + h - v / top_val * h) for i, v in enumerate(values)]
    line = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    circles = "".join(
        f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" fill="#58a6ff"/>'
        for px, py in pts[::max(len(pts)//8,1)]
    )
    out = [
        f'<polygon points="{x},{y + h} {line} {x + w},{y + h}" fill="#58a6ff" opacity=".12"/>',
        f'<polyline points="{line}" fill="none" stroke="#58a6ff" stroke-width="2"/>',
        circles,
        text(x - 10, y + 6, top_val, 11, "#484f58", 'text-anchor="end"'),
        text(x - 10, y + h, 0, 11, "#484f58", 'text-anchor="end"'),
    ]
    for (px, _), label in zip(pts, labels):
        if label:
            out.append(text(f"{px:.1f}", y + h + 16, label, 11, "#484f58", 'text-anchor="middle"'))
    return "".join(out)


def grade_circle(cx, cy, r, grade, score):
    """Render a circular grade badge like the second screenshot."""
    circumference = 2 * 3.14159 * r
    # score is 0-100
    filled = circumference * score / 100
    gap = circumference - filled
    out = f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#21262d" stroke-width="6"/>'
    out += (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#3fb950" stroke-width="6"'
            f' stroke-dasharray="{filled:.1f} {gap:.1f}" stroke-linecap="round"'
            f' transform="rotate(-90 {cx} {cy})"/>')
    out += text(cx, cy - 8, grade, 24, "#3fb950", f'text-anchor="middle" font-weight="700"')
    out += text(cx, cy + 14, "Rating", 12, "#8b949e", 'text-anchor="middle"')
    return out


def compute_grade(commits, prs, issues, stars, contribs):
    score = min(100, (
        commits * 0.015 +
        prs * 0.5 +
        issues * 0.3 +
        stars * 1.5 +
        contribs * 0.01
    ))
    if score >= 90: return "S", score
    if score >= 75: return "A+", score
    if score >= 60: return "A", score
    if score >= 50: return "B+", score
    if score >= 40: return "B", score
    if score >= 30: return "C", score
    return "D", score


def render(user, repos):
    cc = user["contributionsCollection"]
    days = [d for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    months = {}
    for d in days:
        months[d["date"][:7]] = months.get(d["date"][:7], 0) + d["contributionCount"]
    keys = sorted(months)[-12:]
    recent = days[-31:]

    langs = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            size, color = langs.get(name, (0, edge["node"]["color"] or "#888888"))
            langs[name] = (size + edge["size"], color)
    total_lang = sum(s for s, _ in langs.values()) or 1
    top_langs = sorted(langs.items(), key=lambda kv: -kv[1][0])[:8]

    total_stars = sum(r["stargazerCount"] for r in repos)
    commits = cc["totalCommitContributions"]
    prs = cc["totalPullRequestContributions"]
    issues = cc["totalIssueContributions"]
    contribs = cc["contributionCalendar"]["totalContributions"]
    followers = user["followers"]["totalCount"]
    repo_count = user["repositories"]["totalCount"]
    active_days = sum(1 for d in days if d["contributionCount"])

    grade, score = compute_grade(commits, prs, issues, total_stars, contribs)

    # Canvas: 1000 x 940
    o = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 940" '
        'font-family="-apple-system,BlinkMacSystemFont,\'Segoe UI\',Helvetica,Arial,sans-serif" '
        'role="img" aria-label="GitHub statistics dashboard">',
        # dark background
        '<rect width="1000" height="940" rx="12" fill="#0d1117"/>',
    ]

    # ── Row 1: Developer Score (left) + Monthly Chart (right) ──
    # Developer Score card  (0,0) 530×300
    o.append(card(10, 10, 530, 300, "Developer Score", "🏆"))
    rows = [
        ("Contribution Days", active_days, 365, "#58a6ff", "days"),
        ("Community Reach",   followers,    200, "#e3914f", "follows"),
        ("Public Repos",      repo_count,   50,  "#d0a03c", "repos"),
        ("Language Variety",  len(langs),   15,  "#3fb950", "langs"),
    ]
    for i, (label, value, goal, color, suffix) in enumerate(rows):
        display = f"{value} {suffix}"
        o.append(bar_row(34, 80 + i * 55, 492, label, value, display, goal, color))

    # Monthly Chart card  (560, 0) 430×300
    o.append(card(560, 10, 430, 300, "Monthly Chart", "📅"))
    month_names = [
        dt.date.fromisoformat(k + "-01").strftime("%b %y") if i % 2 == 0 else ""
        for i, k in enumerate(keys)
    ]
    o.append(chart(590, 75, 374, 175, [months[k] for k in keys], month_names))

    # ── Row 2: General Statistics (left) + Primary Languages (right) ──
    # General Stats card  (0, 320) 450×330
    o.append(card(10, 320, 450, 330, "General Statistics", "📊"))
    stats_rows = [
        ("⭐", "Total Stars Earned",       total_stars),
        ("📌", "Contributions (12 mo)",    contribs),
        ("🔀", "Issues (12 mo)",           issues),
        ("🔃", "Pull Requests (12 mo)",    prs),
        ("💾", "Commits (12 mo)",          commits),
    ]
    for i, (icon, label, value) in enumerate(stats_rows):
        ry = 375 + i * 50
        o.append(text(34, ry, f"{icon}  {label}", 14, "#8b949e"))
        o.append(text(430, ry, f"{value:,}", 16, "#e6edf3", 'text-anchor="end" font-weight="700"'))

    # Grade circle inside General Stats card
    o.append(grade_circle(490 - 55, 320 + 165, 46, grade, score))

    # Primary Languages card  (470, 320) 520×330
    o.append(card(470, 320, 520, 330, "Primary Languages", "🔤"))
    # colour bar
    bx = 494.0
    for _, (size, color) in top_langs:
        bw = 468 * size / total_lang
        o.append(f'<rect x="{bx:.1f}" y="380" width="{bw:.1f}" height="14" fill="{color}"/>')
        bx += bw
    # language list 2 columns
    for i, (name, (size, color)) in enumerate(top_langs):
        col, row_i = i % 2, i // 2
        lx = 494 + col * 240
        ly = 430 + row_i * 48
        o.append(f'<circle cx="{lx + 7}" cy="{ly - 5}" r="6" fill="{color}"/>')
        o.append(text(lx + 22, ly, name, 14, "#c9d1d9"))
        o.append(text(lx + 220, ly, f"{100 * size / total_lang:.1f}%", 13, "#8b949e", 'text-anchor="end"'))

    # ── Row 3: Contribution Activity full width ──
    o.append(card(10, 660, 980, 270, "Contribution Activity", "📈"))
    act_labels = [
        dt.date.fromisoformat(d["date"]).strftime("%d %b") if i % 5 == 0 else ""
        for i, d in enumerate(recent)
    ]
    o.append(chart(60, 720, 904, 165, [d["contributionCount"] for d in recent], act_labels))

    o.append("</svg>")
    return "\n".join(o)


if __name__ == "__main__":
    svg = render(*fetch())
    os.makedirs("assets", exist_ok=True)
    with open("assets/stats.svg", "w", encoding="utf-8") as f:
        f.write(svg)

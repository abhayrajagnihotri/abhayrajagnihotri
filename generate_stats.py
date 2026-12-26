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


def text(x, y, value, size=15, fill="#c9d1d9", extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" {extra}>{escape(str(value))}</text>'


def card(x, y, w, h, title):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="#171a21"/>'
            + text(x + 28, y + 40, title, 19, "#8ab4f8", 'font-weight="700"'))


def chart(x, y, w, h, values, labels):
    top = max(values + [1])
    step = w / max(len(values) - 1, 1)
    pts = [(x + i * step, y + h - v / top * h) for i, v in enumerate(values)]
    line = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    out = [f'<polygon points="{x},{y + h} {line} {x + w},{y + h}" fill="#8ab4f8" opacity=".15"/>',
           f'<polyline points="{line}" fill="none" stroke="#8ab4f8" stroke-width="2.5"/>',
           text(x - 8, y + 5, top, 11, "#8b949e", 'text-anchor="end"'),
           text(x - 8, y + h, 0, 11, "#8b949e", 'text-anchor="end"')]
    for (px, _), label in zip(pts, labels):
        if label:
            out.append(text(f"{px:.1f}", y + h + 18, label, 11, "#8b949e", 'text-anchor="middle"'))
    return "".join(out)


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
    total = sum(s for s, _ in langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1][0])[:8]

    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 910" '
         'font-family="Segoe UI,Helvetica,Arial,sans-serif" role="img" aria-label="GitHub statistics">']

    o.append(card(0, 0, 550, 290, "Developer Snapshot"))
    active = sum(1 for d in days if d["contributionCount"])
    # Each bar is measured against a fixed goal.
    rows = [("Active days (12 mo)", active, 365, "#8ab4f8"),
            ("Followers", user["followers"]["totalCount"], 100, "#e3914f"),
            ("Public repositories", user["repositories"]["totalCount"], 50, "#d0a03c"),
            ("Languages used", len(langs), 10, "#5fbf5f")]
    for i, (label, value, goal, color) in enumerate(rows):
        y = 80 + i * 52
        o.append(text(28, y, label))
        o.append(text(522, y, value, 15, "#e6edf3", 'text-anchor="end" font-weight="700"'))
        o.append(f'<rect x="28" y="{y + 10}" width="494" height="7" rx="3" fill="#2b303a"/>')
        o.append(f'<rect x="28" y="{y + 10}" width="{494 * min(value / goal, 1):.0f}" height="7" rx="3" fill="{color}"/>')

    o.append(card(570, 0, 430, 290, "Monthly Contributions"))
    names = [dt.date.fromisoformat(k + "-01").strftime("%b") if i % 2 else "" for i, k in enumerate(keys)]
    o.append(chart(630, 80, 340, 160, [months[k] for k in keys], names))

    o.append(card(0, 310, 450, 320, "General Statistics"))
    stats = [("Total stars earned", sum(r["stargazerCount"] for r in repos)),
             ("Contributions (12 mo)", cc["contributionCalendar"]["totalContributions"]),
             ("Commits (12 mo)", cc["totalCommitContributions"]),
             ("Pull requests (12 mo)", cc["totalPullRequestContributions"]),
             ("Issues (12 mo)", cc["totalIssueContributions"])]
    for i, (label, value) in enumerate(stats):
        y = 392 + i * 46
        o.append(text(28, y, label, 16))
        o.append(text(420, y, f"{value:,}", 18, "#e6edf3", 'text-anchor="end" font-weight="700"'))

    o.append(card(470, 310, 530, 320, "Primary Languages"))
    x = 498.0
    for _, (size, color) in top:
        width = 474 * size / total
        o.append(f'<rect x="{x:.1f}" y="375" width="{width:.1f}" height="16" fill="{color}"/>')
        x += width
    for i, (name, (size, color)) in enumerate(top):
        cx, cy = 498 + (i % 2) * 250, 430 + (i // 2) * 46
        o.append(f'<circle cx="{cx + 7}" cy="{cy - 5}" r="7" fill="{color}"/>')
        o.append(text(cx + 24, cy, name))
        o.append(text(cx + 220, cy, f"{100 * size / total:.1f}%", 14, "#8b949e", 'text-anchor="end"'))

    o.append(card(0, 650, 1000, 260, "Contribution Activity (last 31 days)"))
    labels = [dt.date.fromisoformat(d["date"]).strftime("%d %b") if i % 5 == 0 else "" for i, d in enumerate(recent)]
    o.append(chart(65, 720, 900, 145, [d["contributionCount"] for d in recent], labels))
    o.append("</svg>")
    return "\n".join(o)


if __name__ == "__main__":
    svg = render(*fetch())
    os.makedirs("assets", exist_ok=True)
    with open("assets/stats.svg", "w", encoding="utf-8") as f:
        f.write(svg)

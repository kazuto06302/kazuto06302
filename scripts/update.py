#!/usr/bin/env python3
"""プロフィール README の統計カード(SVG)と、最近の PR の一覧を更新する。

- 外部サービスは使わない(GitHub の GraphQL / 検索だけ)。
- 実行: GITHUB_TOKEN=... LOGIN=<ユーザー名> python3 scripts/update.py
- 見た目の確認: python3 scripts/update.py --demo   (ダミーのデータで assets/ を作る)
"""
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")

THEMES = {
    "dark": dict(bg="#0d1117", panel="#161b22", border="#30363d", text="#e6edf3", muted="#8b949e",
                 accent="#58a6ff", accent2="#a371f7", track="#21262d"),
    "light": dict(bg="#ffffff", panel="#f6f8fa", border="#d0d7de", text="#1f2328", muted="#656d76",
                  accent="#0969da", accent2="#8250df", track="#eaeef2"),
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans JP','Hiragino Sans','Yu Gothic UI',sans-serif"

QUERY = """
query($login:String!, $from:DateTime!, $to:DateTime!, $mergedQ:String!, $recentQ:String!, $openQ:String!) {
  user(login:$login) {
    login name createdAt
    followers { totalCount }
    repositories(ownerAffiliations:OWNER, privacy:PUBLIC, isFork:false, first:100) {
      totalCount
      nodes {
        stargazerCount
        languages(first:10, orderBy:{field:SIZE, direction:DESC}) {
          edges { size node { name color } }
        }
      }
    }
    pullRequests { totalCount }
    contributionsCollection(from:$from, to:$to) {
      totalCommitContributions
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
  }
  merged: search(query:$mergedQ, type:ISSUE, first:1) { issueCount }
  open: search(query:$openQ, type:ISSUE, first:1) { issueCount }
  recent: search(query:$recentQ, type:ISSUE, first:10) { nodes { ... on PullRequest { url } } }
}
"""


def graphql(token, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "profile-readme"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.load(r)
    if out.get("errors"):
        raise SystemExit("GraphQL error: " + json.dumps(out["errors"], ensure_ascii=False))
    return out["data"]


def collect(token, login):
    now = dt.datetime.now(dt.timezone.utc)
    d = graphql(token, {
        "login": login,
        "from": (now - dt.timedelta(days=364)).strftime("%Y-%m-%dT00:00:00Z"),
        "to": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        # 他の人のリポジトリへの PR(OSS への貢献)
        "mergedQ": f"author:{login} is:pr is:merged -user:{login}",
        "openQ": f"author:{login} is:pr is:open -user:{login}",
        "recentQ": f"author:{login} is:pr -user:{login} sort:created-desc",
    })
    u = d["user"]
    langs = {}
    stars = 0
    for r in u["repositories"]["nodes"]:
        stars += r["stargazerCount"]
        for e in r["languages"]["edges"]:
            n = e["node"]
            cur = langs.setdefault(n["name"], {"size": 0, "color": n["color"] or "#8b949e"})
            cur["size"] += e["size"]
    days = [x for w in u["contributionsCollection"]["contributionCalendar"]["weeks"] for x in w["contributionDays"]]
    return {
        "login": u["login"],
        "name": u["name"] or u["login"],
        "since": u["createdAt"][:4],
        "repos": u["repositories"]["totalCount"],
        "stars": stars,
        "prs": u["pullRequests"]["totalCount"],
        "merged": d["merged"]["issueCount"],
        "open": d["open"]["issueCount"],
        "commits": u["contributionsCollection"]["totalCommitContributions"],
        "contributions": u["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "days": [(x["date"], x["contributionCount"]) for x in days],
        "languages": langs,
        "recent": [n["url"] for n in d["recent"]["nodes"] if n and n.get("url")],
    }


def demo_data():
    today = dt.date.today()
    days = []
    for i in range(364, -1, -1):
        day = today - dt.timedelta(days=i)
        days.append((day.isoformat(), (i * 7 + 3) % 9 if i % 3 else 0))
    return {
        "login": "kazuto06302", "name": "Kazut0_", "since": "2024", "repos": 10, "stars": 3, "prs": 14,
        "merged": 6, "open": 2, "commits": 812, "contributions": sum(c for _, c in days), "days": days,
        "languages": {"Java": {"size": 920000, "color": "#b07219"}, "Kotlin": {"size": 150000, "color": "#A97BFF"},
                      "Rust": {"size": 90000, "color": "#dea584"}, "JavaScript": {"size": 60000, "color": "#f1e05a"},
                      "Python": {"size": 30000, "color": "#3572A5"}, "HTML": {"size": 12000, "color": "#e34c26"},
                      "CSS": {"size": 6000, "color": "#563d7c"}},
        "recent": [f"https://github.com/example/repo{i}/pull/{100 + i}" for i in range(10)],
    }


# ------------------------------------------------------------------ SVG

def esc(s):
    return html.escape(str(s), quote=True)


def fmt(n):
    n = int(n)
    return f"{n/1000:.1f}k" if n >= 10000 else f"{n:,}"


def card(w, h, t, body, title, subtitle=""):
    sub = f'<text x="{w-24}" y="38" text-anchor="end" font-size="12" fill="{t["muted"]}">{esc(subtitle)}</text>' if subtitle else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}">
  <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{t['accent']}"/><stop offset="1" stop-color="{t['accent2']}"/></linearGradient></defs>
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="{t['bg']}" stroke="{t['border']}"/>
  <rect x="24" y="24" width="4" height="18" rx="2" fill="url(#g)"/>
  <text x="38" y="38" font-family="{FONT}" font-size="15" font-weight="600" fill="{t['text']}">{esc(title)}</text>
  <g font-family="{FONT}">{sub}{body}</g>
</svg>
'''


def stats_svg(d, t):
    items = [("Repositories", d["repos"]), ("Stars", d["stars"]), ("Commits · 1y", d["commits"]),
             ("Pull requests", d["prs"]), ("Merged OSS PRs", d["merged"]), ("Open OSS PRs", d["open"])]
    out = []
    for i, (label, val) in enumerate(items):
        x = 24 + (i % 3) * 156
        y = 78 + (i // 3) * 58
        out.append(f'<rect x="{x}" y="{y}" width="144" height="48" rx="10" fill="{t["panel"]}"/>'
                   f'<text x="{x+14}" y="{y+23}" font-size="20" font-weight="700" fill="{t["text"]}">{fmt(val)}</text>'
                   f'<text x="{x+14}" y="{y+40}" font-size="11" fill="{t["muted"]}">{esc(label)}</text>')
    return card(500, 200, t, "".join(out), f"{d['name']} · GitHub", f"since {d['since']}")


def languages_svg(d, t):
    langs = sorted(d["languages"].items(), key=lambda kv: -kv[1]["size"])
    total = sum(v["size"] for _, v in langs) or 1
    top = langs[:6]
    rest = sum(v["size"] for _, v in langs[6:])
    rows = [(n, v["size"], v["color"]) for n, v in top] + ([("Other", rest, t["muted"])] if rest else [])
    bar_x, bar_w, bar_y = 24, 452, 66
    parts, x = [], bar_x
    for n, s, c in rows:
        w = max(2.0, bar_w * s / total)
        parts.append(f'<rect x="{x:.1f}" y="{bar_y}" width="{w:.1f}" height="10" fill="{c}"/>')
        x += w
    out = [f'<clipPath id="c"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="10" rx="5"/></clipPath>'
           f'<rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="10" rx="5" fill="{t["track"]}"/>'
           f'<g clip-path="url(#c)">{"".join(parts)}</g>']
    for i, (n, s, c) in enumerate(rows):
        cx = 24 + (i % 2) * 230
        cy = 108 + (i // 2) * 26
        out.append(f'<circle cx="{cx+5}" cy="{cy-4}" r="5" fill="{c}"/>'
                   f'<text x="{cx+18}" y="{cy}" font-size="13" fill="{t["text"]}">{esc(n)}</text>'
                   f'<text x="{cx+200}" y="{cy}" text-anchor="end" font-size="12" fill="{t["muted"]}">{100*s/total:.1f}%</text>')
    return card(500, 200, t, "".join(out), "Top languages", "by code size · public repos")


def activity_svg(d, t):
    months = {}
    for date, n in d["days"]:
        months[date[:7]] = months.get(date[:7], 0) + n
    keys = sorted(months)[-12:]
    vals = [months[k] for k in keys]
    mx = max(vals) or 1
    w, h = 1010, 200
    left, right, base, top = 40, w - 40, 160, 66
    slot = (right - left) / max(1, len(keys))
    bw = min(46, slot * 0.58)
    out = []
    for i, (k, v) in enumerate(zip(keys, vals)):
        bh = max(3, (base - top) * v / mx) if v else 3
        x = left + i * slot + (slot - bw) / 2
        out.append(f'<rect x="{x:.1f}" y="{base-bh:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="6" '
                   f'fill="{"url(#g)" if v else t["track"]}"/>'
                   f'<text x="{x+bw/2:.1f}" y="{base-bh-7:.1f}" text-anchor="middle" font-size="11" fill="{t["muted"]}">{v if v else ""}</text>'
                   f'<text x="{x+bw/2:.1f}" y="{base+20}" text-anchor="middle" font-size="11" fill="{t["muted"]}">'
                   f'{dt.date(int(k[:4]), int(k[5:]), 1).strftime("%b")}</text>')
    return card(w, h, t, "".join(out), "Contributions · last 12 months", f"{fmt(d['contributions'])} total")


# ------------------------------------------------------------------ README

def update_readme(recent):
    path = os.path.join(ROOT, "README.md")
    text = open(path, encoding="utf-8").read()
    block = "\n".join(f"- {u}" for u in recent) if recent else "- (まだありません)"
    new = re.sub(r"(<!--PRS:START-->).*?(<!--PRS:END-->)", lambda m: f"{m.group(1)}\n{block}\n{m.group(2)}", text, flags=re.S)
    if new != text:
        open(path, "w", encoding="utf-8", newline="\n").write(new)


def main():
    demo = "--demo" in sys.argv
    if demo:
        d = demo_data()
    else:
        token, login = os.environ.get("GITHUB_TOKEN"), os.environ.get("LOGIN")
        if not token or not login:
            raise SystemExit("GITHUB_TOKEN と LOGIN(GitHub のユーザー名)を環境変数に入れてください")
        d = collect(token, login)
    os.makedirs(ASSETS, exist_ok=True)
    for name, t in THEMES.items():
        for fn, svg in (("stats", stats_svg), ("languages", languages_svg), ("activity", activity_svg)):
            with open(os.path.join(ASSETS, f"{fn}-{name}.svg"), "w", encoding="utf-8", newline="\n") as f:
                f.write(svg(d, t))
    update_readme(d["recent"])
    print(f"ok: repos={d['repos']} prs={d['prs']} merged={d['merged']} commits={d['commits']} recent={len(d['recent'])}")


if __name__ == "__main__":
    main()

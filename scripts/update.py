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
    import random
    rnd = random.Random(7)
    for i in range(364, -1, -1):
        day = today - dt.timedelta(days=i)
        busy = 0.3 + 0.45 * (1 if (i // 30) % 3 else 0.3)
        n = 0 if rnd.random() > busy else int(rnd.expovariate(0.25)) + 1
        if i < 9:
            n = max(n, 1)
        days.append((day.isoformat(), n))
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
# 方針: 装飾は最小限。アクセントは青1色(濃淡のみ)。全カード幅 1000 × 高さ 310 に統一。

THEMES = {
    "dark": dict(bg="#0b0f16", line="#1f2733", text="#e9eef5", muted="#8793a6", faint="#566173",
                 accent="#4c9aff", cells=["#131a25", "#13305a", "#1c5bb0", "#2f86ee", "#74b7ff"],
                 ramp=["#74b7ff", "#4c9aff", "#2f7fe0", "#2a68b8", "#27528f", "#243f6c", "#223250"]),
    "light": dict(bg="#ffffff", line="#e3e8ef", text="#0f1722", muted="#586274", faint="#98a2b3",
                  accent="#1d6fe0", cells=["#edf1f6", "#cfe3fb", "#8fc0f6", "#3b8fe8", "#0c4fb0"],
                  ramp=["#0c4fb0", "#1d6fe0", "#3b8fe8", "#6aaaf0", "#98c4f5", "#c0daf9", "#dbe9fc"]),
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Inter','Noto Sans JP','Hiragino Sans','Yu Gothic UI',sans-serif"
W, H = 1000, 310


def esc(s):
    return html.escape(str(s), quote=True)


def fmt(n):
    n = int(n)
    return f"{n/1000:.1f}k" if n >= 10000 else f"{n:,}"


def frame(t, body, label):
    style = (f".t{{font-family:{FONT};fill:{t['text']}}}"
             f".m{{font-family:{FONT};fill:{t['muted']}}}"
             f".f{{font-family:{FONT};fill:{t['faint']}}}"
             f".k{{font-family:{FONT};fill:{t['faint']};font-size:11px;letter-spacing:.14em}}"
             f".n{{font-family:{FONT};fill:{t['text']};font-weight:600;letter-spacing:-.03em}}")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{esc(label)}">'
            f'<style>{style}</style>'
            f'<rect x=".5" y=".5" width="{W-1}" height="{H-1}" rx="12" fill="{t["bg"]}" stroke="{t["line"]}"/>'
            f'{body}</svg>\n')


def head(t, label, right=""):
    s = (f'<rect x="40" y="38" width="6" height="6" fill="{t["accent"]}"/>'
         f'<text x="56" y="45" class="k">{esc(label.upper())}</text>')
    if right:
        s += f'<text x="{W-40}" y="45" text-anchor="end" class="f" font-size="12">{esc(right)}</text>'
    return s


def streaks(days):
    best = run = 0
    for _, n in days:
        run = run + 1 if n > 0 else 0
        best = max(best, run)
    cur = 0
    for i, (_, n) in enumerate(reversed(days)):
        if n > 0:
            cur += 1
        elif i == 0:
            continue
        else:
            break
    return cur, best


def blocks(t, x0, y0, seed):
    """右側の飾り: ブロックを積んだようなドット絵"""
    import random
    rnd = random.Random(seed)
    s, cols, rows, size, gap = [], 14, 8, 15, 3
    for c in range(cols):
        height = max(1, min(rows, int(rows * (0.2 + 0.8 * (c / (cols - 1)) ** 1.3) + rnd.randint(-1, 1))))
        for r in range(height):
            lv = min(4, 1 + int((r / rows) * 4 + rnd.random() * 1.2))
            x = x0 + c * (size + gap)
            y = y0 + (rows - 1 - r) * (size + gap)
            s.append(f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="2" fill="{t["cells"][lv]}"/>')
    return "".join(s)


def hero_svg(d, t):
    bw = 14 * 18 - 3
    body = (head(t, "Profile", f"github.com/{d['login']}")
            + f'<text x="38" y="172" class="n" font-size="64">{esc(d["name"])}</text>'
            + f'<text x="40" y="214" class="m" font-size="18">Minecraft mod &amp; plugin developer</text>'
            + f'<text x="40" y="242" class="f" font-size="14">Fabric  ·  Paper  ·  Forge  —  since {esc(d["since"])}</text>'
            + blocks(t, W - 40 - bw, 118, d["login"]))
    return frame(t, body, f'{d["name"]} profile')


def stats_svg(d, t):
    cur, best = streaks(d["days"])
    items = [("Repositories", fmt(d["repos"])), ("Stars", fmt(d["stars"])), ("Commits", fmt(d["commits"])),
             ("Pull requests", fmt(d["prs"])), ("Merged OSS", fmt(d["merged"])), ("Streak", f"{cur}d")]
    colw = (W - 80) / len(items)
    out = [head(t, "GitHub", "last 12 months · public")]
    for i, (label, val) in enumerate(items):
        x = 40 + i * colw
        if i:
            out.append(f'<line x1="{x:.1f}" y1="130" x2="{x:.1f}" y2="226" stroke="{t["line"]}"/>')
        px = x + (0 if i == 0 else 24)
        out.append(f'<text x="{px:.1f}" y="190" class="n" font-size="46">{esc(val)}</text>'
                   f'<text x="{px:.1f}" y="218" class="m" font-size="13.5">{esc(label)}</text>')
    out.append(f'<text x="{W-40}" y="272" text-anchor="end" class="f" font-size="12">longest streak {best} days  ·  open OSS PRs {d["open"]}</text>')
    return frame(t, "".join(out), "GitHub stats")


def languages_svg(d, t):
    langs = sorted(d["languages"].items(), key=lambda kv: -kv[1]["size"])
    total = sum(v["size"] for _, v in langs) or 1
    rows = [(n, v["size"]) for n, v in langs[:7]]
    rest = sum(v["size"] for _, v in langs[7:])
    if rest:
        rows = rows[:6] + [("Other", sum(s for _, s in rows[6:]) + rest)]
    if not rows:
        rows = [("—", 1)]
    cols_c = [t["ramp"][min(i, len(t["ramp"]) - 1)] for i in range(len(rows))]
    bar_y, bar_h, bw = 96, 14, W - 80
    out = [head(t, "Languages", "share of code · public repositories"),
           f'<clipPath id="bar"><rect x="40" y="{bar_y}" width="{bw}" height="{bar_h}" rx="7"/></clipPath><g clip-path="url(#bar)">']
    x = 40.0
    for (n, s), c in zip(rows, cols_c):
        w = bw * s / total
        out.append(f'<rect x="{x:.1f}" y="{bar_y}" width="{w+0.6:.1f}" height="{bar_h}" fill="{c}"/>')
        x += w
    out.append("</g>")
    colw = bw / 4
    for i, ((n, s), c) in enumerate(zip(rows, cols_c)):
        cx = 40 + (i % 4) * colw
        cy = 190 + (i // 4) * 78
        out.append(f'<rect x="{cx:.1f}" y="{cy-34}" width="3" height="48" rx="1.5" fill="{c}"/>'
                   f'<text x="{cx+16:.1f}" y="{cy-6}" class="n" font-size="32">{100*s/total:.1f}<tspan font-size="16" class="m" font-weight="400">%</tspan></text>'
                   f'<text x="{cx+16:.1f}" y="{cy+14}" class="m" font-size="13.5">{esc(n)}</text>')
    return frame(t, "".join(out), "Top languages")


def activity_svg(d, t):
    days = d["days"][-364:]
    first = dt.date.fromisoformat(days[0][0])
    pad = (first.weekday() + 1) % 7
    cells = [None] * pad + days
    cols = (len(cells) + 6) // 7
    size, gap = 13, 4
    gw = cols * (size + gap) - gap
    left = (W - gw) // 2
    topy = 156
    vals = sorted(n for _, n in days if n > 0)
    q = [vals[min(len(vals) - 1, int(len(vals) * p))] for p in (.25, .5, .75)] if vals else [1, 2, 3]

    def level(n):
        return 0 if n <= 0 else 1 + sum(n > x for x in q)

    cur, best = streaks(days)
    out = [head(t, "Activity", "last 52 weeks"),
           f'<text x="40" y="98" class="n" font-size="38">{fmt(d["contributions"])}'
           f'<tspan class="m" font-size="14" font-weight="400" letter-spacing="0">  contributions</tspan></text>',
           f'<text x="{W-40}" y="96" text-anchor="end" class="n" font-size="22">{cur}<tspan class="m" font-size="13" font-weight="400"> d</tspan>'
           f'<tspan class="m" font-size="12" font-weight="400" letter-spacing="0">  current</tspan></text>',
           f'<text x="{W-200}" y="96" text-anchor="end" class="n" font-size="22">{best}<tspan class="m" font-size="13" font-weight="400"> d</tspan>'
           f'<tspan class="m" font-size="12" font-weight="400" letter-spacing="0">  longest</tspan></text>']
    seen = set()
    for i, c in enumerate(cells):
        if c is None:
            continue
        col, row = divmod(i, 7)
        x = left + col * (size + gap)
        y = topy + row * (size + gap)
        date, n = c
        out.append(f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="2.5" fill="{t["cells"][level(n)]}"><title>{date}: {n}</title></rect>')
        if date[8:10] <= "07" and date[:7] not in seen and row == 0:
            seen.add(date[:7])
            out.append(f'<text x="{x}" y="{topy-10}" class="f" font-size="11">{dt.date.fromisoformat(date).strftime("%b")}</text>')
    ly = topy + 7 * (size + gap) + 10
    lx = left + gw - (5 * (size + 3) + 62)
    out.append(f'<text x="{lx}" y="{ly+10}" class="f" font-size="11">Less</text>')
    for i in range(5):
        out.append(f'<rect x="{lx+30+i*(size+3)}" y="{ly}" width="{size}" height="{size}" rx="2.5" fill="{t["cells"][i]}"/>')
    out.append(f'<text x="{lx+30+5*(size+3)+4}" y="{ly+10}" class="f" font-size="11">More</text>')
    return frame(t, "".join(out), "Contribution activity")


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
        for fn, svg in (("hero", hero_svg), ("stats", stats_svg), ("languages", languages_svg), ("activity", activity_svg)):
            with open(os.path.join(ASSETS, f"{fn}-{name}.svg"), "w", encoding="utf-8", newline="\n") as f:
                f.write(svg(d, t))
    update_readme(d["recent"])
    print(f"ok: repos={d['repos']} prs={d['prs']} merged={d['merged']} commits={d['commits']} recent={len(d['recent'])}")


if __name__ == "__main__":
    main()

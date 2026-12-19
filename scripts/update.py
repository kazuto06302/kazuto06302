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
import math

THEMES = {
    "dark": dict(bg0="#0b0f17", bg1="#111827", panel="#ffffff08", line="#ffffff16", text="#f3f4f6",
                 muted="#9ca3af", faint="#6b7280", a="#60a5fa", b="#a78bfa", c="#f472b6",
                 cell0="#1f2937", glow="0.45"),
    "light": dict(bg0="#ffffff", bg1="#f8fafc", panel="#0f172a06", line="#0f172a14", text="#0f172a",
                  muted="#475569", faint="#94a3b8", a="#2563eb", b="#7c3aed", c="#db2777",
                  cell0="#e5e7eb", glow="0.14"),
}
FONT = "ui-sans-serif,-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans JP','Hiragino Sans','Yu Gothic UI',sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

# 16x16 の線アイコン(stroke で描く)
ICONS = {
    "repo": "M3.5 2.5h8a1 1 0 0 1 1 1v9h-8a1.5 1.5 0 0 1 0-3h8M3.5 2.5v8.5",
    "star": "M8 1.8l1.9 3.9 4.3.6-3.1 3 .7 4.3L8 11.6l-3.8 2 .7-4.3-3.1-3 4.3-.6z",
    "commit": "M1.5 8h3.3M11.2 8h3.3M8 5.2a2.8 2.8 0 1 1 0 5.6 2.8 2.8 0 0 1 0-5.6z",
    "pr": "M4.5 5v6M4.5 2.2a1.4 1.4 0 1 1 0 2.8 1.4 1.4 0 0 1 0-2.8zM4.5 11a1.4 1.4 0 1 1 0 2.8 1.4 1.4 0 0 1 0-2.8zM11.5 11a1.4 1.4 0 1 1 0 2.8 1.4 1.4 0 0 1 0-2.8zM11.5 11V6.5a2 2 0 0 0-2-2H7.5M9 3l-1.5 1.5L9 6",
    "merge": "M4.5 5v6M4.5 2.2a1.4 1.4 0 1 1 0 2.8 1.4 1.4 0 0 1 0-2.8zM4.5 11a1.4 1.4 0 1 1 0 2.8 1.4 1.4 0 0 1 0-2.8zM11.5 8.6a1.4 1.4 0 1 1 0 2.8 1.4 1.4 0 0 1 0-2.8zM4.5 5.5c0 3 2.6 4.5 5.6 4.5",
    "flame": "M8 14.5c2.8 0 4.5-1.9 4.5-4.4 0-2.7-2.2-4-2.8-6.6-1.5 1.2-1.9 2.6-1.7 3.9C7 6.6 6.3 5 6.4 3 4.4 4.6 3.5 7.3 3.5 10.1c0 2.5 1.7 4.4 4.5 4.4z",
}


def esc(s):
    return html.escape(str(s), quote=True)


def fmt(n):
    n = int(n)
    return f"{n/1000:.1f}k" if n >= 10000 else f"{n:,}"


def frame(w, h, t, body, label, defs=""):
    """共通の外枠: 角丸・縦グラデーション・右上のほのかな光"""
    style = (
        f".t{{font-family:{FONT};fill:{t['text']}}}"
        f".m{{font-family:{FONT};fill:{t['muted']}}}"
        f".f{{font-family:{FONT};fill:{t['faint']}}}"
        f".n{{font-family:{FONT};font-weight:700;letter-spacing:-0.02em;fill:{t['text']}}}"
        ".in{opacity:0;animation:in .7s ease-out forwards}"
        "@keyframes in{from{opacity:0}to{opacity:1}}"
        "@media (prefers-reduced-motion:reduce){.in{animation:none;opacity:1}}"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(label)}">\n'
        "<defs>"
        f'<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t["bg1"]}"/><stop offset="1" stop-color="{t["bg0"]}"/></linearGradient>'
        f'<linearGradient id="ac" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{t["a"]}"/><stop offset=".55" stop-color="{t["b"]}"/><stop offset="1" stop-color="{t["c"]}"/></linearGradient>'
        f'<radialGradient id="glow" cx="1" cy="0" r="0.9"><stop offset="0" stop-color="{t["b"]}" stop-opacity="{t["glow"]}"/><stop offset="1" stop-color="{t["b"]}" stop-opacity="0"/></radialGradient>'
        f'<clipPath id="card"><rect width="{w}" height="{h}" rx="16"/></clipPath>'
        f"<style>{style}</style>{defs}</defs>\n"
        f'<g clip-path="url(#card)"><rect width="{w}" height="{h}" fill="url(#bg)"/><rect width="{w}" height="{h}" fill="url(#glow)"/></g>\n'
        f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="15.5" fill="none" stroke="{t["line"]}"/>\n'
        f"{body}\n</svg>\n"
    )


def title(x, y, text, sub=""):
    s = f'<text x="{x}" y="{y}" class="t" font-size="14" font-weight="600">{esc(text)}</text>'
    if sub:
        s += f'<text x="{x}" y="{y+18}" class="f" font-size="11.5">{esc(sub)}</text>'
    return s


def icon(name, x, y, color):
    return (f'<path transform="translate({x} {y})" d="{ICONS[name]}" fill="none" stroke="{color}" '
            'stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>')


def delay(i, step=0.06, base=0.0):
    return f' class="in" style="animation-delay:{base + i*step:.2f}s"'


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
            continue   # 今日がまだ 0 でも、昨日まで続いていれば続いている
        else:
            break
    busiest = max(days, key=lambda x: x[1]) if days else ("", 0)
    return cur, best, busiest


def hero_svg(d, t):
    w, h = 1000, 176
    langs = sorted(d["languages"].items(), key=lambda kv: -kv[1]["size"])[:4]
    chips, x = [], 40
    for i, (n, v) in enumerate(langs):
        cw = 30 + len(n) * 7.4
        chips.append(f'<g{delay(i, base=.3)}>'
                     f'<rect x="{x}" y="118" width="{cw:.0f}" height="28" rx="14" fill="{t["panel"]}" stroke="{t["line"]}"/>'
                     f'<circle cx="{x+14}" cy="132" r="4.5" fill="{v["color"]}"/>'
                     f'<text x="{x+24}" y="136.5" class="m" font-size="12.5">{esc(n)}</text></g>')
        x += cw + 8
    tx = w - 270
    body = (
        f'<g class="in"><text x="40" y="66" class="t" font-size="32" font-weight="800" letter-spacing="-0.02em">{esc(d["name"])}</text>'
        f'<text x="40" y="96" class="m" font-size="14.5">Minecraft mod &amp; plugin developer — Fabric · Paper · Forge</text></g>'
        + "".join(chips) +
        f'<g{delay(0, base=.15)}>'
        f'<rect x="{tx}" y="40" width="230" height="100" rx="12" fill="{t["panel"]}" stroke="{t["line"]}"/>'
        f'<circle cx="{tx+18}" cy="58" r="4.5" fill="#f87171"/><circle cx="{tx+32}" cy="58" r="4.5" fill="#fbbf24"/><circle cx="{tx+46}" cy="58" r="4.5" fill="#34d399"/>'
        f'<line x1="{tx}" y1="72" x2="{tx+230}" y2="72" stroke="{t["line"]}"/>'
        f'<text x="{tx+16}" y="94" font-family="{MONO}" font-size="12.5" fill="{t["faint"]}">$ <tspan fill="{t["text"]}">whoami</tspan></text>'
        f'<text x="{tx+16}" y="114" font-family="{MONO}" font-size="12.5" font-weight="700" fill="url(#ac)">@{esc(d["login"])}</text>'
        f'<text x="{tx+16}" y="130" font-family="{MONO}" font-size="11" fill="{t["faint"]}"># since {esc(d["since"])}</text></g>'
        f'<rect x="40" y="158" width="140" height="3" rx="1.5" fill="url(#ac)"/>'
    )
    return frame(w, h, t, body, f'{d["name"]} — profile')


def stats_svg(d, t):
    w, h = 492, 248
    cur, best, _ = streaks(d["days"])
    items = [("repo", "Repositories", d["repos"], t["a"]),
             ("star", "Stars earned", d["stars"], "#f5b301"),
             ("commit", "Commits · 1y", d["commits"], t["b"]),
             ("pr", "Pull requests", d["prs"], t["a"]),
             ("merge", "Merged OSS PRs", d["merged"], "#22c55e"),
             ("flame", "Current streak", f'{cur} d', "#f97316")]
    out = [title(28, 42, "Overview", f"public activity · best streak {best} days")]
    for i, (ic, label, val, col) in enumerate(items):
        x = 28 + (i % 3) * 148
        y = 80 + (i // 3) * 78
        v = val if isinstance(val, str) else fmt(val)
        out.append(f'<g{delay(i)}>'
                   f'<rect x="{x}" y="{y}" width="138" height="68" rx="12" fill="{t["panel"]}" stroke="{t["line"]}"/>'
                   f'<rect x="{x+12}" y="{y+12}" width="26" height="26" rx="8" fill="{col}" fill-opacity=".15"/>'
                   + icon(ic, x + 17, y + 17, col) +
                   f'<text x="{x+48}" y="{y+33}" class="n" font-size="22">{esc(v)}</text>'
                   f'<text x="{x+12}" y="{y+56}" class="m" font-size="11.5">{esc(label)}</text></g>')
    return frame(w, h, t, "".join(out), "GitHub overview")


def languages_svg(d, t):
    w, h = 492, 248
    langs = sorted(d["languages"].items(), key=lambda kv: -kv[1]["size"])
    total = sum(v["size"] for _, v in langs) or 1
    rows = [(n, v["size"], v["color"]) for n, v in langs[:5]]
    rest = sum(v["size"] for _, v in langs[5:])
    if rest:
        rows.append(("Other", rest, t["faint"]))
    if not rows:
        rows = [("—", 1, t["faint"])]
    cx, cy, r, sw = 100, 150, 56, 15
    circ = 2 * math.pi * r
    arcs, off = [], 0.0
    gap = 2.5 if len(rows) > 1 else 0.0
    for i, (n, s, c) in enumerate(rows):
        L = circ * s / total
        arcs.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{c}" stroke-width="{sw}" stroke-linecap="butt" '
                    f'stroke-dasharray="{max(.1, L-gap):.2f} {circ:.2f}" stroke-dashoffset="{-off:.2f}" '
                    f'transform="rotate(-90 {cx} {cy})"{delay(i)}/>')
        off += L
    top = rows[0]
    center = (f'<text x="{cx}" y="{cy+4}" text-anchor="middle" class="n" font-size="22">{100*top[1]/total:.0f}%</text>'
              f'<text x="{cx}" y="{cy+22}" text-anchor="middle" class="m" font-size="11.5">{esc(top[0])}</text>')
    legend = []
    for i, (n, s, c) in enumerate(rows):
        y = 92 + i * 26
        pct = 100 * s / total
        legend.append(f'<g{delay(i, base=.1)}>'
                      f'<rect x="196" y="{y-9}" width="10" height="10" rx="3" fill="{c}"/>'
                      f'<text x="214" y="{y}" class="t" font-size="12.5">{esc(n)}</text>'
                      f'<rect x="316" y="{y-6}" width="104" height="5" rx="2.5" fill="{t["line"]}"/>'
                      f'<rect x="316" y="{y-6}" width="{max(3, 1.04*pct):.1f}" height="5" rx="2.5" fill="{c}"/>'
                      f'<text x="464" y="{y}" text-anchor="end" class="m" font-size="11.5" font-family="{MONO}">{pct:.1f}%</text></g>')
    body = (title(28, 42, "Languages", "by code size · public repos")
            + f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{t["line"]}" stroke-width="{sw}"/>'
            + "".join(arcs) + center + "".join(legend))
    return frame(w, h, t, body, "Top languages")


def activity_svg(d, t):
    days = d["days"][-364:]
    first = dt.date.fromisoformat(days[0][0])
    pad = (first.weekday() + 1) % 7   # 日曜はじまりの列にそろえる
    cells = [None] * pad + days
    cols = (len(cells) + 6) // 7
    size, gap = 13, 4
    left, topy = 58, 92
    w = 1000
    left = (w - cols * (size + gap) + gap) // 2 + 14
    h = topy + 7 * (size + gap) + 50
    vals = sorted(n for _, n in days if n > 0)
    q = [vals[min(len(vals) - 1, int(len(vals) * p))] for p in (.25, .5, .75)] if vals else [1, 2, 3]
    ops = ["1", ".3", ".52", ".76", "1"]

    def level(n):
        return 0 if n <= 0 else 1 + sum(n > x for x in q)

    out, seen = [], set()
    for i, c in enumerate(cells):
        if c is None:
            continue
        col, row = divmod(i, 7)
        x = left + col * (size + gap)
        y = topy + row * (size + gap)
        date, n = c
        lv = level(n)
        fill = t["cell0"] if lv == 0 else "url(#hm)"
        out.append(f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="3.5" fill="{fill}" fill-opacity="{ops[lv]}"><title>{date} · {n}</title></rect>')
        if date[8:10] <= "07" and date[:7] not in seen and row == 0 or (date[8:10] <= "07" and date[:7] not in seen and i == pad):
            seen.add(date[:7])
            out.append(f'<text x="{x}" y="{topy-12}" class="f" font-size="11">{dt.date.fromisoformat(date).strftime("%b")}</text>')
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        out.append(f'<text x="{left-10}" y="{topy + row*(size+gap) + 10}" text-anchor="end" class="f" font-size="10.5">{name}</text>')
    gw = cols * (size + gap) - gap
    ly = topy + 7 * (size + gap) + 16
    lx = left + gw - (5 * (size + 3) + 66)
    out.append(f'<text x="{lx}" y="{ly+10}" class="f" font-size="11">Less</text>')
    for i, op in enumerate(ops):
        fill = t["cell0"] if i == 0 else t["b"]
        out.append(f'<rect x="{lx+32+i*(size+3)}" y="{ly}" width="{size}" height="{size}" rx="3.5" fill="{fill}" fill-opacity="{op}"/>')
    out.append(f'<text x="{lx+32+5*(size+3)+4}" y="{ly+10}" class="f" font-size="11">More</text>')
    cur, best, busiest = streaks(days)
    chips = [("flame", f"{cur}-day streak", "#f97316"), ("star", f"longest {best} days", "#f5b301")]
    if busiest[1]:
        chips.append(("commit", f"busiest {busiest[0]} · {busiest[1]}", t["b"]))
    cx = left
    for i, (ic, txt, col) in enumerate(chips):
        cw = 36 + len(txt) * 6.6
        out.append(f'<g{delay(i, base=.2)}><rect x="{cx}" y="{ly-6}" width="{cw:.0f}" height="26" rx="13" fill="{t["panel"]}" stroke="{t["line"]}"/>'
                   + icon(ic, cx + 9, ly - 1, col) +
                   f'<text x="{cx+30}" y="{ly+11}" class="m" font-size="11.5">{esc(txt)}</text></g>')
        cx += cw + 8
    summary = (f'<text x="{w-28}" y="44" text-anchor="end" class="n" font-size="22">{fmt(d["contributions"])}</text>'
               f'<text x="{w-28}" y="62" text-anchor="end" class="f" font-size="11.5">contributions in the last year</text>')
    body = (title(28, 42, "Contribution activity", "last 52 weeks") + summary
            + '<g class="in" style="animation-delay:.1s">' + "".join(out) + "</g>")
    # 草の色: 左(過去)から右(最近)へ、青 → 紫 → ピンクに流れる
    hm = (f'<linearGradient id="hm" gradientUnits="userSpaceOnUse" x1="{left}" y1="0" x2="{left+gw}" y2="0">'
          f'<stop offset="0" stop-color="{t["a"]}"/><stop offset=".55" stop-color="{t["b"]}"/><stop offset="1" stop-color="{t["c"]}"/></linearGradient>')
    return frame(w, h, t, body, "Contribution activity", hm)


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

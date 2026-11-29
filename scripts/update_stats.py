#!/usr/bin/env python3
"""Generate assets/hackatime.svg and assets/github-stats.svg from live data.

Runs in GitHub Actions (see .github/workflows/update-stats.yml). Standard library
only, no JavaScript. If a fetch fails, the previous SVG is left untouched.

Environment variables:
  GH_USER          GitHub username                (default: atharva049)
  HACKATIME_USER   Hackatime username              (default: same as GH_USER)
  HACKATIME_DAYS   Days of history, 0 = all time  (default: 30)
  GH_TOKEN         Token for the GitHub GraphQL API (Actions provides GITHUB_TOKEN)

Usage:
  python3 scripts/update_stats.py                # fetch live data
  python3 scripts/update_stats.py --placeholder  # write "awaiting first sync" cards
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.parse
import urllib.request
from html import escape

FONT = "ui-monospace,'JetBrains Mono','SFMono-Regular',Menlo,Consolas,'Liberation Mono',monospace"
ASSETS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets"))
UA = {"User-Agent": "profile-readme-stats"}

DEFS = (
    "<defs>"
    '<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">'
    '<stop offset="0" stop-color="#050816"/><stop offset="1" stop-color="#0a1130"/></linearGradient>'
    '<linearGradient id="acc" x1="0" y1="0" x2="1" y2="0">'
    '<stop offset="0" stop-color="#22d3ee"/><stop offset="0.55" stop-color="#3b82f6"/>'
    '<stop offset="1" stop-color="#8b5cf6"/></linearGradient>'
    "</defs>"
)


# ----------------------------------------------------------------------------
# Shared drawing helpers
# ----------------------------------------------------------------------------
def open_svg(w, h, title):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}">'
        f"<title>{escape(title)}</title>" + DEFS
    )


def frame(w, h, left, right):
    c = "#22d3ee"
    brackets = (
        f'<g fill="none" stroke="{c}" stroke-width="1.5" opacity="0.55">'
        f'<path d="M20 38 V20 H38"/><path d="M{w-38} 20 H{w-20} V38"/>'
        f'<path d="M20 {h-38} V{h-20} H38"/><path d="M{w-38} {h-20} H{w-20} V{h-38}"/></g>'
    )
    return (
        f'<rect width="{w}" height="{h}" rx="14" fill="url(#bg)"/>'
        f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="none" stroke="#1e293b"/>'
        + brackets
        + f'<text x="46" y="52" font-family="{FONT}" font-size="14" letter-spacing="2" fill="{c}">{escape(left)}</text>'
        + f'<text x="{w-46}" y="52" text-anchor="end" font-family="{FONT}" font-size="12" '
        f'letter-spacing="1" fill="#64748b">{escape(right)}</text>'
    )


def fmt_time(sec):
    sec = int(sec or 0)
    h, m = sec // 3600, (sec % 3600) // 60
    return f"{h}h {m}m" if h else f"{m}m"


def now_utc():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def centered_message(w, h, line1, line2):
    return (
        f'<text x="{w/2}" y="{h/2}" text-anchor="middle" font-family="{FONT}" font-size="26" '
        f'fill="url(#acc)" font-weight="700">{escape(line1)}'
        '<animate attributeName="opacity" values="1;0.45;1" dur="3s" repeatCount="indefinite"/></text>'
        f'<text x="{w/2}" y="{h/2+34}" text-anchor="middle" font-family="{FONT}" font-size="14" '
        f'fill="#64748b">{escape(line2)}</text>'
    )


# ----------------------------------------------------------------------------
# Hackatime card
# ----------------------------------------------------------------------------
def hackatime_svg(d):
    W, H = 1200, 360
    rng = (d or {}).get("range") or ("coding activity" if d else "awaiting first sync")
    s = [open_svg(W, H, "Hackatime coding statistics"), frame(W, H, "HACKATIME", rng.upper())]

    if d is None:
        s.append(centered_message(W, H, "Awaiting first sync", "Run the “Update stats” workflow from the Actions tab."))
    elif not d["languages"] and not d["total"]:
        s.append(centered_message(W, H, "No public coding activity found",
                                  "Make your Hackatime profile public, then re-run the workflow."))
    else:
        s.append(
            f'<text x="46" y="170" font-family="{FONT}" font-size="58" font-weight="700" fill="url(#acc)">'
            f"{escape(fmt_time(d['total']))}</text>"
            f'<text x="46" y="202" font-family="{FONT}" font-size="14" fill="#94a3b8">total coding time</text>'
        )
        if d.get("daily_average"):
            s.append(
                f'<text x="46" y="282" font-family="{FONT}" font-size="30" font-weight="700" fill="#e2e8f0">'
                f"{escape(fmt_time(d['daily_average']))}</text>"
                f'<text x="46" y="308" font-family="{FONT}" font-size="14" fill="#94a3b8">daily average</text>'
            )
        s.append('<path d="M410 90 V310" stroke="#1e293b" stroke-width="1"/>')
        langs = d["languages"][:5]
        top = max((l["seconds"] for l in langs), default=0) or 1
        colors = ["#22d3ee", "#3b82f6", "#8b5cf6", "#38bdf8", "#a78bfa"]
        track = 700
        for i, l in enumerate(langs):
            y = 100 + i * 48
            w = max(6.0, l["seconds"] / top * track)
            col = colors[i % len(colors)]
            kt = f"0;{i * 0.06:.2f};1"
            s.append(
                f'<text x="450" y="{y}" font-family="{FONT}" font-size="15" fill="#e2e8f0">{escape(l["name"])}</text>'
                f'<text x="1154" y="{y}" text-anchor="end" font-family="{FONT}" font-size="14" fill="#94a3b8">'
                f"{escape(fmt_time(l['seconds']))}  ·  {l['percent']:.1f}%</text>"
                f'<rect x="450" y="{y+10}" width="{track}" height="8" rx="4" fill="#0f1a33"/>'
                f'<rect x="450" y="{y+10}" width="{w:.1f}" height="8" rx="4" fill="{col}">'
                f'<animate attributeName="width" values="0;0;{w:.1f}" keyTimes="{kt}" dur="1.8s" fill="freeze"/></rect>'
            )
    s.append(
        f'<text x="46" y="{H-24}" font-family="{FONT}" font-size="11" fill="#475569">source: hackatime.hackclub.com</text>'
        f'<text x="{W-46}" y="{H-24}" text-anchor="end" font-family="{FONT}" font-size="11" fill="#475569">'
        f'{"synced " + now_utc() if d else "no data yet"}</text></svg>'
    )
    return "".join(s)


def fetch_hackatime(user, days):
    q = {"features": "languages"}
    if days > 0:
        q["start_date"] = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    url = (
        "https://hackatime.hackclub.com/api/v1/users/"
        + urllib.parse.quote(user)
        + "/stats?"
        + urllib.parse.urlencode(q)
    )
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        payload = json.load(r)
    data = payload.get("data", payload) if isinstance(payload, dict) else {}
    langs = []
    for l in data.get("languages") or []:
        sec = l.get("total_seconds") or l.get("seconds") or 0
        langs.append({"name": str(l.get("name") or "Unknown"), "seconds": float(sec), "percent": l.get("percent")})
    langs.sort(key=lambda x: x["seconds"], reverse=True)
    total = float(data.get("total_seconds") or sum(l["seconds"] for l in langs))
    for l in langs:
        if l["percent"] is None:
            l["percent"] = (l["seconds"] / total * 100) if total else 0.0
        l["percent"] = float(l["percent"])
    return {
        "total": total,
        "daily_average": data.get("daily_average"),
        "languages": langs,
        "range": data.get("human_readable_range") or "",
    }


# ----------------------------------------------------------------------------
# GitHub contributions card
# ----------------------------------------------------------------------------
LEVEL_COLORS = ["#101a38", "#155e75", "#0891b2", "#3b82f6", "#8b5cf6"]


def level_fn(counts):
    nz = sorted(c for c in counts if c > 0)
    if not nz:
        return lambda c: 0

    def q(p):
        return nz[min(len(nz) - 1, int(len(nz) * p))]

    t1, t2, t3 = q(0.25), q(0.5), q(0.75)

    def lv(c):
        if c <= 0:
            return 0
        if c <= t1:
            return 1
        if c <= t2:
            return 2
        if c <= t3:
            return 3
        return 4

    return lv


def streaks(seq):
    best = run = 0
    for c in seq:
        run = run + 1 if c > 0 else 0
        best = max(best, run)
    tail = list(seq)
    if tail and tail[-1] == 0:  # today may not have contributions yet
        tail = tail[:-1]
    cur = 0
    for c in reversed(tail):
        if c > 0:
            cur += 1
        else:
            break
    return cur, best


def github_svg(d):
    W, H = 1200, 400
    s = [open_svg(W, H, "GitHub contribution statistics"),
         frame(W, H, "GITHUB CONTRIBUTIONS", "PAST YEAR" if d else "AWAITING FIRST SYNC")]

    metrics = [("contributions", "contributions"), ("commits", "commits"), ("prs", "pull requests"),
               ("issues", "issues"), ("reviews", "reviews")]
    tw, gap = 210, 18
    x0 = (W - (5 * tw + 4 * gap)) / 2
    for i, (key, label) in enumerate(metrics):
        x = x0 + i * (tw + gap)
        val = f"{d[key]:,}" if d else "–"
        s.append(
            f'<rect x="{x:.0f}" y="76" width="{tw}" height="84" rx="10" fill="#070b1a" stroke="#1e293b"/>'
            f'<text x="{x+20:.0f}" y="106" font-family="{FONT}" font-size="12" letter-spacing="1" fill="#64748b">{label}</text>'
            f'<text x="{x+20:.0f}" y="143" font-family="{FONT}" font-size="34" font-weight="700" fill="url(#acc)">{val}</text>'
        )

    weeks = d["weeks"][-53:] if d else [[(w, 0) for w in range(7)] for _ in range(53)]
    lv = level_fn([c for wk in weeks for _, c in wk])
    gx = (W - len(weeks) * 20 + 4) / 2
    gy = 190
    for i, wk in enumerate(weeks):
        cells = "".join(
            f'<rect x="{gx + i * 20:.0f}" y="{gy + wd * 20}" width="16" height="16" rx="3" fill="{LEVEL_COLORS[lv(c)]}"/>'
            for wd, c in wk
        )
        s.append(
            f'<g opacity="0"><animate attributeName="opacity" from="0" to="1" begin="{i * 0.03:.2f}s" dur="0.5s" fill="freeze"/>'
            f"{cells}</g>"
        )

    if d:
        cur, best = streaks([c for wk in weeks for _, c in wk])
        note = f"current streak {cur}d  |  longest streak {best}d (past year)  |  synced {now_utc()}"
    else:
        note = "awaiting first sync  |  run the “Update stats” workflow from the Actions tab"
    s.append(f'<text x="{gx:.0f}" y="{H-30}" font-family="{FONT}" font-size="12" fill="#64748b">{escape(note)}</text>')

    lx = W - 46 - 200
    leg = f'<text x="{lx}" y="{H-30}" font-family="{FONT}" font-size="11" fill="#64748b">less</text>'
    for k, col in enumerate(LEVEL_COLORS):
        leg += f'<rect x="{lx + 36 + k * 18}" y="{H-41}" width="14" height="14" rx="3" fill="{col}"/>'
    leg += f'<text x="{lx + 36 + 5 * 18 + 6}" y="{H-30}" font-family="{FONT}" font-size="11" fill="#64748b">more</text>'
    s.append(leg + "</svg>")
    return "".join(s)


GQL = """
query($login:String!){ user(login:$login){
  contributionsCollection{
    totalCommitContributions totalIssueContributions
    totalPullRequestContributions totalPullRequestReviewContributions
    contributionCalendar{ totalContributions weeks{ contributionDays{ contributionCount weekday } } }
  } } }
"""


def fetch_github(user, token):
    if not token:
        raise RuntimeError("GH_TOKEN / GITHUB_TOKEN is not set")
    body = json.dumps({"query": GQL, "variables": {"login": user}}).encode()
    headers = dict(UA, **{"Authorization": f"bearer {token}", "Content-Type": "application/json"})
    req = urllib.request.Request("https://api.github.com/graphql", data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if payload.get("errors") or not (payload.get("data") or {}).get("user"):
        raise RuntimeError(f"GraphQL error: {payload.get('errors') or 'user not found'}")
    cc = payload["data"]["user"]["contributionsCollection"]
    cal = cc["contributionCalendar"]
    weeks = [[(d["weekday"], d["contributionCount"]) for d in wk["contributionDays"]] for wk in cal["weeks"]]
    return {
        "contributions": cal["totalContributions"],
        "commits": cc["totalCommitContributions"],
        "prs": cc["totalPullRequestContributions"],
        "issues": cc["totalIssueContributions"],
        "reviews": cc["totalPullRequestReviewContributions"],
        "weeks": weeks,
    }


# ----------------------------------------------------------------------------
def write(name, content):
    os.makedirs(ASSETS, exist_ok=True)
    path = os.path.join(ASSETS, name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(content)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--placeholder", action="store_true", help="write empty 'awaiting sync' cards")
    args = ap.parse_args()

    gh_user = os.environ.get("GH_USER", "atharva049")
    hk_user = os.environ.get("HACKATIME_USER", gh_user)
    days = int(os.environ.get("HACKATIME_DAYS", "30"))
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN", "")

    if args.placeholder:
        write("github-stats.svg", github_svg(None))
        write("hackatime.svg", hackatime_svg(None))
        return 0

    ok = 0
    try:
        write("github-stats.svg", github_svg(fetch_github(gh_user, token)))
        ok += 1
    except Exception as e:  # keep the previous SVG on failure
        print(f"GitHub stats failed: {e}", file=sys.stderr)
    try:
        write("hackatime.svg", hackatime_svg(fetch_hackatime(hk_user, days)))
        ok += 1
    except Exception as e:
        print(f"Hackatime stats failed: {e}", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

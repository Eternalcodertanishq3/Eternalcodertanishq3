#!/usr/bin/env python3
"""Builds README.md and assets/*.svg from live data. Standard library only."""
import json, os, re, sys, time, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape
import wow, reef, ui

ROOT = Path(__file__).resolve().parent.parent
IST = timezone(timedelta(hours=5, minutes=30))
SKIP_LANGS = {"HTML", "CSS", "Jupyter Notebook"}

# ---------------- data ----------------
def http(url, body=None, token=None):
    headers = {"User-Agent": "profile-builder", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers=headers)
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))

def graphql(query, variables, token):
    res = http("https://api.github.com/graphql", {"query": query, "variables": variables}, token)
    if res.get("errors") or not res.get("data"):
        raise RuntimeError(f"GraphQL failed: {res.get('errors')}")
    return res["data"]

MAIN = """query($u:String!){ user(login:$u){
  contributionsCollection{ totalCommitContributions totalPullRequestContributions
    totalIssueContributions totalPullRequestReviewContributions
    contributionCalendar{ weeks{ contributionDays{ date contributionCount } } } }
  repositories(first:100, ownerAffiliations:OWNER, privacy:PUBLIC, isFork:false,
               orderBy:{field:PUSHED_AT,direction:DESC}){ nodes{
    name description url stargazerCount pushedAt primaryLanguage{name}
    languages(first:12){ edges{ size node{name} } }
    releases(first:1, orderBy:{field:CREATED_AT,direction:DESC}){ nodes{ tagName url publishedAt isDraft } }
    defaultBranchRef{ target{ ... on Commit{ history(first:8){ nodes{
      messageHeadline url committedDate author{ user{login} } } } } } }
  } } } }"""

CI = """query($u:String!,$r:String!){ repository(owner:$u,name:$r){ defaultBranchRef{ target{ ... on Commit{
  checkSuites(first:30){ nodes{ conclusion workflowRun{ workflow{name} } } } } } } } }"""

def ci_status(user, repo, token):
    """Best effort: returns None (shows nothing) rather than guessing."""
    try:
        nodes = graphql(CI, {"u": user, "r": repo}, token)["repository"]["defaultBranchRef"]["target"]["checkSuites"]["nodes"]
        runs = [n["conclusion"] for n in nodes if n["workflowRun"]
                and re.search(r"\bci\b|test", n["workflowRun"]["workflow"]["name"], re.I)]
        if any(c in ("FAILURE", "TIMED_OUT") for c in runs):
            return "failing"
        return "passing" if runs and all(c == "SUCCESS" for c in runs) else None
    except Exception as e:
        print(f"CI status skipped for {repo}: {e}", file=sys.stderr)
        return None

def pypi(name):
    d = http(f"https://pypi.org/pypi/{name}/json")
    v = d["info"]["version"]
    files = d["releases"].get(v) or []
    return {"name": name, "version": v, "url": f"https://pypi.org/project/{name}/",
            "date": files[0]["upload_time"][:10] if files else None}

def local_date(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(IST).date().isoformat()

def collect(cfg, token):
    user = cfg["user"]
    u = graphql(MAIN, {"u": user}, token)["user"]
    cc = u["contributionsCollection"]
    days = [(d["date"], d["contributionCount"])
            for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    repos, commits, releases = [], [], []
    for n in u["repositories"]["nodes"]:
        if n["name"].lower() == user.lower():
            continue
        repos.append({"name": n["name"], "desc": n["description"] or "", "url": n["url"],
            "stars": n["stargazerCount"], "pushed": local_date(n["pushedAt"]),
            "lang": (n["primaryLanguage"] or {}).get("name"),
            "langs": {e["node"]["name"]: e["size"] for e in n["languages"]["edges"]}, "ci": None})
        for r in n["releases"]["nodes"]:
            if not r["isDraft"] and r["publishedAt"]:
                releases.append({"repo": n["name"], "tag": r["tagName"], "url": r["url"], "date": local_date(r["publishedAt"])})
        history = ((n["defaultBranchRef"] or {}).get("target") or {}).get("history", {}).get("nodes", [])
        for c in history:
            if ((c["author"] or {}).get("user") or {}).get("login", "").lower() == user.lower():
                commits.append({"repo": n["name"], "msg": c["messageHeadline"], "url": c["url"], "at": c["committedDate"]})
    flagship = {p["repo"] for p in cfg["projects"]}
    for r in repos:
        if r["name"] in flagship:
            r["ci"] = ci_status(user, r["name"], token)
    return {"days": days, "repos": repos, "commits": commits, "releases": releases,
            "totals": {"Commits": cc["totalCommitContributions"], "Pull requests": cc["totalPullRequestContributions"],
                       "Issues": cc["totalIssueContributions"], "Code reviews": cc["totalPullRequestReviewContributions"]},
            "packages": [pypi(p) for p in cfg["packages"]]}

# ---------------- numbers ----------------
def nice(d):
    d = date.fromisoformat(d) if isinstance(d, str) else d
    return f"{d.day} {d:%b %Y}"

def stats(days, today):
    days = sorted((d, c) for d, c in days if d <= today)[-365:]
    if not days:
        raise RuntimeError("Empty contribution calendar")
    longest, run = (0, None, None), []
    for d, c in days:
        run = run + [d] if c else []
        if len(run) > longest[0]:
            longest = (len(run), run[0], run[-1])
    tail = days if days[-1][1] else days[:-1]   # today may simply not be over yet
    current = []
    for d, c in reversed(tail):
        if not c:
            break
        current.append(d)
    months, weekdays = {}, [0] * 7
    for d, c in days:
        months[d[:7]] = months.get(d[:7], 0) + c
        weekdays[date.fromisoformat(d).weekday()] += c
    return {"days": days, "total": sum(c for _, c in days), "active": sum(1 for _, c in days if c),
            "best": max(days, key=lambda x: x[1]), "longest": longest, "current": len(current),
            "since": current[-1] if current else None,
            "months": list(months.items())[-12:], "weekdays": weekdays}

# ---------------- drawing ----------------
THEMES = {
    "light": dict(bg="#FFFFFF", ink="#12162B", muted="#5A627D", line="#D9DEEE", blue="#2F46E0",
                  coral="#D9481F", mint="#087F5B", amber="#B87D00",
                  heat=["#EBEEF7", "#BFC8FA", "#8796F3", "#4F63E8", "#2130A8"]),
    "dark": dict(bg="#070A1F", ink="#EEF1FF", muted="#9AA3C0", line="#2A3154", blue="#7D91FF",
                 coral="#FF7A59", mint="#33D6A6", amber="#FFC247",
                 heat=["#1D2340", "#2C3880", "#4355BE", "#6C83FF", "#B4C0FF"]),
}
SERIES = ["#4C63F0", "#FF6B45", "#12B886", "#F0A500", "#9B5DE5", "#00A6C8", "#E64980", "#8A93A8"]

def text(x, y, s, size=15, fill="#000", weight=400, anchor="start"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
            f'text-anchor="{anchor}">{escape(str(s))}</text>')

def rect(x, y, w, h, fill, rx=0, extra=""):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" {extra}/>'

def svg(w, h, body, label, bg, stroke):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="{escape(label)}" font-family="Segoe UI, Ubuntu, Helvetica, Arial, sans-serif">'
            + rect(.5, .5, w - 1, h - 1, bg, 14, f'stroke="{stroke}"') + body + "</svg>")

def activity(t, s, totals):
    b = [text(40, 40, "Contribution calendar", 20, t["ink"], 700),
         text(860, 40, f'{s["total"]:,} contributions', 15, t["muted"], 400, "end")]
    first = date.fromisoformat(s["days"][0][0])
    start = first - timedelta(days=(first.weekday() + 1) % 7)
    top = max(c for _, c in s["days"]) or 1
    seen, last_x = None, -99
    for d, c in s["days"]:
        day = date.fromisoformat(d)
        col, row = divmod((day - start).days, 7)
        x = 40 + col * 15.4
        level = 0 if not c else min(4, 1 + int((c / top) ** .5 * 3.999))
        b.append(rect(x, 76 + row * 15.4, 12.4, 12.4, t["heat"][level], 3))
        if day.month != seen and x - last_x > 34 and x < 840:
            b.append(text(x, 68, f"{day:%b}", 12, t["muted"]))
            last_x = x
        seen = day.month
    n, a, z = s["longest"]
    facts = [("Current streak", f'{s["current"]} days', f'since {nice(s["since"])}' if s["since"] else "starts with the next commit"),
             ("Longest streak", f"{n} days", f"{nice(a)} to {nice(z)}" if n else "none yet"),
             ("Best day", str(s["best"][1]), nice(s["best"][0])),
             ("Average active day", f'{s["total"] / max(s["active"], 1):.1f}', "contributions")]
    for i, (label, v, sub) in enumerate(facts):
        x = 40 + i * 210
        b += [text(x, 216, label, 13, t["muted"]), text(x, 248, v, 28, t["coral"], 800), text(x, 268, sub, 12, t["muted"])]
    h = 292
    if totals:
        b.append(f'<path d="M40 288H860" stroke="{t["line"]}"/>')
        for i, (k, v) in enumerate(totals.items()):
            b.append(text(40 + i * 210, 316, f"{k}: {v:,}", 15, t["ink"], 600))
        h = 338
    return svg(900, h, "".join(b), "Contribution calendar and streaks", t["bg"], t["line"])

def rhythm(t, s):
    b = [text(40, 40, "Month by month", 20, t["ink"], 700), text(590, 40, "By weekday", 20, t["ink"], 700)]
    def bars(x0, step, width, items, color):
        top = max(v for _, v in items) or 1
        for i, (label, v) in enumerate(items):
            h = v / top * 120
            x = x0 + i * step
            b.extend([rect(x, 200 - h, width, h, color, 4), text(x + width / 2, 192 - h, v, 11, t["muted"], 400, "middle"),
                      text(x + width / 2, 220, label, 12, t["muted"], 400, "middle")])
    bars(40, 41, 30, [(f"{date.fromisoformat(m + '-01'):%b}", v) for m, v in s["months"]], t["blue"])
    bars(590, 39, 30, list(zip(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], s["weekdays"])), t["mint"])
    return svg(900, 240, "".join(b), "Contributions by month and weekday", t["bg"], t["line"])

def languages(t, repos):
    sizes = {}
    for r in repos:
        for k, v in r["langs"].items():
            if k not in SKIP_LANGS:
                sizes[k] = sizes.get(k, 0) + v
    total = sum(sizes.values()) or 1
    top = sorted(sizes.items(), key=lambda x: -x[1])[:7]
    rest = total - sum(v for _, v in top)
    if rest > 0:
        top.append(("Other", rest))
    b = [text(40, 40, "Languages across public repositories", 20, t["ink"], 700)]
    x = 40.0
    for i, (_, v) in enumerate(top):
        w = v / total * 820
        b.append(rect(x, 60, w, 22, SERIES[i]))
        x += w
    for i, (k, v) in enumerate(top):
        cx, cy = 40 + (i % 4) * 210, 114 + (i // 4) * 28
        b += [rect(cx, cy - 11, 12, 12, SERIES[i], 3), text(cx + 20, cy, f"{k} {v / total:.1%}", 14, t["ink"])]
    b.append(text(40, 176, "Share of code bytes. Forks, HTML, CSS and notebooks are not counted.", 12, t["muted"]))
    return svg(900, 194, "".join(b), "Language share", t["bg"], t["line"])

def stack(t, groups):
    b = [text(40, 40, "What I work with", 20, t["ink"], 700)]
    y = 62
    for i, (name, items) in enumerate(groups.items()):
        color = SERIES[i % len(SERIES)]
        b += [rect(40, y, 6, 30, color, 3), text(58, y + 20, name, 15, t["ink"], 700)]
        x = 200
        for item in items:
            w = len(item) * 8 + 26
            b += [rect(x, y, w, 30, "none", 15, f'stroke="{color}" stroke-width="1.5"'),
                  text(x + w / 2, y + 20, item, 13, t["ink"], 400, "middle")]
            x += w + 10
        y += 44
    return svg(900, y + 10, "".join(b), "Technology stack", t["bg"], t["line"])

def project(t, p, r, color):
    b = [rect(24, 24, 36, 6, color, 3), text(24, 62, p["title"], 24, t["ink"], 800)]
    b += [text(24, 90 + i * 21, line, 14, t["muted"]) for i, line in enumerate(p["lines"])]
    meta = r["lang"] or "Code"
    if r["stars"]:
        meta += f', {r["stars"]} star' + ("s" if r["stars"] > 1 else "")
    b += [text(24, 150, meta, 13, t["ink"], 700), text(24, 170, f'Last push {nice(r["pushed"])}', 12, t["muted"])]
    if r["ci"]:
        b.append(text(416, 62, f'CI {r["ci"]}', 13, t["mint"] if r["ci"] == "passing" else t["coral"], 700, "end"))
    b.append(f'<rect x="1.5" y="1.5" width="437" height="187" rx="13" fill="none" stroke="{color}" stroke-width="3" pathLength="100" '
             'stroke-dasharray="18 82"><animate attributeName="stroke-dashoffset" from="100" to="0" dur="7s" repeatCount="indefinite"/></rect>')
    return svg(440, 190, "".join(b), f'{p["title"]}: {" ".join(p["lines"])}', t["bg"], t["line"])

# ---------------- page ----------------
def cell(s, limit=80):
    s = " ".join(str(s).split())
    s = s if len(s) <= limit else s[:limit - 1].rstrip() + "…"
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    for ch in "\\|[]`*_":
        s = s.replace(ch, "\\" + ch)
    return s.replace("@", "@\u200b")   # never ping people from a commit message

def table(head, rows, empty):
    if not rows:
        return empty
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(r) + " |" for r in rows])

def build(cfg, data, today, root=ROOT):
    s = stats(data["days"], today)
    repos = sorted(data["repos"], key=lambda r: r["pushed"], reverse=True)
    by_name = {r["name"]: r for r in repos}
    raw = f'https://raw.githubusercontent.com/{cfg["user"]}/{cfg["user"]}/main/assets'
    files = {}

    def themed(name, make):
        for theme, t in THEMES.items():
            files[f"{name}-{theme}.svg"] = make(t)

    def picture(name, alt, width="100%"):
        return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{raw}/{name}-dark.svg">'
                f'<img src="{raw}/{name}-light.svg" width="{width}" alt="{escape(alt)}"></picture>')

    commits_all, lines = data.get("history") or wow.history(repos, cfg["user"])
    files["hero.svg"] = wow.city(cfg, s, nice(today))
    files["brain.svg"] = wow.brain(s)
    hidden = set(cfg.get("exclude_from_tables", []))
    files["reef.svg"] = reef.hero(cfg, s, [r for r in repos if r["name"] not in hidden],
                                  wow.Counter(c[0] for c in commits_all), today, nice(today))
    files["telemetry.svg"] = wow.telemetry(commits_all, lines, IST)
    themed("activity", lambda t: activity(t, s, data["totals"]))
    themed("rhythm", lambda t: rhythm(t, s))
    if any(r["langs"] for r in repos):
        themed("languages", lambda t: languages(t, repos))
    themed("stack", lambda t: stack(t, cfg["stack"]))
    cards = []
    for i, p in enumerate(cfg["projects"]):
        r = by_name.get(p["repo"])
        if not r:          # deleted, renamed or private: show nothing, not stale info
            continue
        slug = "project-" + p["repo"].lower()
        themed(slug, lambda t: project(t, p, r, SERIES[i % len(SERIES)]))
        cards.append(f'<a href="{r["url"]}">{picture(slug, p["title"], "49%")}</a>')

    excluded = set(cfg.get("exclude_from_tables", []))
    commits, per_repo = [], {}
    for c in sorted(data["commits"], key=lambda c: datetime.fromisoformat(c["at"].replace("Z", "+00:00")), reverse=True):
        if c["repo"] in excluded:
            continue
        per_repo[c["repo"]] = per_repo.get(c["repo"], 0) + 1
        if per_repo[c["repo"]] <= 3 and len(commits) < 8:   # keep one busy repo from filling the list
            commits.append(c)
    shipped = [["PyPI", f'[{p["name"]}]({p["url"]})', cell(p["version"]), nice(p["date"]) if p["date"] else ""] for p in data["packages"]]
    shipped += [["Release", f'[{cell(r["repo"])}]({r["url"]})', cell(r["tag"]), nice(r["date"])]
                for r in sorted(data["releases"], key=lambda r: r["date"], reverse=True)[:5]]
    values = {k: cfg[k] for k in ("portfolio", "linkedin", "email", "title", "status", "location")}
    values.update({
        "projects": '<p align="center">\n' + "\n".join(cards) + "\n</p>",
        "commits": table(["Date", "Repository", "Commit"], [[nice(local_date(c["at"])), cell(c["repo"]),
                   f'[{cell(c["msg"])}]({c["url"]})'] for c in commits], "No recent public commits."),
        "recent": table(["Repository", "Language", "Last push"], [[f'[{cell(r["name"])}]({r["url"]})',
                   r["lang"] or "", nice(r["pushed"])] for r in [r for r in repos if r["name"] not in excluded][:6]], "Nothing yet."),
        "shipped": table(["Type", "Name", "Version", "Published"], shipped, "Nothing published yet."),
        "index": table(["Repository", "About", "Language"], [[f'[{cell(r["name"])}]({r["url"]})',
                   cell(r["desc"], 90), r["lang"] or ""] for r in repos], "Nothing yet."),
        "repo_count": str(len(repos)), "as_of": nice(today),
    })
    live = f'https://{cfg["user"].lower()}.github.io/{cfg["user"]}/'
    try:   # link the live page only when GitHub Pages really serves it
        urllib.request.urlopen(live, timeout=15).close()
    except Exception:
        live = None
    img = f'<img src="{raw}/reef.svg" width="100%" alt="Animated reef of my repositories">'
    values["reef"] = f'<a href="{live}">{img}</a>\n\n**[Click to play with the live version]({live})**' if live else img
    page = (root / "README.template.md").read_text(encoding="utf-8")
    page = page.replace("{{img:brain}}", f'<img src="{raw}/brain.svg" width="100%" alt="Neural net trained with miniGrad on my contributions">')
    page = page.replace("{{img:telemetry}}", f'<img src="{raw}/telemetry.svg" width="100%" alt="All-time commit telemetry">')
    page = re.sub(r"\{\{img:(\w+)\}\}", lambda m: (f'<img src="{raw}/hero.svg" width="100%" alt="{escape(cfg["name"])}, {escape(cfg["title"])}">'
                  if m[1] == "hero" else picture(m[1], m[1].title()) if f"{m[1]}-light.svg" in files else ""), page)
    files["glance.svg"] = ui.glance(cfg.get("impact", []), s, len(commits_all), len(repos), data["packages"])
    values["glance"] = f'<img src="{raw}/glance.svg" width="100%" alt="Summary of shipped work, activity and internship impact">'

    def asset(m):
        kind, label = m[1], m[2]
        name = f'{kind}-{re.sub(r"[^a-z0-9]+", "-", label.lower())}.svg'
        files[name] = ui.header(label) if kind == "h" else ui.button(label)
        width = "100%" if kind == "h" else "180"
        return f'<img src="{raw}/{name}" width="{width}" alt="{escape(label)}">'

    page = re.sub(r"\{\{(h|btn):([^}]+)\}\}", asset, page)
    page = re.sub(r"\{\{(\w+)\}\}", lambda m: values[m[1]], page)

    # write only after everything above succeeded
    (root / "assets").mkdir(exist_ok=True)
    for old in (root / "assets").glob("*.svg"):
        if old.name not in files:
            old.unlink()
    for name, content in files.items():
        (root / "assets" / name).write_text(content, encoding="utf-8")
    (root / "README.md").write_text(page, encoding="utf-8")

if __name__ == "__main__":
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("Set GITHUB_TOKEN. Nothing was changed.")
    config = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    build(config, collect(config, token), datetime.now(IST).date().isoformat())
    print("Profile built.")

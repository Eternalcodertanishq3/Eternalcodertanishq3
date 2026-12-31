"""3D city, a miniGrad training run and git-history telemetry."""
import math, os, re, subprocess, tempfile
from collections import Counter
from datetime import datetime
from xml.sax.saxutils import escape

CODE = (".py", ".ts", ".tsx", ".js", ".jsx", ".rs", ".go", ".c", ".h", ".cpp", ".dart")
BG, INK, DIM, GOLD, CYAN, PINK = "#070A1F", "#F4F6FF", "#8F9AD1", "#FFC857", "#3DF5E0", "#FF4F9A"

def t(x, y, s, size=14, fill=INK, w=400, anchor="start"):
    return f'<text x="{x:.0f}" y="{y:.0f}" font-size="{size}" fill="{fill}" font-weight="{w}" text-anchor="{anchor}">{escape(str(s))}</text>'

def wrap(h, body, css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 {h}" width="900" height="{h}" font-family="Segoe UI,Helvetica,Arial,sans-serif">'
            f'<style>{css}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>'
            f'<rect width="900" height="{h}" rx="16" fill="{BG}"/>{body}</svg>')

def shade(hex_, k):
    return "#" + "".join(f"{int(int(hex_[i:i+2], 16) * k):02X}" for i in (1, 3, 5))

def city(cfg, s, as_of):
    """Every day of the year is a building; height is that day's contributions."""
    top = max(c for _, c in s["days"]) or 1
    offset = datetime.fromisoformat(s["days"][0][0]).isoweekday() % 7
    blocks = []
    for i, (_, c) in enumerate(s["days"]):
        col, row = divmod(i + offset, 7)
        blocks.append((col + row, col, row, c))
    b = [f'<circle cx="{(i * 137) % 900}" cy="{(i * 71) % 310}" r="{1 + i % 2 * .6}" fill="{INK}" class="s" style="animation-delay:-{i % 7}s"/>' for i in range(70)]
    b += [t(36, 66, cfg["name"], 46, INK, 800), t(36, 94, cfg["title"], 17, CYAN, 600), t(52, 118, cfg["status"], 14, GOLD, 700)]
    for i, (v, label) in enumerate([(f'{s["total"]:,}', "contributions"), (s["active"], "active days"), (s["current"], "day streak"), (s["best"][1], "best day")]):
        b += [t(864, 54 + i * 46, v, 30, GOLD, 800, "end"), t(864, 70 + i * 46, label, 11, DIM, 400, "end")]
    for _, col, row, c in sorted(blocks):
        x, y = 100 + (col - row) * 12.6, 275 + (col + row) * 6.3
        h = 3 + (c / top) ** .55 * 105 if c else 2
        color = "#232A55" if not c else PINK if c / top > .5 else GOLD if c / top > .22 else CYAN
        b.append(f'<g class="r" style="animation-delay:{col * .025:.2f}s;transform-origin:{x:.0f}px {y + 6:.0f}px">'
                 f'<path d="M{x-12:.1f} {y-h:.1f}l12 6v{h:.1f}l-12-6z" fill="{shade(color, .55)}"/>'
                 f'<path d="M{x:.1f} {y-h+6:.1f}l12-6v{h:.1f}l-12 6z" fill="{shade(color, .38)}"/>'
                 f'<path d="M{x-12:.1f} {y-h:.1f}l12-6 12 6-12 6z" fill="{color}"/></g>')
    b.append(t(36, 685, f"My year as a city: one building per day. As of {as_of}.", 12, DIM))
    css = ".r{animation:r 1.1s cubic-bezier(.2,1.4,.4,1) backwards}@keyframes r{from{transform:scaleY(0)}}.s{animation:s 7s infinite}@keyframes s{50%{opacity:.15}}"
    roles = cfg.get("builds", [])
    for i, line in enumerate(roles):   # one line at a time, cycling
        b.append(f'<g class="w" style="animation-delay:{i * 3}s">{t(36, 148, line, 18, PINK, 700)}</g>')
    n = max(len(roles), 1)
    css += (f".w{{opacity:0;animation:w {n * 3}s infinite}}@keyframes w{{3%,{92 / n:.1f}%{{opacity:1}}{100 / n:.1f}%,100%{{opacity:0}}}}"
            ".p{animation:p 1.6s ease-in-out infinite}@keyframes p{50%{opacity:.2}}")
    b.append('<circle class="p" cx="41" cy="113" r="5" fill="#33D6A6"/>')
    return wrap(705, "".join(b), css)

def brain(s):
    """Really trains a small MLP with miniGrad on the weekly contribution curve."""
    import numpy as np
    import minigrad
    from minigrad import Tensor
    from minigrad.nn import Linear
    from minigrad.optim import Adam
    np.random.seed(7)
    days = [c for _, c in s["days"]]
    weeks = np.array([sum(days[i:i + 7]) for i in range(len(days) % 7, len(days), 7)], dtype=float)
    top = weeks.max() or 1
    x = np.linspace(-1, 1, len(weeks))
    feats = np.stack([x] + [f(k * math.pi * x) for k in (1, 2, 3, 4) for f in (np.sin, np.cos)], 1)
    X, Y = Tensor(feats), Tensor((weeks / top)[:, None])
    layers = [Linear(9, 24), Linear(24, 24), Linear(24, 1)]
    opt = Adam([p for l in layers for p in l.parameters()], lr=.01)
    frames, losses, marks = [], [], (0, 10, 25, 50, 100, 200, 400, 800)
    for step in range(801):
        out = layers[2](layers[1](layers[0](X).tanh()).tanh())
        loss = ((out - Y) * (out - Y)).mean()
        losses.append(float(loss.data))
        if step in marks:
            frames.append(np.clip(out.data[:, 0], -.1, 1.15))
        opt.zero_grad(); loss.backward(); opt.step()
    px = lambda i: 40 + i * 820 / (len(weeks) - 1)
    path = lambda v: "M" + " L".join(f"{px(i):.1f} {270 - a * 165:.1f}" for i, a in enumerate(v))
    values = ";".join(path(f) for f in frames + [frames[-1]] * 3)
    b = [t(40, 40, "A neural net learning my year, live", 21, INK, 800),
         t(40, 63, f"Trained on this page's data by miniGrad {minigrad.__version__}, my own deep learning engine.", 13, DIM)]
    b += [f'<circle cx="{px(i):.1f}" cy="{270 - w / top * 165:.1f}" r="4" fill="{GOLD}"/>' for i, w in enumerate(weeks)]
    b.append(f'<path d="{path(frames[-1])}" fill="none" stroke="{CYAN}" stroke-width="3"><animate attributeName="d" values="{values}" dur="11s" repeatCount="indefinite"/></path>')
    b += [t(40, 300, f"Dots: weekly contributions. Line: the model. Loss {losses[0]:.4f} to {losses[-1]:.4f} in 800 Adam steps.", 12, DIM)]
    return wrap(318, "".join(b))

def history(repos, user):
    """Exact numbers from the git log of every public repo. Any failed clone aborts the build."""
    commits, lines = [], Counter()
    with tempfile.TemporaryDirectory() as tmp:
        for r in repos:
            d = os.path.join(tmp, r["name"])
            subprocess.run(["git", "clone", "-q", "--bare", "--single-branch", f"https://github.com/{user}/{r['name']}.git", d], check=True)
            log = subprocess.run(["git", "-C", d, "log", "--no-merges", "--numstat", "--format=@%aI\t%an %ae\t%s"],
                                 capture_output=True, text=True, errors="replace").stdout
            mine = False
            for row in log.splitlines():
                if row.startswith("@"):
                    at, who, msg = row[1:].split("\t", 2)
                    mine = bool(re.search("tanishq|171376549|eternitydark84", who, re.I))
                    if mine:
                        commits.append((r["name"], datetime.fromisoformat(at.replace("Z", "+00:00")), msg))
                elif mine and row.count("\t") == 2:
                    added, _, name = row.split("\t")
                    if added.isdigit() and name.endswith(CODE) and not re.search(r"node_modules|dist/|build/|vendor/|\.min\.", name):
                        lines[r["name"]] += int(added)
    return commits, lines

def telemetry(commits, lines, ist):
    hours = Counter(at.astimezone(ist).hour for _, at, _ in commits)
    kinds = Counter((re.match(r"(feat|fix|docs|refactor|test|chore|build|ci|perf)\b", m, re.I) or [None, "other"])[1].lower() for _, _, m in commits)
    per = Counter(n for n, _, _ in commits)
    b = [t(40, 40, "Engineering telemetry, all time", 21, INK, 800)]
    for i, (v, label) in enumerate([(f"{len(commits):,}", "commits authored"), (f"{sum(lines.values()):,}", "lines of code added"),
                                    (len(per), "repos committed to"), (min(c[1] for c in commits).strftime("%b %Y"), "building since")]):
        b += [t(40 + i * 215, 90, v, 32, GOLD, 800), t(40 + i * 215, 108, label, 12, DIM)]
    b.append(t(40, 148, "When I commit (24 hour clock, IST)", 14, CYAN, 700))
    top = max(hours.values())
    for h in range(24):
        v = hours[h] / top
        b.append(f'<rect x="{40 + h * 34}" y="{250 - v * 85:.0f}" width="28" height="{v * 85 + 2:.0f}" rx="4" fill="{PINK if v > .7 else CYAN}"/>')
        b.append(t(54 + h * 34, 268, h, 10, DIM, 400, "middle"))
    for col, (title, data) in enumerate([("Most committed repos", per), ("Kind of work, from commit prefixes", kinds)]):
        x = 40 + col * 430
        b.append(t(x, 304, title, 14, CYAN, 700))
        rows = data.most_common(6)
        for i, (name, n) in enumerate(rows):
            y = 330 + i * 25
            b += [t(x, y, name[:22], 12), f'<rect x="{x+160}" y="{y-10}" width="{n / rows[0][1] * 190:.0f}" height="11" rx="5" fill="{GOLD}"/>', t(x + 390, y, n, 12, DIM, 400, "end")]
    return wrap(485, "".join(b))

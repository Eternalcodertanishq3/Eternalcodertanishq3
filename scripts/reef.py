"""Every repository is a fish; every month is a strand of kelp."""
import math
from collections import Counter
from datetime import date
from xml.sax.saxutils import escape

COL = {"Python": "#FFD166", "TypeScript": "#4CC9F0", "Rust": "#FF7B54", "JavaScript": "#F9F871", "Go": "#64DFDF", "Dart": "#C77DFF"}
CSS = (".x{animation:x linear infinite}.y{animation:y 3s ease-in-out infinite alternate}.t{animation:t .5s ease-in-out infinite alternate}"
       ".k{animation:k 4s ease-in-out infinite alternate}.u{animation:u linear infinite}"
       "@keyframes x{from{transform:translateX(-160px)}to{transform:translateX(1060px)}}@keyframes y{to{translate:0 14px}}"
       "@keyframes t{from{transform:scaleY(.6)}}@keyframes k{from{transform:skewX(-7deg)}to{transform:skewX(7deg)}}"
       "@keyframes u{to{transform:translateY(-520px)}}@media (prefers-reduced-motion:reduce){*{animation-play-state:paused!important}}")

def doc(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="Segoe UI,Helvetica,Arial,sans-serif">'
            f'<style>{CSS}</style><defs><linearGradient id="w" x2="0" y2="1"><stop stop-color="#0B4F8A"/><stop offset="1" stop-color="#03071E"/></linearGradient></defs>'
            f'<rect width="{w}" height="{h}" rx="18" fill="url(#w)"/>{body}</svg>')

def text(x, y, s, size=12, fill="#EAF6FF", weight=400, anchor="start"):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(s))}</text>'

def fish(size, color):
    return (f'<path class="t" d="M{-size*.8} 0L{-size*1.5} {-size*.55}V{size*.55}Z" fill="{color}" opacity=".75"/>'
            f'<ellipse rx="{size}" ry="{size*.52}" fill="{color}"/><circle cx="{size*.55}" cy="{-size*.1}" r="{max(size*.12,1.6)}" fill="#03071E"/>')

def hero(cfg, s, repos, counts, today, stamp):
    b = [f'<circle class="u" cx="{(i*97)%900}" cy="{520+(i*53)%90}" r="{2+i%4}" fill="none" stroke="#BDE8FF" opacity=".5" style="animation-duration:{7+i%8}s;animation-delay:-{i}s"/>' for i in range(28)]
    top = max(v for _, v in s["months"]) or 1
    named = {r["name"] for r in sorted(repos, key=lambda r: -counts[r["name"]])[:8]}
    for i, (m, v) in enumerate(s["months"]):
        x, h = 40 + i * 75, 20 + v / top * 120
        b.append(f'<g transform="translate({x} 505)"><path class="k" style="animation-delay:-{i*.6}s" d="M0 0Q-16 {-h*.33} 0 {-h*.6}T0 {-h}" fill="none" stroke="#2EC4A6" stroke-width="9" stroke-linecap="round"/></g>'
                 + text(x, 530, f"{date.fromisoformat(m + '-01'):%b} {v}", 11, "#9FD8CF", 400, "middle"))
    for i, r in enumerate(repos):
        age = (date.fromisoformat(today) - date.fromisoformat(r["pushed"])).days
        dur = 16 + min(age, 240) / 6
        size = min(8 + math.sqrt(counts[r["name"]]) * 1.6, 26)
        y = 175 + (i * 67) % 205
        flip = i % 2
        inner = (f'<g transform="scale({-1 if flip else 1} 1)">{fish(size, COL.get(r["lang"], "#B8C0FF"))}</g>'
                 + (text(0, size + 9, r["name"][:20], 11, "#EAF6FF", 600, "middle") if r["name"] in named else ""))
        b.append(f'<g transform="translate(0 {y})"><g class="x" style="animation-duration:{dur:.1f}s;animation-delay:-{dur*((i*.381)%1):.1f}s;'
                 f'animation-direction:{"reverse" if flip else "normal"}"><g class="y" style="animation-delay:-{i*.4}s">{inner}</g></g></g>')
    b += [text(36, 62, cfg["name"], 44, "#FFFFFF", 800), text(36, 90, cfg["title"], 16, "#7FE7FF", 600), text(36, 114, cfg["status"], 14, "#FFD166", 700),
          text(864, 56, f'{s["total"]:,}', 34, "#FFD166", 800, "end"), text(864, 76, "contributions, 12 months", 12, "#BFDFF5", 400, "end"),
          text(864, 112, f'{s["current"]} day streak', 20, "#FFFFFF", 800, "end"),
          text(450, 551, f"Fish size: my commits. Speed: how recently I pushed. Kelp: monthly contributions. Data as of {stamp}.", 11, "#9CC4E4", 400, "middle")]
    return doc(900, 562, "".join(b))


"""Section headers, buttons and the recruiter summary card, in one visual language."""
from xml.sax.saxutils import escape

def doc(w, h, body, css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="Segoe UI,Helvetica,Arial,sans-serif">'
            f'<defs><linearGradient id="g"><stop stop-color="#3DF5E0"/><stop offset=".5" stop-color="#7D91FF"/><stop offset="1" stop-color="#FF4F9A"/></linearGradient></defs>'
            f'<style>{css}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>{body}</svg>')

def t(x, y, s, size, fill="#F4F6FF", weight=400, anchor="start", extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}" {extra}>{escape(str(s))}</text>'

def header(title):
    return doc(900, 58, '<rect width="900" height="58" rx="12" fill="#070A1F"/>' + t(24, 37, title, 22, weight=800)
               + '<rect x="24" y="47" width="852" height="3" rx="1.5" fill="url(#g)" opacity=".35"/>'
               + '<rect class="m" x="24" y="47" width="140" height="3" rx="1.5" fill="url(#g)"/>',
               ".m{animation:m 5s ease-in-out infinite alternate}@keyframes m{to{transform:translateX(712px)}}")

def button(label):
    return doc(180, 44, '<rect x="1" y="1" width="178" height="42" rx="21" fill="#070A1F" stroke="url(#g)" stroke-width="2"/>'
               + t(90, 28, label, 15, weight=700, anchor="middle"))

def glance(impact, s, commits, repos, packages):
    cols = [("Shipped to PyPI", str(len(packages)), [f'{p["name"]} {p["version"]}' for p in packages]),
            ("Consistency", f'{s["active"]}', ["active days in 12 months", f'{s["current"]} day current streak']),
            ("Volume", f"{commits:,}", ["commits authored, all time", f"{repos} public repositories"])]
    cols += [(i["label"], i["value"], i["lines"]) for i in impact]
    b = []
    for n, (label, value, lines) in enumerate(cols[:6]):
        x, y = 8 + (n % 3) * 298, 8 + (n // 3) * 142
        g = (f'<rect x="{x}" y="{y}" width="288" height="132" rx="14" fill="#070A1F" stroke="#2A3154"/>'
             + t(x + 20, y + 28, label, 13, "#3DF5E0", 700) + t(x + 20, y + 72, value, 38, "#FFC857", 800)
             + "".join(t(x + 20, y + 98 + i * 18, l, 13, "#B8C0E8") for i, l in enumerate(lines[:2])))
        b.append(f'<g class="c" style="animation-delay:{n * .12}s">{g}</g>')
    rows = (len(cols[:6]) + 2) // 3
    return doc(900, rows * 142 + 6, "".join(b), ".c{animation:c .7s ease-out backwards}@keyframes c{from{opacity:0;transform:translateY(14px)}}")

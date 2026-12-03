"""Nah Bro Files - cast generator.
Builds every character as plain SVG so the video pipeline can swap
expressions and recolour without any paid tools.
Usage: python make_cast.py  -> writes cast/*.svg and cast_sheet.svg
"""
from pathlib import Path

NAVY = "#1B2440"
ORANGE = "#F28C28"
ORANGE_DK = "#D9731A"
OFFWHITE = "#F5EFE6"
RED = "#E63946"
GREY = "#9A9AA8"
GREY_DK = "#5E5E6E"
S = f'stroke="{NAVY}" stroke-width="6" stroke-linejoin="round" stroke-linecap="round"'

OUT = Path(__file__).parent


# ---------------------------------------------------------------- Dez
def dez(expr="neutral"):
    tail = f'''
  <g transform="rotate(-35 320 380)">
    <clipPath id="tailclip-{expr}"><ellipse cx="320" cy="330" rx="34" ry="95"/></clipPath>
    <ellipse cx="320" cy="330" rx="34" ry="95" fill="{GREY}"/>
    <g clip-path="url(#tailclip-{expr})" fill="{GREY_DK}">
      <rect x="280" y="250" width="80" height="22"/>
      <rect x="280" y="300" width="80" height="22"/>
      <rect x="280" y="350" width="80" height="22"/>
      <rect x="280" y="400" width="80" height="30"/>
    </g>
    <ellipse cx="320" cy="330" rx="34" ry="95" fill="none" {S}/>
  </g>'''
    body = f'''
  <ellipse cx="200" cy="318" rx="98" ry="42" fill="{ORANGE_DK}" {S}/>
  <path d="M108 500 L120 362 Q200 326 280 362 L292 500 Z" fill="{ORANGE}" {S}/>
  <rect x="150" y="428" width="100" height="46" rx="14" fill="{ORANGE_DK}" {S}/>
  <path d="M184 362 L178 404" {S} fill="none"/><circle cx="178" cy="410" r="6" fill="{OFFWHITE}" {S}/>
  <path d="M216 362 L222 404" {S} fill="none"/><circle cx="222" cy="410" r="6" fill="{OFFWHITE}" {S}/>'''
    head = f'''
  <polygon points="118,160 102,78 172,118" fill="{GREY}" {S}/>
  <polygon points="122,140 114,98 152,120" fill="{GREY_DK}"/>
  <polygon points="282,160 298,78 228,118" fill="{GREY}" {S}/>
  <polygon points="278,140 286,98 248,120" fill="{GREY_DK}"/>
  <ellipse cx="200" cy="212" rx="106" ry="96" fill="{GREY}" {S}/>
  <ellipse cx="200" cy="250" rx="72" ry="50" fill="{OFFWHITE}"/>
  <path d="M128 172 Q160 150 188 176" fill="none" stroke="{OFFWHITE}" stroke-width="10" stroke-linecap="round"/>
  <path d="M272 172 Q240 150 212 176" fill="none" stroke="{OFFWHITE}" stroke-width="10" stroke-linecap="round"/>
  <path d="M98 206 Q150 172 200 200 Q250 172 302 206 Q292 242 250 237 Q220 234 200 224 Q180 234 150 237 Q108 242 98 206 Z" fill="{NAVY}"/>'''

    if expr == "shocked":
        eyes = f'''
  <circle cx="158" cy="206" r="24" fill="#fff" {S}/><circle cx="242" cy="206" r="24" fill="#fff" {S}/>
  <circle cx="158" cy="208" r="6" fill="{NAVY}"/><circle cx="242" cy="208" r="6" fill="{NAVY}"/>
  <path d="M122 150 Q150 128 182 146" fill="none" {S}/><path d="M278 150 Q250 128 218 146" fill="none" {S}/>'''
        mouth = f'''
  <ellipse cx="200" cy="282" rx="16" ry="22" fill="{NAVY}"/>
  <ellipse cx="200" cy="294" rx="10" ry="7" fill="{RED}"/>'''
    elif expr == "smug":
        eyes = f'''
  <circle cx="160" cy="208" r="18" fill="#fff" {S}/><circle cx="240" cy="208" r="18" fill="#fff" {S}/>
  <circle cx="166" cy="214" r="7" fill="{NAVY}"/><circle cx="246" cy="214" r="7" fill="{NAVY}"/>
  <path d="M140 207 Q160 186 180 207 Z" fill="{GREY}" {S}/>
  <path d="M220 207 Q240 186 260 207 Z" fill="{GREY}" {S}/>'''
        mouth = f'''<path d="M180 270 Q206 278 224 256" fill="none" {S}/>'''
    else:  # neutral
        eyes = f'''
  <circle cx="160" cy="207" r="18" fill="#fff" {S}/><circle cx="240" cy="207" r="18" fill="#fff" {S}/>
  <circle cx="163" cy="209" r="8" fill="{NAVY}"/><circle cx="243" cy="209" r="8" fill="{NAVY}"/>
  <circle cx="166" cy="205" r="3" fill="#fff"/><circle cx="246" cy="205" r="3" fill="#fff"/>'''
        mouth = f'''<path d="M184 266 Q200 280 216 266" fill="none" {S}/>'''

    nose = f'<ellipse cx="200" cy="246" rx="15" ry="10" fill="{NAVY}"/>'
    return tail + body + head + eyes + nose + mouth


# ---------------------------------------------------------------- humans
def human(skin, hair, top, hair_style, extra="", expr="neutral"):
    # hair behind head
    back = {
        "bun": f'<circle cx="200" cy="92" r="46" fill="{hair}" {S}/>',
        "long": f'<path d="M108 190 Q100 330 140 360 L260 360 Q300 330 292 190 Z" fill="{hair}" {S}/>',
        "short": "",
    }[hair_style]
    front = {
        "bun": f'<path d="M110 200 Q112 110 200 108 Q288 110 290 200 Q260 150 200 150 Q140 150 110 200 Z" fill="{hair}" {S}/>',
        "long": f'<path d="M110 205 Q110 110 200 108 Q290 110 290 205 Q250 140 170 150 Q130 160 110 205 Z" fill="{hair}" {S}/>',
        "short": f'<path d="M114 190 Q112 116 200 112 Q288 116 286 190 L270 160 L130 160 Z" fill="{hair}" {S}/>',
    }[hair_style]
    return f'''
  {back}
  <path d="M106 500 L118 372 Q200 336 282 372 L294 500 Z" fill="{top}" {S}/>
  <rect x="178" y="300" width="44" height="56" fill="{skin}" {S}/>
  <ellipse cx="200" cy="215" rx="88" ry="96" fill="{skin}" {S}/>
  <ellipse cx="112" cy="222" rx="12" ry="18" fill="{skin}" {S}/>
  <ellipse cx="288" cy="222" rx="12" ry="18" fill="{skin}" {S}/>
  {front}
  {face(expr)}
  {extra}'''


def face(expr):
    eyes = f'''<circle cx="166" cy="215" r="9" fill="{NAVY}"/><circle cx="234" cy="215" r="9" fill="{NAVY}"/>
  <circle cx="169" cy="212" r="3" fill="#fff"/><circle cx="237" cy="212" r="3" fill="#fff"/>'''
    if expr == "shocked":
        return f'''<circle cx="166" cy="215" r="14" fill="#fff" {S}/><circle cx="234" cy="215" r="14" fill="#fff" {S}/>
  <circle cx="166" cy="216" r="5" fill="{NAVY}"/><circle cx="234" cy="216" r="5" fill="{NAVY}"/>
  <path d="M148 180 Q166 168 182 180" fill="none" {S}/><path d="M218 180 Q234 168 252 180" fill="none" {S}/>
  <ellipse cx="200" cy="272" rx="14" ry="18" fill="{NAVY}"/>'''
    if expr == "angry":
        return eyes + f'''
  <path d="M148 186 L182 198" fill="none" {S}/><path d="M252 186 L218 198" fill="none" {S}/>
  <path d="M182 276 Q200 262 218 276" fill="none" {S}/>'''
    if expr == "smug":
        return f'''<path d="M154 216 Q166 208 178 216" fill="none" {S}/><path d="M222 216 Q234 208 246 216" fill="none" {S}/>
  <path d="M150 190 Q166 182 180 192" fill="none" {S}/><path d="M220 186 Q234 176 250 186" fill="none" {S}/>
  <path d="M180 270 Q204 280 222 260" fill="none" {S}/>'''
    return eyes + f'''
  <path d="M150 192 Q166 184 180 192" fill="none" {S}/><path d="M220 192 Q234 184 250 192" fill="none" {S}/>
  <path d="M184 268 Q200 278 216 268" fill="none" {S}/>'''


def kayla(expr="neutral"):  # main character
    earrings = f'<circle cx="112" cy="246" r="7" fill="{ORANGE}" {S}/><circle cx="288" cy="246" r="7" fill="{ORANGE}" {S}/>'
    return human("#C68A63", "#3B2418", "#2A9D8F", "bun", earrings, expr)


def marcus(expr="neutral"):  # the boyfriend, always on his phone
    phone = f'''<rect x="236" y="400" width="44" height="76" rx="8" fill="{NAVY}" {S}/>
  <rect x="244" y="410" width="28" height="50" rx="3" fill="#7FD1FF"/>
  <ellipse cx="258" cy="470" rx="26" ry="14" fill="#8D5A3B" {S}/>'''
    return human("#8D5A3B", "#1A1A1A", "#3D5A80", "short", phone, expr)


def tash(expr="neutral"):  # the bestie
    glasses = f'''<circle cx="166" cy="215" r="22" fill="none" {S}/><circle cx="234" cy="215" r="22" fill="none" {S}/>
  <path d="M188 213 L212 213" {S}/>'''
    return human("#F1C6A8", "#F4A6C0", "#9B8AC4", "long", glasses, expr)


# ---------------------------------------------------------------- props
def red_flag():
    return f'''
  <path d="M140 80 L140 460" stroke="{NAVY}" stroke-width="12" stroke-linecap="round"/>
  <path d="M146 90 Q220 60 280 100 Q330 130 290 170 Q240 210 146 200 Z" fill="{RED}" {S}/>
  <ellipse cx="140" cy="464" rx="40" ry="12" fill="{NAVY}"/>'''


def verdict_stamp():
    return f'''
  <g transform="rotate(-12 200 250)">
    <rect x="40" y="170" width="320" height="160" rx="18" fill="none" stroke="{RED}" stroke-width="12"/>
    <rect x="58" y="188" width="284" height="124" rx="10" fill="none" stroke="{RED}" stroke-width="4"/>
    <text x="200" y="240" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-weight="bold" font-size="30" fill="{RED}">THE VERDICT</text>
    <text x="200" y="290" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-weight="bold" font-size="40" fill="{RED}">RED FLAG</text>
  </g>'''


CAST = {
    "dez_neutral": dez("neutral"),
    "dez_shocked": dez("shocked"),
    "dez_smug": dez("smug"),
    "kayla_main": kayla(),
    "marcus_boyfriend": marcus(),
    "tash_bestie": tash(),
    **{f"{n}_{e}": fn(e) for n, fn in (("kayla", kayla), ("marcus", marcus), ("tash", tash)) for e in ("shocked", "angry", "smug")},
    "prop_red_flag": red_flag(),
    "prop_verdict_stamp": verdict_stamp(),
}

LABELS = {
    "dez_neutral": ("Dez", "host · neutral"),
    "dez_shocked": ("Dez", "\"NAH.\""),
    "dez_smug": ("Dez", "called it"),
    "kayla_main": ("Kayla", "main character"),
    "marcus_boyfriend": ("Marcus", "the boyfriend"),
    "tash_bestie": ("Tash", "the bestie"),
    "prop_red_flag": ("Red flag", "counter icon"),
    "prop_verdict_stamp": ("Verdict", "end stamp"),
}


def wrap(inner, w=400, h=500):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{inner}</svg>'


def main():
    OUT.mkdir(exist_ok=True)
    for name, inner in CAST.items():
        (OUT / f"{name}.svg").write_text(wrap(inner))

    # cast sheet: 4 x 2 grid of 400x500 cells + caption band
    cols, cw, ch, cap = 4, 400, 500, 110
    rows = -(-len(CAST) // cols)
    W, H = cols * cw, rows * (ch + cap) + 120
    cells = []
    for i, (name, inner) in enumerate(CAST.items()):
        x, y = (i % cols) * cw, 120 + (i // cols) * (ch + cap)
        title, sub = LABELS.get(name, (name.split('_')[0].title(), name.split('_')[1]))
        cells.append(f'''<g transform="translate({x} {y})">
  <rect x="16" y="0" width="{cw-32}" height="{ch}" rx="24" fill="#FFFFFF"/>
  {inner}
  <text x="{cw/2}" y="{ch+50}" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-weight="bold" font-size="34" fill="{OFFWHITE}">{title}</text>
  <text x="{cw/2}" y="{ch+88}" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="26" fill="#B8BED3">{sub}</text>
</g>''')
    sheet = f'''<rect width="{W}" height="{H}" fill="{NAVY}"/>
<text x="40" y="78" font-family="DejaVu Sans, Arial, sans-serif" font-weight="bold" font-size="52" fill="{ORANGE}">NAH BRO FILES</text>
<text x="500" y="78" font-family="DejaVu Sans, Arial, sans-serif" font-size="34" fill="{OFFWHITE}">cast sheet v1</text>
{''.join(cells)}'''
    (OUT / "cast_sheet.svg").write_text(wrap(sheet, W, H))


if __name__ == "__main__":
    main()

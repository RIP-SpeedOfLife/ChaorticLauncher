"""Gera as imagens do Chaortic Launcher (assets/) a partir dos desenhos originais.
Uso: py -3 tools/gerar_assets.py <pasta das imagens originais>"""
import math
import os
import random
import sys

from PIL import Image, ImageDraw, ImageFilter

SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join("..", "imagens_originais")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
os.makedirs(OUT, exist_ok=True)

RED = (200, 20, 30)
DARK_RED = (90, 0, 0)
GOLD = (245, 190, 20)
CREAM = (255, 244, 200)
BG = (13, 8, 9)


def src(n):
    return Image.open(os.path.join(SRC, f"img{n}.jpeg")).convert("RGBA")


def circle(img, size, ring=10):
    img = img.resize((size, size), Image.LANCZOS)
    big = size * 4
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, big - 1, big - 1), fill=255)
    mask = mask.resize((size, size), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    if ring:
        r = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        d = ImageDraw.Draw(r)
        w = ring * 4
        d.arc((w // 2, w // 2, big - w // 2, big - w // 2), 90, 270, fill=RED, width=w)
        d.arc((w // 2, w // 2, big - w // 2, big - w // 2), 270, 90, fill=GOLD, width=w)
        out.alpha_composite(r.resize((size, size), Image.LANCZOS))
    return out


def remove_black_bg(img, tol=40):
    """Deixa transparente o fundo preto ligado às bordas (flood fill)."""
    img = img.copy()
    w, h = img.size
    px = img.load()
    seen = bytearray(w * h)
    stack = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    while stack:
        x, y = stack.pop()
        if x < 0 or y < 0 or x >= w or y >= h or seen[y * w + x]:
            continue
        seen[y * w + x] = 1
        r, g, b, a = px[x, y]
        if r < tol and g < tol and b < tol:
            px[x, y] = (0, 0, 0, 0)
            stack += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    return img


# ---- avatar e ícone (retrato, img1)
face = src(7).crop((40, 20, 1340, 1320))   # logo principal: a arte com a máscara
avatar = circle(face, 256, ring=12)
avatar.save(os.path.join(OUT, "avatar.png"))
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
icon = circle(face, 256, ring=16)          # ícone alternativo (a arte)
icon.save(os.path.join(OUT, "icon_alt.ico"), sizes=ICO_SIZES)
icon.save(os.path.join(OUT, "icon_alt.png"))
icon.save(os.path.join(OUT, "icon.ico"), sizes=ICO_SIZES)   # trocado pelo creeper abaixo
icon.save(os.path.join(OUT, "icon.png"))

# ---- retrato da Ajuda (img7)
circle(src(1).crop((260, 60, 1340, 1140)), 180, ring=8).save(os.path.join(OUT, "ajuda.png"))

# ---- banner caos × celestial (img3)
W, H = 1100, 340
ban = Image.new("RGBA", (W, H), BG + (255,))
px = ban.load()
for x in range(W):                   # degradê: vermelho (caos) -> preto -> dourado (celestial)
    t = x / (W - 1)
    if t < 0.45:
        k = (1 - t / 0.45) ** 1.6
        c = (int(13 + 95 * k), int(8 * (1 - k)), int(9 + 4 * k))
    else:
        k = ((t - 0.45) / 0.55) ** 1.4
        c = (int(13 + 60 * k), int(8 + 42 * k), int(9 + 2 * k))
    for y in range(H):
        px[x, y] = c + (255,)
glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
g = ImageDraw.Draw(glow)
g.ellipse((700, 10, 1080, 400), fill=(GOLD[0], GOLD[1], 40, 120))     # aura atrás do personagem
g.ellipse((-200, 60, 260, 420), fill=(RED[0], 0, 0, 110))             # brasa à esquerda
ban.alpha_composite(glow.filter(ImageFilter.GaussianBlur(70)))
d = ImageDraw.Draw(ban)
rnd = random.Random(7)
for _ in range(70):                  # estrelas no lado celestial
    x, y = rnd.randint(560, W - 10), rnd.randint(8, H - 8)
    s = rnd.choice((1, 1, 1, 2, 2, 3))
    col = CREAM if rnd.random() < 0.6 else GOLD
    d.ellipse((x - s, y - s, x + s, y + s), fill=col)
    if s == 3:
        d.line((x - 7, y, x + 7, y), fill=col)
        d.line((x, y - 7, x, y + 7), fill=col)
for _ in range(16):                  # rachaduras de caos à esquerda
    x, y = rnd.randint(10, 520), rnd.randint(10, H - 10)
    ang = rnd.uniform(0, math.tau)
    pts = [(x, y)]
    for _ in range(rnd.randint(3, 6)):
        ang += rnd.uniform(-0.9, 0.9)
        x += math.cos(ang) * rnd.randint(14, 34)
        y += math.sin(ang) * rnd.randint(14, 34)
        pts.append((x, y))
    d.line(pts, fill=(RED[0], RED[1], RED[2], 150), width=rnd.choice((1, 2)))
char = remove_black_bg(src(3).crop((40, 190, 1120, 1450)))
char = char.resize((int(char.width * H * 1.25 / char.height), int(H * 1.25)), Image.LANCZOS)
ban.alpha_composite(char, (W - char.width - 40, -10))
from PIL import ImageFont


def font(names, size):
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            pass
    return ImageFont.load_default()


big = font(["seguibl.ttf", "segoeuib.ttf", "arialbd.ttf"], 92)
mid = font(["segoeuib.ttf", "arialbd.ttf"], 30)
small = font(["segoeui.ttf", "arial.ttf"], 20)
title = "CHAORTIC"
tw = ImageDraw.Draw(ban).textbbox((0, 0), title, font=big)
tx, ty = 48, 70
mask = Image.new("L", (W, H), 0)
ImageDraw.Draw(mask).text((tx, ty), title, font=big, fill=255)
grad = Image.new("RGBA", (W, H))
gp = grad.load()
x0, x1 = tx + tw[0], tx + tw[2]
for x in range(W):                   # texto: vermelho -> laranja -> dourado
    t = min(1, max(0, (x - x0) / max(1, x1 - x0)))
    c = (int(220 + 25 * t), int(30 + 165 * t), int(30 - 10 * t))
    for y in range(H):
        gp[x, y] = c + (255,)
shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
shadow.paste((0, 0, 0, 200), (0, 0), mask.filter(ImageFilter.GaussianBlur(6)))
ban.alpha_composite(shadow, (3, 4))
ban.paste(grad, (0, 0), mask)
d2 = ImageDraw.Draw(ban)
d2.text((tx + 6, ty + 108), "L A U N C H E R", font=mid, fill=CREAM)
d2.text((tx + 6, ty + 156), "caos e luz em cada bloco", font=small, fill=(220, 170, 120))
ban.convert("RGB").save(os.path.join(OUT, "banner.png"))
print("assets gerados em", OUT, sorted(os.listdir(OUT)))


# ---- detalhes novos: logo Chaortic (creeper com órbita) e ícone creeper laranja
def try_src(name):
    p = os.path.join(SRC, name)
    return Image.open(p).convert("RGBA") if os.path.isfile(p) else None


logo = try_src("logo_chaortic.jpg")
if logo:
    # fundo preto vira transparente aos poucos (mantém o brilho)
    px = logo.load()
    for y in range(logo.height):
        for x in range(logo.width):
            r, g, b, a = px[x, y]
            m = max(r, g, b)
            if m < 60:
                px[x, y] = (r, g, b, int(255 * max(0, m - 12) / 48))
    box = logo.getbbox() or (0, 0, logo.width, logo.height)
    logo = logo.crop(box)
    logo.thumbnail((640, 640), Image.LANCZOS)
    logo.save(os.path.join(OUT, "logo.png"))
    small_logo = logo.copy()
    small_logo.thumbnail((220, 220), Image.LANCZOS)
    small_logo.save(os.path.join(OUT, "logo_small.png"))
creeper = try_src("creeper.jpg")
if creeper:
    big_c = creeper.resize((128, 128), Image.LANCZOS)
    mask = Image.new("L", (512, 512), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 511, 511), 70, fill=255)
    big_c.putalpha(mask.resize((128, 128), Image.LANCZOS))
    big_c.save(os.path.join(OUT, "creeper.png"))
    # ícone PRINCIPAL do launcher (exe, barra de tarefas, atalhos, instalador)
    main_icon = creeper.convert("RGB").resize((256, 256), Image.LANCZOS)
    main_icon.putalpha(mask.resize((256, 256), Image.LANCZOS))
    main_icon.save(os.path.join(OUT, "icon.ico"), sizes=ICO_SIZES)
    main_icon.save(os.path.join(OUT, "icon.png"))
print("detalhes:", sorted(f for f in os.listdir(OUT) if f.startswith(("logo", "creeper"))))

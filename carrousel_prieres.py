"""
carrousel_prieres.py : carrousel « Les différentes prières dans la Bible »
(BC, 21 dec. 2026 : « os diferentes tipos de oração presentes na Bíblia,
versículos simples para explicar, poderia entrar no como orar »).

Une carte par type de priere : le nom du type (seul texte de notre part) et un
verset LSG 1910 lu dans bible/lsg1910.json, tel quel. Format 1080x1350 (4:5).

  python carrousel_prieres.py            -> cartes dans echantillons/carrousel_prieres/
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import lire_comprendre as lc

ICI = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(ICI, "fonts")
FOND = os.path.join(ICI, "assets", "carrousels", "fond-prieres.jpg")
LOGO = os.path.join(ICI, "assets", "logo-labible.png")
SORTIE = os.path.join(ICI, "echantillons", "carrousel_prieres")
W, H = 1080, 1350
OR = (212, 175, 95)
CREME = (250, 245, 235)

TITRE = "Les différentes prières dans la Bible"
INTRO = "1 Timothée 2:1"
CARTES = [  # (type, reference)
    ("Adoration", "Psaumes 95:6"),
    ("Action de grâces", "1 Thessaloniciens 5:18"),
    ("Confession", "1 Jean 1:9"),
    ("Demande", "Matthieu 7:7"),
    ("Intercession", "Jacques 5:16"),
    ("Prière dans le secret", "Matthieu 6:6"),
    ("Prière ensemble", "Matthieu 18:20"),
    ("Prière par l'Esprit", "Éphésiens 6:18"),
    ("Plainte dans la détresse", "Psaumes 142:2"),
    ("Abandon à la volonté de Dieu", "Matthieu 26:39"),
    ("Bénédiction", "Nombres 6:24-26"),
]


def police(nom, taille):
    return ImageFont.truetype(os.path.join(FONTS, nom), taille)


def fond():
    im = Image.open(FOND).convert("RGB")
    r = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    im = im.crop((x, y, x + W, y + H)).convert("RGBA")
    voile = Image.new("L", (W, H), 0)
    ImageDraw.Draw(voile).rounded_rectangle([70, 190, W - 70, H - 200], 40, fill=165)
    voile = voile.filter(ImageFilter.GaussianBlur(30))
    noir = Image.new("RGBA", (W, H), (8, 10, 16, 255))
    return Image.composite(noir, im, voile)


def lignes(d, texte, f, largeur):
    out, l = [], ""
    for m in texte.split(" "):
        e = (l + " " + m).strip()
        if d.textlength(e, font=f) > largeur and l:
            out.append(l)
            l = m
        else:
            l = e
    return out + [l]


def centre(d, y, texte, f, c, ombre=True):
    w = d.textlength(texte, font=f)
    if ombre:
        d.text(((W - w) / 2 + 2, y + 2), texte, font=f, fill=(0, 0, 0, 200))
    d.text(((W - w) / 2, y), texte, font=f, fill=c)


def pied(im, num, total):
    d = ImageDraw.Draw(im)
    lg = Image.open(LOGO).convert("RGBA").resize((54, 54), Image.LANCZOS)
    im.alpha_composite(lg, (60, H - 100))
    d.text((126, H - 90), "LaBible.app", font=police("DMSerifDisplay-Regular.ttf", 32), fill=OR)
    t = f"{num} / {total}"
    f = police("Poppins-Medium.ttf", 28)
    d.text((W - 60 - d.textlength(t, font=f), H - 86), t, font=f, fill=(220, 220, 220))


def carte(type_, ref, num, total, couverture=False):
    im = fond()
    d = ImageDraw.Draw(im)
    texte = lc.verset(ref)
    fv = police("EBGaramond-Italic.ttf", 54)          # a le trait d'union, DM Serif italique non
    if couverture:
        ft = police("DMSerifDisplay-Regular.ttf", 76)
        y = 300
        for l in lignes(d, TITRE, ft, 860):
            centre(d, y, l, ft, CREME)
            y += 92
    else:
        ft = police("DMSerifDisplay-Regular.ttf", 72)
        y = 320
        for l in lignes(d, type_, ft, 860):
            centre(d, y, l, ft, CREME)
            y += 86
    d.line([(W / 2 - 70, y + 24), (W / 2 + 70, y + 24)], fill=OR, width=3)
    y += 70
    cite = f"«\u00a0{texte}\u00a0»"                  # pas de guillemet seul en fin de ligne
    ls = lignes(d, cite, fv, 820)
    taille = 54
    while len(ls) * (taille + 14) > H - 260 - y - 90 and taille > 36:
        taille -= 2
        fv = police("EBGaramond-Italic.ttf", taille)
        ls = lignes(d, cite, fv, 820)
    for l in ls:
        centre(d, y, l, fv, CREME)
        y += taille + 14
    centre(d, y + 18, ref.upper(), police("Poppins-Medium.ttf", 32), OR, ombre=False)
    pied(im, num + 1, total)
    return im.convert("RGB")


def faire():
    os.makedirs(SORTIE, exist_ok=True)
    total = len(CARTES) + 1
    chemins = []
    im = carte("", INTRO, 0, total, couverture=True)
    chemins.append(os.path.join(SORTIE, "00.jpg"))
    im.save(chemins[-1], quality=92)
    for i, (t, r) in enumerate(CARTES, 1):
        im = carte(t, r, i, total)
        chemins.append(os.path.join(SORTIE, f"{i:02d}.jpg"))
        im.save(chemins[-1], quality=92)
    return chemins


if __name__ == "__main__":
    for c in faire():
        print(c)
    sys.exit(0)

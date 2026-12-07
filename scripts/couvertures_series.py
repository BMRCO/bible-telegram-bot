"""Illustrations 16:9 des six series YouTube (BC, 7 dec. 2026 : « faz as capas »).

Les six playlists converties en « émissions » demandent deux images 16:9 :
  - bannière : l'icone a gauche, le titre et le sous-titre a droite ;
  - arrière-plan : le halo et l'icone en grand, sans texte (YouTube y pose le titre).
Meme style que les couvertures carrees (couvertures.py) : memes palettes et icones.
Les images sont posees a la main dans YouTube Studio (l'API ne le permet pas).

Usage : python scripts/couvertures_series.py [dossier]   (defaut : couvertures_series/)
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import couvertures as cv  # noqa: E402

W, H = 2560, 1440

SERIES = [
    # (fichier, titre, sous-titre, icone, palette)
    ("bible-audio", "Bible audio", "lue à voix haute", "casque", "marine"),
    ("apprendre", "Apprendre", "à lire la Bible", "livre", "or"),
    ("prieres", "Prières", "de la Bible", "croix", "pourpre"),
    ("pour-dormir", "La Bible", "pour dormir", "lune", "nuit"),
    ("paraboles", "Paraboles", "de Jésus", "arche", "brun"),
    ("lire-comprendre", "Lire et comprendre", "la Bible", "livre", "vert"),
]


def _fond(palette, cx, cy, rayon):
    fond, halo, _, _ = cv.PALETTES[palette]
    img = Image.new("RGB", (W, H), fond)
    lum = Image.new("L", (W, H), 0)
    ImageDraw.Draw(lum).ellipse((cx - rayon, cy - rayon, cx + rayon, cy + rayon), fill=255)
    lum = lum.filter(ImageFilter.GaussianBlur(rayon * 0.5))
    return Image.composite(Image.new("RGB", (W, H), halo), img, lum.point(lambda v: int(v * 0.55)))


def _icone(img, icone, palette, cx, cy, echelle, opacite=255):
    """L'icone de couvertures.py (dessinee pour 240 px) agrandie, avec sa lueur."""
    _, _, c_icone, _ = cv.PALETTES[palette]
    cote = 400
    petit = Image.new("RGBA", (cote, cote), (0, 0, 0, 0))
    d = ImageDraw.Draw(petit)
    if icone == "lune":
        cv._lune(d, cote // 2, cote // 2, c_icone + (opacite,), (0, 0, 0, 0))
    else:
        cv.ICONES[icone](d, cote // 2, cote // 2, c_icone + (opacite,))
    n = int(cote * echelle)
    grand = petit.resize((n, n), Image.LANCZOS)
    calque = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    calque.alpha_composite(grand, (int(cx - n / 2), int(cy - n / 2)))
    lueur = calque.filter(ImageFilter.GaussianBlur(40 * echelle))
    img = img.convert("RGBA")
    img.alpha_composite(lueur)
    img.alpha_composite(lueur)
    img.alpha_composite(calque)
    return img


def banniere(chemin, titre, sous_titre, icone, palette):
    _, _, _, c_texte = cv.PALETTES[palette]
    fond = cv.PALETTES[palette][0]
    cx_ic, cy = 760, H // 2
    img = _icone(_fond(palette, cx_ic, cy, 620), icone, palette, cx_ic, cy - 20, 2.1)
    d = ImageDraw.Draw(img)
    x0, largeur = 1240, W - 1240 - 180
    f = cv._police(d, titre, 230, largeur)
    fs = cv._police(d, sous_titre, 130, largeur)
    fl = ImageFont.truetype(cv.FONT, 64)
    hauteur = f.size + 40 + fs.size
    y = cy - hauteur // 2 - 40
    d.text((x0, y), titre, font=f, fill=c_texte)
    d.text((x0, y + f.size + 40), sous_titre, font=fs, fill=c_texte)
    gris = tuple(int(a * 0.75 + b * 0.25) for a, b in zip(c_texte, fond))
    d.line([(x0, y + hauteur + 70), (x0 + 160, y + hauteur + 70)], fill=gris, width=4)
    d.text((x0, y + hauteur + 110), "Bible Louis Segond 1910 · LaBible.app", font=fl, fill=gris)
    img.convert("RGB").save(chemin, "JPEG", quality=92)


def arriere_plan(chemin, icone, palette):
    cx, cy = int(W * 0.62), H // 2
    img = _icone(_fond(palette, cx, cy, 900), icone, palette, cx, cy, 3.4, opacite=150)
    img.convert("RGB").save(chemin, "JPEG", quality=92)


def main():
    dossier = sys.argv[1] if len(sys.argv) > 1 else "couvertures_series"
    os.makedirs(dossier, exist_ok=True)
    for fichier, titre, sous, icone, palette in SERIES:
        banniere(os.path.join(dossier, f"{fichier}-banniere.jpg"), titre, sous, icone, palette)
        arriere_plan(os.path.join(dossier, f"{fichier}-arriere-plan.jpg"), icone, palette)
        print("✅", fichier)


if __name__ == "__main__":
    main()

"""couverture_ig.py : couverture verticale des videos horizontales sur Instagram.

BC, 25 dec. 2026 : une video 16:9 est coupee dans la grille du profil et son
texte devient illisible. On envoie donc une couverture 1080x1920 avec le titre
et la reference, tout le texte dans la zone 3:4 que la grille affiche
(y = 240 a 1680). Image : ep["couverture_image"] (sans visage), sinon une image
de la video, floutee pour que son texte ne se lise pas.

  python couverture_ig.py image.jpg "Titre" "Reference" sortie.jpg
"""
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ICI = os.path.dirname(os.path.abspath(__file__))
L, H = 1080, 1920
HAUT = 330                       # debut du texte, dans la zone visible de la grille
OR, BLANC = (236, 190, 96), (245, 240, 230)


def _police(nom, taille):
    return ImageFont.truetype(os.path.join(ICI, "fonts", nom), taille)


def _lignes(d, texte, police, largeur):
    out, cur = [], ""
    for mot in texte.split(" "):
        essai = f"{cur} {mot}".strip()
        if not cur or d.textlength(essai, font=police) <= largeur:
            cur = essai
        else:
            out.append(cur)
            cur = mot
    return out + [cur]


def horizontale(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height", "-of", "csv=p=0:s=x", video],
                       capture_output=True, text=True, check=True)
    l, h = r.stdout.strip().split("x")[:2]
    return int(l) > int(h)


def faire(image, titre, reference, sortie="/tmp/couverture_ig.jpg", flou=False):
    im = Image.open(image).convert("RGB")
    e = max(L / im.width, H / im.height)
    im = im.resize((round(im.width * e), round(im.height * e)), Image.LANCZOS)
    x, y = (im.width - L) // 2, (im.height - H) // 2
    im = im.crop((x, y, x + L, y + H))
    if flou:
        im = im.filter(ImageFilter.GaussianBlur(28))
    # voile sombre en haut, derriere le texte
    voile = Image.new("L", (1, H), 0)
    for k in range(H):
        voile.putpixel((0, k), 185 if k < 800 else max(0, round(185 * (1250 - k) / 450)))
    im.paste((8, 10, 16), (0, 0), voile.resize((L, H)))
    d = ImageDraw.Draw(im)
    for taille in range(120, 59, -6):          # le titre tient en 4 lignes
        f = _police("DMSerifDisplay-Regular.ttf", taille)
        lignes = _lignes(d, titre, f, L - 200)
        if len(lignes) <= 4 and max(d.textlength(x, font=f) for x in lignes) <= L - 200:
            break
    y = HAUT
    for ligne in lignes:
        d.text((L / 2, y), ligne, font=f, fill=BLANC, anchor="ma")
        y += round(taille * 1.18)
    y += 30
    d.line([(L / 2 - 70, y), (L / 2 + 70, y)], fill=OR, width=3)
    d.text((L / 2, y + 32), reference, font=_police("Poppins-Medium.ttf", 44), fill=OR, anchor="ma")
    logo = Image.open(os.path.join(ICI, "assets", "logo-labible.png")).convert("RGBA")
    logo.thumbnail((56, 56))
    im.paste(logo, (70, 1590), logo)
    d.text((138, 1597), "LaBible.app", font=_police("Poppins-Medium.ttf", 28), fill=BLANC)
    im.save(sortie, quality=92)
    return sortie


def pour_episode(ep, video):
    """Chemin de la couverture, ou None si la video est deja verticale."""
    if ep.get("couverture_fichier"):       # couverture deja faite par la serie
        return ep["couverture_fichier"]
    if not horizontale(video):
        return None
    titre, *reste = [x.strip() for x in ep["publication"]["titre_youtube"].split("|")]
    reference = reste[0] if len(reste) > 1 else ep["reference_finale"]
    image = ep.get("couverture_image")
    if image:
        return faire(os.path.join(ICI, image), titre, reference)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-ss", "8", "-i", video,
                    "-frames:v", "1", "/tmp/couverture_fond.png"], check=True)
    return faire("/tmp/couverture_fond.png", titre, reference, flou=True)


if __name__ == "__main__":
    print(faire(*sys.argv[1:5]))

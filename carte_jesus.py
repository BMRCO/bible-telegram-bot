"""Carrousel « Jésus-Christ, hier, aujourd'hui et éternellement » (BC, 24 dec. 2026).

Quatre tableaux, quatre paroles de la Bible LSG 1910, rien d'autre :
  Luc 2:11, Jean 19:30, Matthieu 28:6, Apocalypse 22:12, et Hébreux 13:8 en pied.
Pas de visage, pas de figure humaine, rien des fetes (regles de BC).

  python carte_jesus.py            fabrique les images (echantillons/carte_jesus/)
  python carte_jesus.py --video    fabrique aussi le Short
  python carte_jesus.py --publier  publie : carrousel Instagram, Facebook, Threads,
                                   album Telegram, epingle Pinterest, Short YouTube
                                   et Dailymotion, version TikTok au canal prive.
Une seule fois (carte_jesus_publie.json).
"""
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import lire_comprendre as lc  # noqa: E402

SORTIE = os.path.join(ICI, "echantillons", "carte_jesus")
REGISTRE = os.path.join(ICI, "carte_jesus_publie.json")
MUSIQUE = os.path.join(ICI, "music_meditation", "cynicmusic-calm-ambient-1.mp3")
OR, BLANC, NUIT = (236, 190, 96), (245, 240, 230), (8, 10, 16)

TABLEAUX = [
    ("jesus-1.jpg", ["IL VOUS EST NÉ", "UN SAUVEUR"], "Luc 2:11", OR),   # page : Luc 2:10-11
    ("jesus-2.jpg", ["TOUT EST", "ACCOMPLI"], "Jean 19:30", (214, 72, 60)),
    ("jesus-3.jpg", ["IL EST", "RESSUSCITÉ"], "Matthieu 28:6", (120, 190, 240)),
    ("jesus-4.jpg", ["JE VIENS", "BIENTÔT"], "Apocalypse 22:12", OR),
]
PIED = "Hébreux 13:8"
# Sur la page de chaque parole, le verset entier ; Luc 2:11 commence au milieu
# d'une phrase, on lit donc depuis le v. 10 (jamais un verset isole sans sens).
PAGE = {"Luc 2:11": "Luc 2:10-11"}


def police(nom, taille):
    return ImageFont.truetype(os.path.join(ICI, "fonts", nom), taille)


def serif(t):
    return police("DMSerifDisplay-Regular.ttf", t)


def sans(t):
    return police("Poppins-Medium.ttf", t)


def ital(t):
    return police("EBGaramond-Italic.ttf", t)


def espace(d, t, f, tr):
    return sum(d.textlength(c, font=f) + tr for c in t) - tr


def ecrire_espace(d, x, y, t, f, c, tr):
    for ch in t:
        d.text((x, y), ch, font=f, fill=c)
        x += d.textlength(ch, font=f) + tr


def reference(d, cx, y, ref, f, c):
    r = ref.upper()
    w = espace(d, r, f, 3)
    d.line([(cx - w / 2 - 70, y + f.size * 0.65), (cx - w / 2 - 16, y + f.size * 0.65)], fill=c, width=2)
    d.line([(cx + w / 2 + 16, y + f.size * 0.65), (cx + w / 2 + 70, y + f.size * 0.65)], fill=c, width=2)
    ecrire_espace(d, cx - w / 2, y, r, f, c, 3)


def lignes(d, texte, f, largeur):
    mots, out, cur = texte.split(" "), [], ""          # l'espace insecable reste colle
    for m in mots:
        t = (cur + " " + m).strip()
        if d.textlength(t, font=f) > largeur and cur:
            out.append(cur)
            cur = m
        else:
            cur = t
    if cur:
        out.append(cur)
    return out


def logo(im, d, x, y):
    lg = Image.open(os.path.join(ICI, "assets", "logo-labible.png")).convert("RGBA")
    lg.thumbnail((44, 44))
    im.paste(lg, (x, y), lg)
    d.text((x + 52, y + 6), "LaBible.app", font=sans(20), fill=(200, 200, 210))


def tableau(fn, w, h, fondu_droite=True):
    im = Image.open(os.path.join(ICI, "assets", "cartes", fn)).convert("RGB")
    r = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * r) + 1, round(im.height * r) + 1), Image.LANCZOS)
    x = 0 if fondu_droite else max(0, int(im.width * 0.28) - w // 2)
    x = min(x, im.width - w)
    y = (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def synthese(W=1080, H=1350):
    """Les quatre tableaux l'un sous l'autre, Hebreux 13:8 en pied."""
    pied_h = 160
    ph = (H - pied_h) // 4
    im = Image.new("RGB", (W, H), NUIT)
    d = ImageDraw.Draw(im)
    for i, (fn, tit, ref, c) in enumerate(TABLEAUX):
        y0 = i * ph
        t = tableau(fn, W, ph)
        g = Image.new("L", (W, ph))
        gd = ImageDraw.Draw(g)
        for x in range(W):
            gd.line([(x, 0), (x, ph)], fill=int(max(0, min(1, (x - 380) / 420)) * 190))
        t = Image.composite(Image.new("RGB", (W, ph), (6, 8, 14)), t, g)
        im.paste(t, (0, y0))
        f = serif(74 if len(max(tit, key=len)) < 11 else 60)
        lh = f.size * 1.02
        ty = y0 + ph / 2 - (len(tit) * lh + 46) / 2
        for k, l in enumerate(tit):
            w = d.textlength(l, font=f)
            d.text((780 - w / 2 + 3, ty + k * lh + 3), l, font=f, fill=(0, 0, 0))
            d.text((780 - w / 2, ty + k * lh), l, font=f, fill=c if k == len(tit) - 1 else BLANC)
        reference(d, 780, ty + len(tit) * lh + 14, ref, sans(24), c)
        if i:
            d.line([(0, y0), (W, y0)], fill=(0, 0, 0), width=4)
    fy = H - pied_h
    d.rectangle([0, fy, W, H], fill=(10, 16, 34))
    d.line([(0, fy), (W, fy)], fill=OR, width=2)
    t = f"« {lc.verset(PIED)} »"
    f = ital(44)
    while d.textlength(t, font=f) > W - 80:
        f = ital(f.size - 1)
    d.text(((W - d.textlength(t, font=f)) / 2, fy + 26), t, font=f, fill=BLANC)
    reference(d, W / 2, fy + 88, PIED, sans(22), OR)
    logo(im, d, 28, H - 56)
    return im


def page(fn, tit, ref, c, W=1080, H=1350):
    """Une parole : le tableau en haut, le verset entier en bas, centre."""
    ref = PAGE.get(ref, ref)
    haut = 820
    im = Image.new("RGB", (W, H), NUIT)
    t = tableau(fn, W, haut, fondu_droite=False)
    g = Image.new("L", (W, haut))
    gd = ImageDraw.Draw(g)
    for y in range(haut):
        gd.line([(0, y), (W, y)], fill=int(max(0, (y - haut * 0.55) / (haut * 0.45)) * 255))
    im.paste(Image.composite(Image.new("RGB", (W, haut), NUIT), t, g), (0, 0))
    d = ImageDraw.Draw(im)
    f = serif(96 if len(max(tit, key=len)) < 11 else 80)
    fv = ital(54)
    vl = lignes(d, f"«\u00a0{lc.verset(ref)}\u00a0»", fv, W - 130)
    bloc = len(tit) * f.size * 1.02 + 34 + len(vl) * fv.size * 1.22 + 30 + 34
    y = max(haut - 200, (haut - 200 + H - 70) / 2 - bloc / 2)
    for k, l in enumerate(tit):
        w = d.textlength(l, font=f)
        d.text(((W - w) / 2 + 3, y + 3), l, font=f, fill=(0, 0, 0))
        d.text(((W - w) / 2, y), l, font=f, fill=c if k == len(tit) - 1 else BLANC)
        y += f.size * 1.02
    y += 34
    for l in vl:
        d.text(((W - d.textlength(l, font=fv)) / 2, y), l, font=fv, fill=BLANC)
        y += fv.size * 1.22
    reference(d, W / 2, y + 30, ref, sans(28), c)
    logo(im, d, 28, H - 56)
    return im


def fin(W=1080, H=1350):
    im = tableau("jesus-4.jpg", W, H, fondu_droite=False).filter(ImageFilter.GaussianBlur(6))
    im = Image.blend(im, Image.new("RGB", (W, H), NUIT), 0.55)
    d = ImageDraw.Draw(im)
    f = serif(84)
    texte = lc.verset(PIED)
    ls = lignes(d, texte, f, W - 160)
    y = H / 2 - len(ls) * f.size * 1.1 / 2 - 40
    for l in ls:
        d.text(((W - d.textlength(l, font=f)) / 2 + 3, y + 3), l, font=f, fill=(0, 0, 0))
        d.text(((W - d.textlength(l, font=f)) / 2, y), l, font=f, fill=BLANC)
        y += f.size * 1.1
    reference(d, W / 2, y + 30, PIED, sans(30), OR)
    logo(im, d, 28, H - 56)
    return im


def faire():
    os.makedirs(SORTIE, exist_ok=True)
    images = [synthese()] + [page(*t) for t in TABLEAUX] + [fin()]
    chemins = []
    for i, im in enumerate(images):
        chemins.append(os.path.join(SORTIE, f"{i:02d}.jpg"))
        im.save(chemins[-1], quality=92)
    return chemins


def video():
    """Short 9:16 : les pages 2 a 6 puis la synthese, 5 s chacune, musique CC0."""
    cartes = faire()
    ordre = cartes[1:] + cartes[:1]
    d = os.path.join(SORTIE, "video")
    os.makedirs(d, exist_ok=True)
    plans = []
    for i, c in enumerate(ordre):
        carte = Image.open(c).convert("RGB")
        fd = carte.resize((1920 * carte.width // carte.height, 1920)).filter(ImageFilter.GaussianBlur(24))
        x = (fd.width - 1080) // 2
        fd = Image.blend(fd.crop((x, 0, x + 1080, 1920)), Image.new("RGB", (1080, 1920), NUIT), 0.5)
        fd.paste(carte, (0, (1920 - carte.height) // 2))
        plans.append(os.path.join(d, f"v{i:02d}.jpg"))
        fd.save(plans[-1], quality=93)
    n, par, fondu = len(plans), 5.0, 0.6
    total = n * par - (n - 1) * fondu
    cmd = ["ffmpeg", "-loglevel", "error", "-y"]
    for p in plans:
        cmd += ["-loop", "1", "-t", str(par), "-framerate", "30", "-i", p]
    cmd += ["-stream_loop", "-1", "-i", MUSIQUE]
    filt, prec, off = [], "0:v", 0.0
    for i in range(1, n):
        off += par - fondu
        filt.append(f"[{prec}][{i}:v]xfade=transition=fade:duration={fondu}:offset={off:.2f}[x{i}]")
        prec = f"x{i}"
    filt.append(f"[{prec}]format=yuv420p,fade=t=in:d=0.6,fade=t=out:st={total - 1:.2f}:d=1[v]")
    filt.append(f"[{n}:a]atrim=0:{total:.2f},asetpts=PTS-STARTPTS,volume=0.6,"
                f"afade=t=in:d=1.5,afade=t=out:st={total - 2.5:.2f}:d=2.5[a]")
    sortie = os.path.join(SORTIE, "carte_jesus.mp4")
    cmd += ["-filter_complex", ";".join(filt), "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "20", "-r", "30", "-c:a", "aac", "-b:a", "160k",
            "-t", f"{total:.2f}", "-movflags", "+faststart", sortie + ".tmp.mp4"]
    subprocess.run(cmd, check=True)
    os.replace(sortie + ".tmp.mp4", sortie)
    return sortie


def corps():
    l = [f"« {lc.verset(PIED)} »", f"{PIED}, Bible Louis Segond 1910.", ""]
    for _, tit, ref, _ in TABLEAUX:
        ref = PAGE.get(ref, ref)
        l.append(f"{ref} : « {lc.verset(ref)} »")
    return "\n".join(l)


TAGS = "#Jésus #Bible #LouisSegond #ParoleDeDieu #Évangile"


def legende(reseau):
    import bot
    lien = bot.parse_ref_to_chapter_url(PIED)
    if reseau == "telegram":
        return (f"<b>« {lc.verset(PIED)} »</b>\n<i>{PIED}</i>\n\n"
                + "\n".join(f"{PAGE.get(r, r)} : « {lc.verset(PAGE.get(r, r))} »" for _, _, r, _ in TABLEAUX)
                + f"\n\n📖 <a href=\"{lien}\">Lire sur LaBible.app</a>")
    if reseau == "threads":
        return f"« {lc.verset(PIED)} »\n{PIED}, Bible Louis Segond 1910.\n\n📖 {lien}"
    lire = "📖 Lire la Bible sur LaBible.app : lien en bio" if reseau == "ig" else f"📖 {lien}"
    return f"{corps()}\n\n{lire}\n\n{TAGS}"


def publier():
    import bot
    import carrousel_prieres as cp
    if os.path.exists(REGISTRE) and json.load(open(REGISTRE)).get("publie"):
        print("✅ Déjà publié")
        return
    cp.legende = legende                      # memes fonctions d'envoi, autre legende
    chemins = faire()
    urls = cp.urls_publiques(chemins)
    res = {
        "instagram": bot.publier("Instagram carrousel", cp.instagram, urls),
        "facebook": bot.publier("Facebook album", cp.facebook, chemins),
        "threads": bot.publier("Threads carrousel", cp.threads, urls),
        "telegram": bot.publier("Telegram album", cp.telegram, chemins) or "ok",
    }
    cat = {"emoji": "✝️", "tag": "#Jésus"}
    bot.social_caption = lambda *a, **k: legende("pinterest")
    res["pinterest"] = bot.publier("Pinterest", bot.post_to_pinterest, chemins[0], PIED,
                                   lc.verset(PIED), cat, "jesus")
    v = video()
    ep = {
        "id": "carte-jesus-christ", "nom_serie": "LaBible.app", "reference_finale": PIED,
        "playlist": "lire_comprendre", "registre": REGISTRE,
        "publication": {
            "titre_youtube": "Jésus-Christ est le même hier, aujourd'hui, et éternellement | Hébreux 13:8 | Bible LSG 1910",
            "texte": corps(), "hashtags": TAGS,
            "tags": ["Jésus-Christ", "Hébreux 13:8", "Évangile", "Bible", "Louis Segond"],
        },
    }
    os.environ["SEULEMENT_YOUTUBE"] = "1"     # les autres reseaux ont le carrousel
    res["youtube"] = lc.publier_episode(ep, v)
    os.environ.pop("SEULEMENT_YOUTUBE")
    res["dailymotion"] = lc.envoyer_dailymotion(ep, v)
    try:
        import tiktok_court
        tiktok_court.envoyer_fichier(v, f"« {lc.verset(PIED)} »\n{PIED}, Bible Louis Segond 1910.\n\n"
                                        "#Jésus #Bible #LouisSegond #Évangile #ParoleDeDieu")
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  TikTok : {e}")
    reg = json.load(open(REGISTRE)) if os.path.exists(REGISTRE) else {}
    reg.update({k: v for k, v in res.items() if isinstance(v, (str, int, type(None)))})
    reg["publie"] = True
    json.dump(reg, open(REGISTRE, "w"), ensure_ascii=False, indent=1)
    bot.finaliser("carte Jesus-Christ")


if __name__ == "__main__":
    if "--publier" in sys.argv:
        publier()
    elif "--video" in sys.argv:
        print(video())
    else:
        for c in faire():
            print(c)
    sys.exit(0)

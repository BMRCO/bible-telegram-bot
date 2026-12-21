"""
carrousel_prieres.py : carrousel « Les différentes prières dans la Bible »
(BC, 21 dec. 2026 : « os diferentes tipos de oração presentes na Bíblia,
versículos simples para explicar, poderia entrar no como orar »).

Une carte par type de priere : le nom du type (seul texte de notre part) et un
verset LSG 1910 lu dans bible/lsg1910.json, tel quel. Format 1080x1350 (4:5).

  python carrousel_prieres.py            -> cartes dans echantillons/carrousel_prieres/
  python carrousel_prieres.py --publier  -> Instagram et Facebook (carrousel), Threads,
                                            Telegram (album) ; une seule fois (registre)

Approuve par BC le 21 dec. 2026, publie le samedi 26 dec. (carrousel_prieres.yml).
"""
import json
import time
import os
import sys

import requests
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


REGISTRE = "carrousel_prieres_publie.json"
GRAPH = "https://graph.facebook.com/v25.0"


def legende(reseau):
    import bot
    texte = lc.verset(INTRO)
    lien = bot.parse_ref_to_chapter_url(INTRO)
    tags = "#Prière #Bible #LouisSegond #CommentPrier #ParoleDeDieu"
    corps = f"{TITRE}\n\n« {texte} »\n{INTRO}, Bible Louis Segond 1910."
    if reseau == "telegram":
        return f"<b>{TITRE}</b>\n\n« {texte} »\n<i>{INTRO}</i>\n\n📖 <a href=\"{lien}\">Lire sur LaBible.app</a>"
    if reseau == "threads":
        return f"{corps}\n\n📖 {lien}"
    lire = "📖 Lire la Bible sur LaBible.app : lien en bio" if reseau == "ig" else f"📖 {lien}"
    return f"{corps}\n\n{lire}\n\n{tags}"


def urls_publiques(chemins):
    import bot
    urls = []
    for c in chemins:
        u = bot.heberger_image(c, "Carrousel (hébergement)")
        if not u:
            raise RuntimeError(f"image non hébergée : {c}")
        urls.append(u.replace("/upload/", "/upload/f_jpg/") if "cloudinary.com" in u else u)
    return urls


def attendre_ig(cid, tok):
    for _ in range(10):
        time.sleep(6)
        st = requests.get(f"{GRAPH}/{cid}", params={"fields": "status_code", "access_token": tok},
                          timeout=30).json().get("status_code", "")
        if st == "FINISHED":
            return
        if st == "ERROR":
            raise RuntimeError(f"conteneur {cid} en ERROR")
    raise RuntimeError(f"conteneur {cid} jamais pret")


def instagram(urls):
    import bot
    tok, ig = bot.FB_PAGE_TOKEN, bot.IG_ACCOUNT_ID
    enfants = []
    for u in urls:
        r = requests.post(f"{GRAPH}/{ig}/media", data={"image_url": u, "is_carousel_item": "true",
                                                       "access_token": tok}, timeout=60)
        r.raise_for_status()
        enfants.append(r.json()["id"])
    for c in enfants:
        attendre_ig(c, tok)
    r = requests.post(f"{GRAPH}/{ig}/media", data={"media_type": "CAROUSEL", "children": ",".join(enfants),
                                                   "caption": legende("ig"), "access_token": tok}, timeout=60)
    r.raise_for_status()
    cid = r.json()["id"]
    attendre_ig(cid, tok)
    r = requests.post(f"{GRAPH}/{ig}/media_publish", data={"creation_id": cid, "access_token": tok}, timeout=60)
    r.raise_for_status()
    print(f"✅ Instagram carrousel publié — {r.json().get('id')}")
    return r.json().get("id")


def facebook(chemins):
    import bot
    tok, page = bot.FB_PAGE_TOKEN, bot.FB_PAGE_ID
    ids = []
    for c in chemins:
        with open(c, "rb") as f:
            r = requests.post(f"{GRAPH}/{page}/photos", data={"published": "false", "access_token": tok},
                              files={"source": f}, timeout=60)
        r.raise_for_status()
        ids.append(r.json()["id"])
    data = {"message": legende("fb"), "access_token": tok}
    for i, pid in enumerate(ids):
        data[f"attached_media[{i}]"] = json.dumps({"media_fbid": pid})
    r = requests.post(f"{GRAPH}/{page}/feed", data=data, timeout=60)
    r.raise_for_status()
    print(f"✅ Facebook album publié — {r.json().get('id')}")
    return r.json().get("id")


def threads(urls):
    import bot
    tok = bot.THREADS_ACCESS_TOKEN
    base = "https://graph.threads.net/v1.0/me/threads"
    enfants = []
    for u in urls[:20]:
        r = requests.post(base, data={"media_type": "IMAGE", "image_url": u, "is_carousel_item": "true",
                                      "access_token": tok}, timeout=60)
        r.raise_for_status()
        enfants.append(r.json()["id"])
    time.sleep(20)
    r = requests.post(base, data={"media_type": "CAROUSEL", "children": ",".join(enfants),
                                  "text": legende("threads"), "access_token": tok}, timeout=60)
    r.raise_for_status()
    cid = r.json()["id"]
    time.sleep(20)
    r = requests.post("https://graph.threads.net/v1.0/me/threads_publish",
                      data={"creation_id": cid, "access_token": tok}, timeout=60)
    r.raise_for_status()
    print(f"✅ Threads carrousel publié — {r.json().get('id')}")
    return r.json().get("id")


def telegram(chemins):
    import bot
    for lot in (chemins[:10], chemins[10:]):
        if not lot:
            continue
        media, files = [], {}
        for i, c in enumerate(lot):
            cle = f"p{i}"
            m = {"type": "photo", "media": f"attach://{cle}"}
            if i == 0 and lot[0] == chemins[0]:          # legende sur la 1re image seulement
                m.update({"caption": legende("telegram"), "parse_mode": "HTML"})
            media.append(m)
            files[cle] = open(c, "rb")
        r = requests.post(f"https://api.telegram.org/bot{bot.TOKEN}/sendMediaGroup",
                          data={"chat_id": bot.CHANNEL, "media": json.dumps(media)}, files=files, timeout=120)
        for f in files.values():
            f.close()
        r.raise_for_status()
    print("✅ Telegram album publié")


def publier_tout():
    import bot
    if os.path.exists(REGISTRE) and json.load(open(REGISTRE)).get("publie"):
        print("✅ Déjà publié")
        return
    chemins = faire()
    urls = urls_publiques(chemins)
    res = {
        "instagram": bot.publier("Instagram carrousel", instagram, urls),
        "facebook": bot.publier("Facebook album", facebook, chemins),
        "threads": bot.publier("Threads carrousel", threads, urls),
        "telegram": bot.publier("Telegram album", telegram, chemins) or "ok",
    }
    res["publie"] = True
    json.dump(res, open(REGISTRE, "w"), ensure_ascii=False, indent=1)
    bot.finaliser("carrousel prieres")


if __name__ == "__main__":
    if "--publier" in sys.argv:
        publier_tout()
    else:
        for c in faire():
            print(c)
    sys.exit(0)

"""derniers_temps.py : serie de Shorts « Les derniers temps » (YouTube seulement).

Decision de BC (14 novembre 2026) : une playlist de Shorts sur les prophéties
des derniers temps, et « essa serie tem que ser especial ». Elle a donc son
propre visuel, distinct des Shorts quotidiens de bot.py :

  - un ciel de nuit, presque noir, ou une aube d'or monte lentement sur
    l'horizon pendant toute la video (le jour qui vient) ;
  - en tete, un sablier et « LES DERNIERS TEMPS » en capitales espacees ;
  - le verset en EB Garamond, la reference en or ;
  - le carton de cloture habituel (LaBible.app, Gratuit · Sans publicite).

Rien n'est ajoute au texte biblique : seulement le verset, sa reference et le
nom de la serie. Aucune actualite, aucune date, aucun commentaire.

Versets : la liste du theme « derniers-temps » du site (data/versets_themes.json
du depot labible.app, page labible.app/versets/derniers-temps), entrelacee avec
les propheties de l'Ancien Testament de derniers_temps_at.json (21 nov. 2026 ;
revues le 22 nov. : seulement des versets qui se comprennent seuls, ou avec
le verset voisin en plage « Livre C:V-W »).
Progression : progress_derniers_temps.json ({"index": N}) ; deja_publie saute
tout verset deja sorti. Deux par jour depuis le 21 nov. 2026 (12h00 et ~17h UTC).

Publication (decision de BC, 14 nov. 2026 : « em todas as plataformas ») :
YouTube (Short, playlist « ⏳ Les derniers temps » creee si elle manque,
playlists des autres themes qui contiennent le verset, premier commentaire),
Telegram, Facebook (reel), Instagram (reel), Threads et Pinterest (image tiree
de la video). Une plateforme qui echoue n'empeche pas les autres.

    python derniers_temps.py                    -> verset suivant
    python derniers_temps.py "Matthieu 24:35"   -> verset precis (progression intacte)
    ESSAI=1 python derniers_temps.py            -> video dans echantillons/, rien n'est publie

N'affiche jamais de jeton ni de secret.
"""
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from bot import (APP_URL, clean_text, strip_rubric, load_verse, slugify_book, publier,
                 signaler_echec, finaliser, load_json, save_json, wrap_text_with_quotes)
from musique_revendiquee import libres
import yt_themes
import bot

SLUG = "derniers-temps"
PROGRESS_FILE = "progress_derniers_temps.json"
VIDEOS_FILE = "videos_derniers_temps.json"
ESSAI = os.environ.get("ESSAI") == "1"

W, H, FPS = 1080, 1920, 30
DUREE = 25.0  # 25 nov. 2026 : le verset entier reste ~9 s (BC)
FONT = "fonts/EBGaramond-Regular.ttf"
FONT_IT = "fonts/EBGaramond-Italic.ttf"

# Couleurs de la serie
NUIT_HAUT = np.array([4, 5, 14], float)
NUIT_BAS = np.array([12, 12, 30], float)
AUBE = np.array([228, 168, 92], float)
OR = (226, 190, 118)
OR_PALE = (200, 172, 120)
CREME = (244, 236, 218)


# ─── Versets ────────────────────────────────────────────────────────────────
EXTRA_FILE = "derniers_temps_at.json"
RETOUR_FILE = "derniers_temps_retour.json"
ANCRE_RETOUR = 31          # progress_derniers_temps.json le 9 dec. 2026
# Regle de BC (9 dec. 2026) : jamais un verset isole qui n'a pas de sens seul.
REMPLACER = {
    "Actes 1:7": "Actes 1:6-7",
    "Michée 4:3": "Michée 4:2-3",
    "Malachie 3:17": "Malachie 3:16-17",
    "Hébreux 10:25": "Hébreux 10:24-25",
    # Liste de BC (9 dec. 2026) : passages entiers au lieu de versets epars ; les
    # autres versets du passage sortent plus loin (deja couverts).
    "Luc 21:25": "Luc 21:25-26",
    "2 Timothée 3:1": "2 Timothée 3:1-5",
    "1 Thessaloniciens 5:4": "1 Thessaloniciens 5:4-6",
    "1 Thessaloniciens 5:9": "1 Thessaloniciens 5:7-9",
    "Sophonie 1:15": "Sophonie 1:14-16",
    "Sophonie 1:18": "Sophonie 1:17-18",
    "Apocalypse 21:1": "Apocalypse 21:1-2",
    "Joël 2:30": "Joël 2:30-32",
    "Joël 2:28": "Joël 2:28-29",
    "Apocalypse 7:14": "Apocalypse 7:14-17",
    # Matthieu 24 (BC, 11 dec. 2026 : « Mateus 24 e 25 tem varios ») : passages entiers
    "Matthieu 24:6": "Matthieu 24:6-8",
    "Matthieu 24:11": "Matthieu 24:11-13",
    "Matthieu 24:24": "Matthieu 24:23-26",
    "Matthieu 24:37": "Matthieu 24:37-39",
    "Matthieu 24:46": "Matthieu 24:45-47",
    "Apocalypse 21:3": "Apocalypse 21:3-4",
    "Apocalypse 21:23": "Apocalypse 21:23-25",
    "Apocalypse 14:7": "Apocalypse 14:6-7",
    "Daniel 12:9": "Daniel 12:8-9",
    "Ésaïe 25:8": "Ésaïe 25:7-8",
    "Romains 13:11": "Romains 13:11-12",
    "2 Thessaloniciens 1:10": None,   # « Ils auront pour chatiment » : contexte trop long
    "Apocalypse 19:16": None,         # « Il avait sur son vetement » : contexte trop long
    "Apocalypse 21:27": None,         # « Il n'entrera chez elle »
    "1 Corinthiens 1:8": None,        # « Il vous affermira » : contexte trop long
    "Ésaïe 2:4": None,                # meme texte que Michée 4:2-3
}


def refs_du_theme():
    """Versets du theme du site, entrelaces avec les propheties de l'Ancien Testament
    de derniers_temps_at.json (decision de BC, 21 nov. 2026 : plus de versets, sans
    repetition). Un verset deja publie est saute (deja_publie), quel que soit son rang."""
    t = yt_themes.themes()[SLUG]
    site = [f"{b} {c}:{v}" for b, c, v in t["refs"]]
    extra = load_json(EXTRA_FILE) if os.path.exists(EXTRA_FILE) else []
    vus, out = set(), []
    for i in range(max(len(site), len(extra))):
        for r in (site[i:i + 1] + extra[i:i + 1]):
            if r not in vus:
                vus.add(r); out.append(r)
    # BC, 9 dec. 2026 : « junta os versiculos da vinda de Jesus e arrebatamento ».
    # Ces versets passent en tete de ce qui restait a publier ce jour-la (index 31
    # de la progression, fixe pour que la liste ne bouge plus) ; un verset qu'ils
    # contiennent est retire plus loin dans la liste.
    retour = load_json(RETOUR_FILE) if os.path.exists(RETOUR_FILE) else []
    if retour:
        import deja_publie
        couverts = {k for r in retour for k in deja_publie.cles(r)}
        i = ANCRE_RETOUR
        reste = [r for r in out[i:] if r not in retour and not (set(deja_publie.cles(r)) & couverts)]
        out = out[:i] + retour + reste
    # Meme regle pour la suite de la liste : un verset qui ne se comprend pas seul
    # (« Il », « Ils », « Ses » sans le verset d'avant) prend son contexte, ou sort
    # de la liste s'il n'en a pas de court. Seulement apres l'ancre (deja publie
    # avant : liste inchangee), et sans publier deux fois le meme verset.
    import deja_publie
    debut, suite, couverts = out[:ANCRE_RETOUR], [], set()
    for r in out[ANCRE_RETOUR:]:
        r = REMPLACER.get(r, r)
        if not r:
            continue
        k = set(deja_publie.cles(r))
        if k & couverts:
            continue
        couverts |= k
        suite.append(r)
    return debut + suite


def lire_verset(ref):
    """« Livre C:V » ou, depuis le 22 nov. 2026, « Livre C:V-W » : un verset qui ne se
    comprend pas seul est publie avec le verset qui l'explique (BC : « junta o
    contexto do versiculo antes ou depois »)."""
    m = re.match(r"^(.+?)\s+(\d+):(\d+)(?:-(\d+))?$", ref.strip())
    if not m:
        raise ValueError(f"référence illisible : {ref}")
    livre, ch, v = m.group(1), int(m.group(2)), int(m.group(3))
    fin = int(m.group(4) or v)
    morceaux = []
    for n in range(v, fin + 1):
        try:
            t = load_verse(livre, ch, n)
        except KeyError:
            t = None
        if not t:
            raise ValueError(f"verset introuvable : {livre} {ch}:{n}")
        morceaux.append(clean_text(strip_rubric(t)).rstrip("."))
    if fin == v:
        return livre, ch, v, morceaux[0]
    # 9 dec. 2026 : les versets sont joints tels qu'ils sont ecrits, avec leur
    # propre ponctuation (aucun point ajoute). Le fichier de la Bible finit chaque
    # verset par un point : quand le verset suivant continue la phrase (minuscule),
    # ce point devient une virgule. Le dernier perd son point final.
    entiers = [clean_text(strip_rubric(load_verse(livre, ch, n))).strip() for n in range(v, fin + 1)]
    out = []
    for k, x in enumerate(entiers):
        suivant = entiers[k + 1] if k + 1 < len(entiers) else None
        if x.endswith(".") and not x.endswith(".."):
            if suivant is None:
                x = x[:-1]
            elif suivant[:1].islower():
                # dans la LSG 1910 ces fins de verset sont une virgule (parfois un
                # point-virgule) : la virgule garde la phrase lisible
                x = x[:-1] + ","
        out.append(x)
    return livre, ch, v, " ".join(out)


def _brut(livre, ch, n):
    try:
        t = load_verse(livre, ch, n)
    except KeyError:
        return None
    return clean_text(strip_rubric(t)).strip() if t else None


# Versets qui se comprennent seuls malgre la minuscule, et dont la jonction avec
# le verset d'avant perdrait la ponctuation (point-virgule devenu point dans le
# fichier) : laisses seuls.
SANS_CONTEXTE = set()


def avec_contexte(ref, maxi=3):
    """Regle de BC (9 dec. 2026) : « nunca versiculos isolados se nao tiver
    sentido ». Un verset qui commence au milieu d'une phrase (minuscule) prend
    le ou les versets d'avant ; un verset qui s'arrete au milieu d'une phrase
    (virgule, point-virgule, deux-points, sans ponctuation) prend le ou les
    suivants. Trois versets de plus au maximum de chaque cote."""
    if ref in SANS_CONTEXTE:
        return ref
    m = re.match(r"^(.+?)\s+(\d+):(\d+)(?:-(\d+))?$", ref.strip())
    if not m:
        return ref
    livre, ch, v = m.group(1), int(m.group(2)), int(m.group(3))
    fin = int(m.group(4) or v)
    for _ in range(maxi):
        t = _brut(livre, ch, v)
        if v > 1 and t and t[:1].islower() and _brut(livre, ch, v - 1):
            v -= 1
        else:
            break
    for _ in range(maxi):
        t = _brut(livre, ch, fin)
        if t and not t.rstrip().endswith((".", "!", "?", "»")) and _brut(livre, ch, fin + 1):
            fin += 1
        else:
            break
    return f"{livre} {ch}:{v}" + (f"-{fin}" if fin != v else "")


def chapter_url(livre, ch):
    return f"{APP_URL}/lsg/{slugify_book(livre)}/{ch}"


# ─── Image ──────────────────────────────────────────────────────────────────
def _font(path, size):
    return ImageFont.truetype(path, size)


def _texte_espace(draw, xy_centre, txt, font, fill, espace):
    """Texte en capitales espacees, centre sur x."""
    largeurs = [draw.textlength(c, font=font) for c in txt]
    total = sum(largeurs) + espace * (len(txt) - 1)
    x = xy_centre[0] - total / 2
    for c, w in zip(txt, largeurs):
        draw.text((x, xy_centre[1]), c, font=font, fill=fill)
        x += w + espace


def _sablier(draw, cx, cy, h, fill, largeur=3):
    w = h * 0.62
    draw.line([(cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2)], fill=fill, width=largeur)
    draw.line([(cx - w / 2, cy + h / 2), (cx + w / 2, cy + h / 2)], fill=fill, width=largeur)
    for s in (-1, 1):
        pts = []
        for i in range(21):
            t = i / 20
            y = cy - h / 2 + t * h
            x = cx + s * (w / 2 - 4) * (abs(1 - 2 * t) ** 0.8 * 0.92 + 0.08)
            pts.append((x, y))
        draw.line(pts, fill=fill, width=largeur)
    draw.polygon([(cx - w * 0.22, cy + h / 2 - 6), (cx + w * 0.22, cy + h / 2 - 6), (cx, cy + h * 0.12)],
                 fill=fill)


def calque_tete():
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    _sablier(d, W / 2, 236, 64, OR)
    _texte_espace(d, (W / 2, 300), "LES DERNIERS TEMPS", _font(FONT, 46), OR, 9)
    d.line([(W / 2 - 150, 384), (W / 2 + 150, 384)], fill=OR_PALE + (150,), width=2)
    return img


def calque_verset(texte, ref):
    """Une image par ligne du verset, puis une pour la reference et la signature :
    les lignes apparaissent l'une apres l'autre (22 nov. 2026, BC : le texte
    apparaissait trop vite, d'un bloc). Renvoie (lignes, pied), chaque element
    etant (image, y0, y1), la bande ou il est dessine."""
    d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    marge = 120
    taille = 74
    while taille > 36:
        f = _font(FONT, taille)
        lignes = wrap_text_with_quotes(d, texte, f, W - 2 * marge)
        lh = int(taille * 1.32)
        if lh * len(lignes) <= 860:
            break
        taille -= 2
    f = _font(FONT, taille)
    lignes = wrap_text_with_quotes(d, texte, f, W - 2 * marge)
    lh = int(taille * 1.32)
    fr = _font(FONT_IT, 50)
    hauteur = lh * len(lignes) + 46 + 60
    y = 470 + (900 - hauteur) / 2
    calques = []
    for l in lignes:
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        di = ImageDraw.Draw(img)
        lw = di.textlength(l, font=f)
        di.text(((W - lw) / 2, y), l, font=f, fill=CREME)
        calques.append((img, int(y - 10), int(y + lh + 20)))
        y += lh
    y += 46
    pied = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dp = ImageDraw.Draw(pied)
    rw = dp.textlength(ref, font=fr)
    dp.text(((W - rw) / 2, y), ref, font=fr, fill=OR)
    # Signature discrete, au-dessus de la bande que l'interface des Shorts recouvre
    fs = _font(FONT, 34)
    sig = "LaBible.app · LSG 1910"
    dp.text(((W - dp.textlength(sig, font=fs)) / 2, 1500), sig, font=fs, fill=OR_PALE)
    return calques, (pied, int(y - 10), 1560)


def calque_fin():
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f1, f2, f3 = _font(FONT_IT, 44), _font(FONT, 92), _font(FONT, 38)
    for txt, f, y, c in (("Lisez le chapitre entier sur", f1, 760, CREME),
                         ("LaBible.app", f2, 830, OR),
                         ("Gratuit · Sans publicité · LSG 1910", f3, 968, OR_PALE)):
        d.text(((W - d.textlength(txt, font=f)) / 2, y), txt, font=f, fill=c)
    return img


def fond_et_etoiles(seed):
    rng = np.random.default_rng(seed)
    y = np.linspace(0, 1, H)[:, None]
    base = NUIT_HAUT * (1 - y[..., None]) + NUIT_BAS * y[..., None]
    base = np.repeat(base, W, axis=1)
    brill = []
    try:                                         # visuel 2027 (BC, 1er janv. 2027) : la voie lactee
        import reel_scene
        ciel, brill = reel_scene.ciel_etoile(NUIT_HAUT * 1.2, NUIT_BAS * 1.6, (96, 112, 176), seed,
                                            zone=(110, W - 110, 180, H - 330))
        # pas d'etoiles sous l'horizon : la terre reste sombre
        sol = int(H * 0.90)
        ciel[sol:] = (NUIT_HAUT + NUIT_BAS) / 2
        brill = [e for e in brill if e[1] < sol - 30]
        base = ciel
    except Exception as e:
        print(f"::warning::Fond étoilé en panne ({type(e).__name__} : {e}), ancien fond")
    # Lueur d'aube : ellipse large posee sur l'horizon (y = 0.90 H)
    yy, xx = np.mgrid[0:H, 0:W]
    dx = (xx - W / 2) / (W * 0.9)
    dy = (yy - H * 0.90) / (H * 0.30)
    lueur = np.clip(1 - np.sqrt(dx ** 2 + dy ** 2), 0, 1) ** 2.2
    lueur[yy > H * 0.90] *= 0.55          # sous l'horizon, la terre reste sombre
    ligne = np.exp(-((yy - H * 0.90) / 3.0) ** 2) * np.clip(1 - np.abs(dx), 0, 1)
    n = 170
    sx = rng.uniform(0, W, n).astype(int)
    sy = (rng.uniform(0, 0.82, n) ** 1.3 * H).astype(int)
    sb = rng.uniform(0.35, 1.0, n)
    sp = rng.uniform(0, 2 * math.pi, n)
    sv = rng.uniform(0.6, 1.6, n)
    return base, lueur[..., None], ligne[..., None], (sx, sy, sb, sp, sv), brill


def _alpha(t, debut, fin, fondu=0.7):
    if t < debut or t > fin:
        return 0.0
    return min(1.0, (t - debut) / fondu, (fin - t) / fondu)


def _composer(cadre, calque_np, a):
    if a <= 0:
        return
    rgb, al = calque_np
    k = al * a
    cadre *= (1 - k)
    cadre += rgb * k


def faire_video(livre, ch, v, texte, ref, sortie):
    seed = sum(map(ord, ref))
    base, lueur, ligne, (sx, sy, sb, sp, sv), brill = fond_et_etoiles(seed)

    def np_calque(img):
        a = np.asarray(img, dtype=np.float32)
        return a[..., :3], a[..., 3:4] / 255.0

    def np_bande(c):
        img, y0, y1 = c
        a = np.asarray(img, dtype=np.float32)[max(0, y0):min(H, y1)]
        return max(0, y0), min(H, y1), a[..., :3], a[..., 3:4] / 255.0

    tete = np_calque(calque_tete())
    lignes_c, pied_c = calque_verset(texte, ref)
    bandes = [np_bande(c) for c in lignes_c]
    pied = np_bande(pied_c)
    fin = np_calque(calque_fin())
    # rythme : le verset entier est lisible en ~1,5 s (BC, 27 nov. 2026)
    pas = min(0.25, 0.9 / max(1, len(bandes) - 1))
    debuts = [0.1 + i * pas for i in range(len(bandes))]
    debut_pied = debuts[-1] + 0.3

    def bande(cadre, b, a):
        if a <= 0:
            return
        y0, y1, rgb, al = b
        k = al * min(1.0, a)
        zone = cadre[y0:y1]
        zone *= (1 - k)
        zone += rgb * k

    musique = libres(sorted(
        os.path.join("music_meditation", f) for f in os.listdir("music_meditation")
        if f.lower().endswith((".mp3", ".m4a", ".ogg", ".wav")))) if os.path.isdir("music_meditation") else []
    piste = musique[seed % len(musique)] if musique else None
    print(f"🎵 Musique : {os.path.basename(piste) if piste else 'aucune'}")

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if piste:
        cmd += ["-ss", "8", "-i", piste, "-filter_complex",
                f"[1:a]volume=0.55,afade=t=in:d=1.5,afade=t=out:st={DUREE - 2.5}:d=2.5[a]",
                "-map", "0:v", "-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-t", str(DUREE), "-movflags", "+faststart", sortie]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = int(DUREE * FPS)
    for i in range(n):
        t = i / FPS
        aube = 0.10 + 0.55 * (t / DUREE) ** 1.4
        cadre = base + lueur * (AUBE * aube) + ligne * (AUBE * min(1.0, 0.25 + aube))
        # etoiles qui scintillent et palissent quand le jour monte
        eclat = sb * (0.65 + 0.35 * np.sin(sp + t * sv * 2.2)) * (1 - 0.6 * (t / DUREE))
        cadre[sy, sx] = np.maximum(cadre[sy, sx], (eclat[:, None] * 255))
        cadre = cadre.astype(np.float32)
        for bx, by, halo, phase, vitesse in brill:
            cadre[by - 9:by + 10, bx - 9:bx + 10] += halo * (
                (0.62 + 0.38 * math.sin(phase + vitesse * t)) * (1 - 0.6 * (t / DUREE)))
        _composer(cadre, tete, _alpha(t, 0.2, DUREE - 0.4, 1.0))
        for bd, t0 in zip(bandes, debuts):
            bande(cadre, bd, _alpha(t, t0, 19.6, 0.5))
        bande(cadre, pied, _alpha(t, debut_pied, 19.6, 0.5))
        _composer(cadre, fin, _alpha(t, 20.2, DUREE + 1, 0.6))
        if t > DUREE - 0.6:
            cadre *= max(0.0, (DUREE - t) / 0.6)
        p.stdin.write(np.clip(cadre, 0, 255).astype(np.uint8).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg a échoué")
    return sortie


# ─── Legendes des autres reseaux ────────────────────────────────────────────
PAGE_SERIE = f"https://labible.app/versets/{SLUG}"
HASHTAGS = "#DerniersTemps #RetourDeJésus #Bible #ParoleDeDieu #LSG1910 #LaBibleApp"


def legende(ref, texte, chapitre, reseau):
    """Legende propre a la serie. Rien d'autre que le verset, sa reference, le
    nom de la serie et ou lire la suite."""
    tete = f"« {texte} »\n{ref}\n\n⏳ Les derniers temps · Bible Louis Segond 1910"
    if reseau == "ig":
        return f"{tete}\n\n📖 Le chapitre entier sur LaBible.app : lien en bio.\n\n{HASHTAGS}"
    if reseau == "threads":
        return f"{tete}\n\n📖 {chapitre}"
    return f"{tete}\n\n📖 Le chapitre entier : {chapitre}\n⏳ Tous les versets sur les derniers temps : {PAGE_SERIE}\n\n{HASHTAGS}"


def legende_telegram(ref, texte, chapitre):
    return (f"⏳ <b>Les derniers temps</b>\n\n<b>{ref}</b>\n\n« {texte} »\n\n"
            f"📖 {chapitre}\n⏳ {PAGE_SERIE}")


def publier_autres_reseaux(video, ref, texte, livre, ch):
    chapitre = chapter_url(livre, ch)
    # Les fonctions de bot.py construisent leur legende par social_caption :
    # on la remplace, pour ce passage, par celle de la serie.
    bot.social_caption = lambda r, t, c, cn, url=None, reseau="fb": legende(ref, texte, chapitre, reseau)
    cat = {"emoji": "⏳", "tag": "#DerniersTemps"}
    # Plus de Telegram pour cette serie (BC, 4 dec. 2026 : 4 messages par jour sur le
    # canal) ; YouTube, Facebook, Instagram et Threads gardent tout.
    publier("Facebook reel", bot.post_reel_to_facebook, video, ref, texte, cat, "prophetie", chapitre)
    publier("Instagram reel", bot.post_reel_to_instagram, video, ref, texte, cat, "prophetie", chapitre)
    publier("Threads reel", bot.post_reel_to_threads, video, ref, texte, cat, "prophetie", chapitre)
    publier("Pinterest", epingle, video, ref, texte, chapitre)


def epingle(video, ref, texte, chapitre):
    if not bot.should_post("pinterest"):
        print("⏭️  Pinterest skip (filtro)")
        return
    if not bot.PINTEREST_ACCESS_TOKEN:
        signaler_echec("Pinterest", "PINTEREST_ACCESS_TOKEN vide ou absent")
        return
    image = "derniers_temps_pin.jpg"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", "9", "-i", video,
                    "-frames:v", "1", "-q:v", "3", image], check=True)
    url = bot.heberger_image(image, "Pinterest")
    if not url:
        return
    import requests
    r = requests.post("https://api.pinterest.com/v5/pins",
                      headers={"Authorization": f"Bearer {bot.PINTEREST_ACCESS_TOKEN}",
                               "Content-Type": "application/json"},
                      json={"board_id": bot.PINTEREST_BOARD_ID,
                            "title": f"{ref} | Les derniers temps | Bible Louis Segond 1910"[:100],
                            "description": (f"« {texte} »\n{ref} (Bible Louis Segond 1910)\n\n"
                                            f"Les derniers temps et le retour de Jésus-Christ dans la Bible. "
                                            f"Tous les versets : {PAGE_SERIE}")[:800],
                            "link": chapitre,
                            "media_source": {"source_type": "image_url", "url": url}}, timeout=60)
    if r.status_code in (200, 201):
        print(f"✅ Pinterest publié — {r.json().get('id')}")
    else:
        signaler_echec("Pinterest", f"HTTP {r.status_code} — {r.text[:200]}")


# ─── YouTube ────────────────────────────────────────────────────────────────
def titre_video(ref, texte=None):
    ancien = f"{ref} | Les derniers temps | Bible Louis Segond 1910"
    return bot.titre_avec_phrase(ref, texte, ancien) if texte else ancien


def description(ref, texte, livre, ch):
    return (f"« {texte} »\n{ref} (Louis Segond 1910)\n\n"
            f"📖 Lire le chapitre : {chapter_url(livre, ch)}\n"
            f"⏳ Tous les versets sur les derniers temps : https://labible.app/versets/{SLUG}\n"
            f"📱 La Bible complète, gratuite et sans publicité : https://labible.app\n\n"
            f"#Shorts #DerniersTemps #RetourDeJésus #Bible #ParoleDeDieu #LSG1910")


def youtube():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from youtube_garde import verifier_chaine
    creds = Credentials(token=None, refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
                        client_id=os.environ["YOUTUBE_CLIENT_ID"],
                        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
                        token_uri="https://oauth2.googleapis.com/token", scopes=None)
    creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds)
    verifier_chaine(yt)
    return yt


def assurer_playlist(yt):
    """Cree la playlist de la serie si elle manque, et la note dans playlists_themes.json."""
    etat = yt_themes.etat()
    if (etat.get(SLUG) or {}).get("id"):
        return etat[SLUG]["id"]
    titre = yt_themes.titre_playlist(SLUG)
    req, trouve = yt.playlists().list(part="snippet", mine=True, maxResults=50), None
    while req is not None and not trouve:
        rep = req.execute()
        for it in rep.get("items", []):
            if " ".join(it["snippet"]["title"].split()) == " ".join(titre.split()):
                trouve = it["id"]
        req = yt.playlists().list_next(req, rep)
    pid = trouve or yt.playlists().insert(part="snippet,status", body={
        "snippet": {"title": titre, "description": yt_themes.description(SLUG), "defaultLanguage": "fr"},
        "status": {"privacyStatus": "public"}}).execute()["id"]
    etat[SLUG] = {"id": pid, "seo": 1}
    with open(yt_themes.ETAT, "w", encoding="utf-8") as f:
        json.dump(etat, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    print(f"➕ Playlist {'retrouvée' if trouve else 'créée'} : {titre}")
    return pid


def upload(video, ref, texte, livre, ch):
    from googleapiclient.http import MediaFileUpload
    import yt_commentaire
    yt = youtube()
    body = {"snippet": {"title": titre_video(ref, texte), "description": description(ref, texte, livre, ch),
                        "tags": ["Bible", "derniers temps", "fin des temps", "retour de Jésus",
                                 "prophétie", "Apocalypse", "Louis Segond", "LSG1910", "Shorts"],
                        "categoryId": "22", "defaultLanguage": "fr"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
    vid = yt.videos().insert(part="snippet,status", body=__import__("youtube_garde").hashtags_youtube(body),
                             media_body=MediaFileUpload(video, mimetype="video/mp4", resumable=True)
                             ).execute()["id"]
    print(f"✅ YouTube : https://youtube.com/watch?v={vid}")
    try:
        assurer_playlist(yt)
    except Exception as e:
        print(f"⚠️  Playlist de la série non créée : {str(e)[:200]}")
    import time
    time.sleep(8)   # une playlist toute neuve n'est pas lisible tout de suite
    yt_themes.ranger_reference(yt, vid, ref)
    yt_commentaire.commenter(yt, vid, f"https://labible.app/versets/{SLUG}", ref=ref)
    return vid


def arreter_workflow():
    """Desactive derniers_temps.yml (API GitHub, jeton du workflow)."""
    import requests
    depot, jeton = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GH_TOKEN")
    if not depot or not jeton:
        print("⚠️  Hors GitHub Actions : workflow non désactivé.")
        return
    r = requests.put(f"https://api.github.com/repos/{depot}/actions/workflows/derniers_temps.yml/disable",
                     headers={"Authorization": f"Bearer {jeton}", "Accept": "application/vnd.github+json"},
                     timeout=30)
    if r.status_code == 204:
        print("::notice::Série « Les derniers temps » terminée : workflow désactivé.")
    else:
        print(f"::warning::Workflow non désactivé (HTTP {r.status_code})")


# ─────────────────────────────────────────────────────────────────────────────
def main():
    refs = refs_du_theme()
    progress = None
    if len(sys.argv) > 1:
        ref = " ".join(sys.argv[1:])
    else:
        progress = load_json(PROGRESS_FILE) if os.path.exists(PROGRESS_FILE) else {}
        # Jamais deux fois le meme verset dans la serie (regle de BC, 14 nov. 2026).
        import deja_publie
        i = int(progress.get("index", 0) or 0)
        # Exception de BC (11 dec. 2026) : Matthieu 25:34-36 repete le v. 34 deja
        # sorti, pour que « Car j'ai eu faim » ne soit pas isole.
        repeter = {"Matthieu 25:34-36"}
        while i < len(refs) and refs[i] not in repeter and deja_publie.deja("derniers_temps", refs[i]):
            i += 1
        if i >= len(refs):
            # Serie terminee (decision de BC, 14 nov. 2026) : le workflow se
            # desactive lui-meme. Pour la relancer : ajouter des versets au
            # theme du site, puis reactiver derniers_temps.yml dans Actions.
            print("🏁 Tous les versets de la série ont été publiés : la série s'arrête.")
            arreter_workflow()
            return
        progress["index"] = i
        ref = avec_contexte(refs[i])
        if ref != refs[i]:
            print(f"📎 Contexte ajouté : {refs[i]} -> {ref}")
        print(f"⏳ {i + 1}/{len(refs)}")
    try:
        livre, ch, v, texte = lire_verset(ref)
        print(f"📖 {ref} : {texte[:90]}")
        video = faire_video(livre, ch, v, texte, ref, "derniers_temps.mp4")
        print(f"✅ Vidéo : {video}")
    except Exception as e:
        signaler_echec("Derniers temps (vidéo)", f"{type(e).__name__} : {e}")
        finaliser("derniers temps")
        sys.exit(1)

    if ESSAI:
        os.makedirs("echantillons", exist_ok=True)
        shutil.copy(video, "echantillons/")
        with open("echantillons/description.txt", "w", encoding="utf-8") as f:
            f.write(titre_video(ref, texte) + "\n\n" + description(ref, texte, livre, ch))
        print("🧪 ESSAI : rien n'est publié.")
        return

    if os.environ.get("SANS_YOUTUBE") == "1":
        # Rattrapage : verset deja sur YouTube, publie seulement sur les autres reseaux.
        publier_autres_reseaux(video, ref, texte, livre, ch)
        finaliser("derniers temps")
        return
    vid = publier("YouTube Derniers temps", upload, video, ref, texte, livre, ch)
    publier_autres_reseaux(video, ref, texte, livre, ch)
    import deja_publie
    deja_publie.noter("derniers_temps", ref)
    if vid:
        videos = load_json(VIDEOS_FILE) if os.path.exists(VIDEOS_FILE) else {}
        videos[ref] = vid
        save_json(VIDEOS_FILE, videos)
        if progress is not None:
            progress["index"] = int(progress.get("index", 0) or 0) + 1
            save_json(PROGRESS_FILE, progress)
            print(f"💾 Prochain verset : {progress['index'] + 1}/{len(refs)}")
    finaliser("derniers temps")


if __name__ == "__main__":
    main()

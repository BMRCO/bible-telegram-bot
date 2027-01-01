"""
bible_audio.py
==============
La Bible entiere lue a voix haute sur YouTube : un chapitre = une video.

Voix HeyGen « LaBible.app Lecteur grave » depuis le 3 dec. 2026 (decision de BC :
« vamos prosseguir a biblia com a voz do heygen ») ; les chapitres deja publies
gardent leur voix. Sans cle HeyGen ou en panne : Henri (psaume_meditation.py),
jamais deux voix dans une meme video. Musique douce sous la voix, texte du verset a l'ecran le temps de sa lecture.
Deux lectures en parallele (decision de BC, 14 nov. 2026) : chaque jour 3
chapitres de l'Ancien Testament (Genese, Exode...) et 2 du Nouveau (apres Marc,
l'Apocalypse, puis Matthieu, Luc, Jean, Actes...). Les Psaumes sont exclus : la
serie narree quotidienne les couvre deja.

Ne publie que sur YouTube.

Usage :
    TESTAMENT=at python bible_audio.py    -> chapitre suivant de l'Ancien Testament
    TESTAMENT=nt python bible_audio.py    -> chapitre suivant du Nouveau Testament
    python bible_audio.py Marc 1          -> chapitre precis (ne touche pas a la progression)
    ESSAI=1 python bible_audio.py Marc 1  -> video dans echantillons/, rien n'est publie

Etat : progress_bible_audio.json ({"at": N, "nt": M} = rang du prochain
chapitre dans chaque lecture).
Le texte biblique n'est jamais modifie : seules des copies en memoire sont
nettoyees pour l'affichage et la synthese.
"""

import os
import sys
import math
import colorsys
import random
import shutil
import subprocess
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

from bot import (
    load_json, save_json, clean_text, slugify_book,
    BIBLE_FILE, APP_URL, WATERMARK,
    FONT_SERIF, FONT_SERIF_BOLD, FONT_SANS,
    signaler_echec, publier, finaliser,
)
from psaume_meditation import (
    synthese, texte_a_lire, gradient_bg, wrap, autosize_font, ease, lerp_color,
    pick_safe_music, enveloppe_voix, dessiner_spectre,
    FPS, SR, LEAD, TAIL, SECS_VERSE_MIN, VOLUME_MUSIQUE, filtre_musique,
)

YT_CLIENT_ID     = os.environ.get("YOUTUBE_CLIENT_ID", "")
YT_CLIENT_SECRET = os.environ.get("YOUTUBE_CLIENT_SECRET", "")
YT_REFRESH_TOKEN = os.environ.get("YOUTUBE_REFRESH_TOKEN", "")

ESSAI = os.environ.get("ESSAI", "") == "1"
PROGRESS_FILE = "progress_bible_audio.json"
# Videos en ligne, lues par la page https://labible.app/bible-audio :
# {"marc/1": "<id YouTube>", ...} (cle = adresse du chapitre sur le site).
VIDEOS_FILE = "videos_bible_audio.json"

W, H = 1920, 1080
FADE = 0.8
SECS_INTRO_MIN = 5
SECS_OUTRO = 5
TITLE_SUFFIX = "Lecture Audio | Bible LSG1910"
# Titre change le 5 dec. 2026 (BC : « tirar o complète, está em curso ») ;
# l'ancien titre reste reconnu tant que la playlist n'est pas renommee.
PLAYLIST_COMPLETE = "🎧 Bible audio | Louis Segond 1910"
PLAYLIST_COMPLETE_ANCIEN = "🎧 Bible audio complète | Louis Segond 1910"

# ─── Ordre de lecture (nom du livre tel qu'il est dans lsg1910.json) ───
NT = ["Marc", "Matthieu", "Luc", "Jean", "Actes", "Romains", "1 Corinthiens",
      "2 Corinthiens", "Galates", "Éphésiens", "Philippiens", "Colossiens",
      "1 Thessaloniciens", "2 Thessaloniciens", "1 Timothée", "2 Timothée",
      "Tite", "Philémon", "Hébreux", "Jacques", "1 Pierre", "2 Pierre",
      "1 Jean", "2 Jean", "3 Jean", "Jude", "Apocalypse"]
AT = ["Genèse", "Exode", "Lévitique", "Nombres", "Deutéronome", "Josué",
      "Juges", "Ruth", "1 Samuel", "2 Samuel", "1 Rois", "2 Rois",
      "1 Chroniques", "2 Chroniques", "Esdras", "Néhémie", "Esther", "Job",
      "Proverbes", "Ecclésiaste", "Cantique Des Cantiqu", "Ésaïe", "Jérémie",
      "Lamentations", "Ézéchiel", "Daniel", "Osée", "Joël", "Amos", "Abdias",
      "Jonas", "Michée", "Nahum", "Habacuc", "Sophonie", "Aggée", "Zacharie",
      "Malachie"]
# Ordre de publication (decision de BC, 6 nov. 2026) : un livre du Nouveau
# Testament, puis un livre de l'Ancien, en alternance (Marc, Genese, Matthieu,
# Exode, Luc, Levitique...). Quand le NT est fini, l'AT continue seul.
# « Psaume » volontairement absent (serie narree quotidienne).
# ORDRE ne sert plus qu'a la couleur de chaque livre (vignettes) : on le garde
# tel quel pour que les livres deja publies gardent leur teinte.
ORDRE = [livre for paire in zip(NT, AT) for livre in paire] + AT[len(NT):]

# Ordre canonique de la Bible, pour la playlist « Bible audio complète » (demande
# de BC, 15 nov. 2026 : la playlist suit l'ordre de la Bible, pas celui de la
# publication). Les Psaumes, publies a part, gardent leur place.
CANON = (AT[:AT.index("Proverbes")] + ["Psaume"] + AT[AT.index("Proverbes"):]
         + ["Matthieu", "Marc"] + [l for l in NT if l not in ("Matthieu", "Marc")])


def rang_canonique(cle):
    """« genese/13 » -> (0, 13). Cle inconnue : tout a la fin."""
    livre, _, ch = cle.partition("/")
    for i, l in enumerate(CANON):
        if slugify_book(nom_affiche(l)) == livre:
            return (i, int(ch) if ch.isdigit() else 0)
    return (len(CANON), 0)


def elements_playlist(yt, pid):
    """[(id_element, id_video), ...] dans l'ordre actuel de la playlist."""
    out, req = [], yt.playlistItems().list(part="contentDetails", playlistId=pid, maxResults=50)
    while req is not None:
        rep = req.execute()
        out += [(it["id"], it["contentDetails"]["videoId"]) for it in rep.get("items", [])]
        req = yt.playlistItems().list_next(req, rep)
    return out


def position_canonique(yt, pid, cle, videos):
    """Place ou inserer la video `cle` pour garder l'ordre de la Bible."""
    cles = {v: k for k, v in videos.items()}
    rang = rang_canonique(cle)
    return sum(1 for _, v in elements_playlist(yt, pid)
               if rang_canonique(cles.get(v, "?/0")) < rang)

# Depuis le 14 nov. 2026 : deux lectures paralleles. Marc est fini (16
# chapitres) ; le Nouveau Testament reprend par l'Apocalypse (choix de BC).
PISTES = {
    "nt": ["Marc", "Apocalypse"] + [l for l in NT if l not in ("Marc", "Apocalypse")],
    "at": list(AT),
}
NOM_PISTE = {"nt": "Nouveau Testament", "at": "Ancien Testament"}

# Nom affiche (titres, URL) quand il differe du fichier, qui tronque ce titre.
NOM_AFFICHE = {"Cantique Des Cantiqu": "Cantique des Cantiques"}

# Nom complet, lu par la voix et ecrit sous le titre de la vignette.
# Les livres numerotes doivent etre ecrits en toutes lettres, sinon la voix
# lit « un Corinthiens ».
NOM_COMPLET = {
    "Matthieu": "Évangile selon Matthieu", "Marc": "Évangile selon Marc",
    "Luc": "Évangile selon Luc", "Jean": "Évangile selon Jean",
    "Actes": "Actes des Apôtres",
    "Romains": "Épître aux Romains",
    "1 Corinthiens": "Première épître aux Corinthiens",
    "2 Corinthiens": "Deuxième épître aux Corinthiens",
    "Galates": "Épître aux Galates", "Éphésiens": "Épître aux Éphésiens",
    "Philippiens": "Épître aux Philippiens", "Colossiens": "Épître aux Colossiens",
    "1 Thessaloniciens": "Première épître aux Thessaloniciens",
    "2 Thessaloniciens": "Deuxième épître aux Thessaloniciens",
    "1 Timothée": "Première épître à Timothée",
    "2 Timothée": "Deuxième épître à Timothée",
    "Tite": "Épître à Tite", "Philémon": "Épître à Philémon",
    "Hébreux": "Épître aux Hébreux", "Jacques": "Épître de Jacques",
    "1 Pierre": "Première épître de Pierre", "2 Pierre": "Deuxième épître de Pierre",
    "1 Jean": "Première épître de Jean", "2 Jean": "Deuxième épître de Jean",
    "3 Jean": "Troisième épître de Jean", "Jude": "Épître de Jude",
    "Apocalypse": "Apocalypse",
    "1 Samuel": "Premier livre de Samuel", "2 Samuel": "Deuxième livre de Samuel",
    "1 Rois": "Premier livre des Rois", "2 Rois": "Deuxième livre des Rois",
    "1 Chroniques": "Premier livre des Chroniques",
    "2 Chroniques": "Deuxième livre des Chroniques",
    "Cantique Des Cantiqu": "Cantique des Cantiques",
}


def nom_affiche(livre):
    return NOM_AFFICHE.get(livre, livre)


def nom_complet(livre):
    return NOM_COMPLET.get(livre, nom_affiche(livre))


def chapter_url(livre, ch):
    return f"{APP_URL}/lsg/{slugify_book(nom_affiche(livre))}/{ch}"


def charger_bible():
    data = load_json(BIBLE_FILE)["verses"]
    par_chap = {}
    for v in data:
        par_chap.setdefault((v["book_name"], int(v["chapter"])), []).append(
            (int(v["verse"]), v["text"]))
    for k in par_chap:
        par_chap[k].sort()
    return par_chap


def liste_chapitres(par_chap):
    out = []
    for livre in ORDRE:
        chs = sorted(c for (b, c) in par_chap if b == livre)
        if not chs:
            raise RuntimeError(f"livre introuvable dans la Bible : {livre}")
        out += [(livre, c) for c in chs]
    return out


def chapitres_piste(par_chap, piste):
    out = []
    for livre in PISTES[piste]:
        out += [(livre, c) for c in sorted(c for (b, c) in par_chap if b == livre)]
    return out


def texte_affiche(t):
    """Copie d'affichage : nettoyage typographique seulement (clean_text)."""
    return clean_text(t).rstrip(".")


# ─────────────────────────────────────────────────────────────────────────────
#  Vignette (differente de la serie des Psaumes, et propre a chaque livre)
# ─────────────────────────────────────────────────────────────────────────────
# Abreviations usuelles en francais (Esaie = Es et Ecclesiaste = Ec, comme
# dans les Bibles Segond).
ABREV = {
    "Genèse": "Gn", "Exode": "Ex", "Lévitique": "Lv", "Nombres": "Nb", "Deutéronome": "Dt",
    "Josué": "Jos", "Juges": "Jg", "Ruth": "Rt", "1 Samuel": "1 S", "2 Samuel": "2 S",
    "1 Rois": "1 R", "2 Rois": "2 R", "1 Chroniques": "1 Ch", "2 Chroniques": "2 Ch",
    "Esdras": "Esd", "Néhémie": "Né", "Esther": "Est", "Job": "Jb", "Proverbes": "Pr",
    "Ecclésiaste": "Ec", "Cantique Des Cantiqu": "Ct", "Ésaïe": "Es", "Jérémie": "Jr",
    "Lamentations": "Lm", "Ézéchiel": "Ez", "Daniel": "Dn", "Osée": "Os", "Joël": "Jl",
    "Amos": "Am", "Abdias": "Ab", "Jonas": "Jon", "Michée": "Mi", "Nahum": "Na",
    "Habacuc": "Ha", "Sophonie": "So", "Aggée": "Ag", "Zacharie": "Za", "Malachie": "Ml",
    "Matthieu": "Mt", "Marc": "Mc", "Luc": "Lc", "Jean": "Jn", "Actes": "Ac",
    "Romains": "Rm", "1 Corinthiens": "1 Co", "2 Corinthiens": "2 Co", "Galates": "Ga",
    "Éphésiens": "Ep", "Philippiens": "Ph", "Colossiens": "Col",
    "1 Thessaloniciens": "1 Th", "2 Thessaloniciens": "2 Th", "1 Timothée": "1 Tm",
    "2 Timothée": "2 Tm", "Tite": "Tt", "Philémon": "Phm", "Hébreux": "Hé",
    "Jacques": "Jc", "1 Pierre": "1 P", "2 Pierre": "2 P", "1 Jean": "1 Jn",
    "2 Jean": "2 Jn", "3 Jean": "3 Jn", "Jude": "Jd", "Apocalypse": "Ap",
}


def teinte_livre(livre):
    """Une couleur par livre (la teinte avance du nombre d'or a chaque livre),
    en tons doux : peu satures, comme de l'encre sur du papier ancien."""
    h = (ORDRE.index(livre) * 0.6180339887) % 1.0

    def c(s, v):
        return tuple(int(x * 255) for x in colorsys.hsv_to_rgb(h, s, v))
    # fond haut, fond bas, silhouette, accent (bandeau, sous-titre)
    return c(0.38, 0.30), c(0.42, 0.11), c(0.30, 0.62), c(0.26, 0.86)


def vignette_bible(livre, ch, rang, out):
    """Vignette de la Bible audio (choix de BC, 5 nov. 2026) : l'abreviation du
    livre en tres grand, en silhouette a droite ; a gauche le bandeau BIBLE
    AUDIO, « Livre N » et le nom complet. Couleurs douces, une par livre."""
    VW, VH = 1280, 720
    haut, bas, sil, acc = teinte_livre(livre)
    yy, xx = np.mgrid[0:VH, 0:VW].astype(np.float32)
    t = (yy / VH)[..., None]
    fond = np.array(haut, np.float32) * (1 - t) + np.array(bas, np.float32) * t
    dist = np.sqrt((xx - VW * 0.74) ** 2 + (yy - VH * 0.45) ** 2) / 620
    fond = fond + (np.clip(1 - dist, 0, 1) ** 2 * 0.35)[..., None] * np.array(acc, np.float32)
    img = Image.fromarray(np.clip(fond, 0, 255).astype(np.uint8))

    # L'abreviation en silhouette, calee en bas a droite, entiere.
    ab = ABREV[livre]
    d = ImageDraw.Draw(img)
    f_ab = ImageFont.truetype(FONT_SERIF_BOLD, 420)
    for size in range(400, 140, -10):
        f_ab = ImageFont.truetype(FONT_SERIF_BOLD, size)
        bb0 = d.textbbox((0, 0), ab, font=f_ab)
        if bb0[2] - bb0[0] <= VW * 0.46 and bb0[3] - bb0[1] <= VH * 0.5:
            break
    masque = Image.new("L", (VW, VH), 0)
    md = ImageDraw.Draw(masque)
    bb = md.textbbox((0, 0), ab, font=f_ab)
    x = VW - 50 - (bb[2] - bb[0]) - bb[0]
    y = VH - 60 - (bb[3] - bb[1]) - bb[1]
    md.text((x, y), ab, font=f_ab, fill=255)
    img.paste(sil, (0, 0), masque.point(lambda v: int(v * 0.42)))
    lueur = masque.filter(ImageFilter.GaussianBlur(18)).point(lambda v: int(v * 0.18))
    img.paste(acc, (0, 0), lueur)
    d = ImageDraw.Draw(img)

    # Bandeau BIBLE AUDIO
    fo = tuple(int(c * 0.5) for c in bas)
    f_b = ImageFont.truetype(FONT_SANS.replace("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"), 30)
    lab = "BIBLE AUDIO"
    bx, by, bh = 72, 92, 60
    bwid = int(d.textlength(lab, font=f_b) + 96)
    d.rounded_rectangle([bx, by, bx + bwid, by + bh], radius=30, fill=acc)
    hx, hy, hs, hw = bx + 20, by + 13, 32, 5
    d.arc([hx, hy, hx + hs, hy + hs], start=180, end=360, fill=fo, width=hw)
    d.rounded_rectangle([hx - hw // 2, hy + hs // 2 - 2, hx + hs * 0.26, hy + hs * 0.95], radius=3, fill=fo)
    d.rounded_rectangle([hx + hs * 0.74, hy + hs // 2 - 2, hx + hs + hw // 2, hy + hs * 0.95], radius=3, fill=fo)
    tb = d.textbbox((0, 0), lab, font=f_b)
    d.text((bx + 68, by + (bh - (tb[3] - tb[1])) // 2 - tb[1]), lab, font=f_b, fill=fo)

    # Titre « Livre N », nom complet
    creme = (246, 240, 228)
    titre = f"{nom_affiche(livre)} {ch}"
    f_t = ImageFont.truetype(FONT_SERIF_BOLD, 60)
    for size in range(124, 60, -4):
        f_t = ImageFont.truetype(FONT_SERIF_BOLD, size)
        if d.textlength(titre, font=f_t) <= VW * 0.56:
            break
    ty = 250
    ombre = Image.new("L", (VW, VH), 0)
    ImageDraw.Draw(ombre).text((72, ty), titre, font=f_t, fill=255)
    img.paste((0, 0, 0), (0, 0), ombre.filter(ImageFilter.GaussianBlur(10)).point(lambda v: int(v * 0.5)))
    d = ImageDraw.Draw(img)
    d.text((72, ty), titre, font=f_t, fill=creme)
    sous = nom_complet(livre)
    if sous == nom_affiche(livre):
        sous = "Nouveau Testament" if livre in NT else "Ancien Testament"
    f_s = ImageFont.truetype(FONT_SERIF, 40)
    for size in range(40, 24, -2):
        f_s = ImageFont.truetype(FONT_SERIF, size)
        if d.textlength(sous, font=f_s) <= VW * 0.6:
            break
    ys = ty + f_t.size + 28
    d.text((74, ys), sous, font=f_s, fill=acc)
    # Onde sonore (dessin propre a chaque chapitre), avec lueur, sous le nom.
    rnd = random.Random(rang)
    calque = Image.new("RGB", (VW, VH), (0, 0, 0))
    dc = ImageDraw.Draw(calque)
    n_b, bw, x0, x1 = 36, 8, 76, int(VW * 0.46)
    gap = (x1 - x0 - n_b * bw) / (n_b - 1)
    yo = ys + f_s.size + 70
    onde = tuple(int(c * 0.7) for c in acc)
    for i in range(n_b):
        env = math.sin(math.pi * (i + 0.5) / n_b) ** 0.9
        hh = max(4, 30 * env * (0.4 + 0.6 * rnd.random()))
        x = x0 + i * (bw + gap)
        dc.rounded_rectangle([x, yo - hh, x + bw, yo + hh], radius=4, fill=onde)
    img = ImageChops.add(img, calque.filter(ImageFilter.GaussianBlur(7)))
    img = ImageChops.add(img, calque)
    d = ImageDraw.Draw(img)

    f_p = ImageFont.truetype(FONT_SANS, 24)
    d.text((74, VH - 66), "Bible Louis Segond 1910  ·  " + WATERMARK, font=f_p, fill=tuple(int(c * 0.85) for c in acc))
    img.save(out, "PNG")
    return out


# ─────────────────────────────────────────────────────────────────────────────
#  Video
# ─────────────────────────────────────────────────────────────────────────────
# Vitesse de la voix HeyGen pour la lecture suivie : proche du Henri a -8 %
# (0.85 pour dormir, 0.95 pour les Shorts).
HEYGEN_VITESSE_BIBLE = 0.92
_SYNTHESE_HENRI = synthese


def voix_heygen():
    """Essai d'une phrase : si la voix HeyGen repond, tout le chapitre la prend.
    Sinon (pas de cle, plus de credit, panne) : Henri pour tout le chapitre."""
    global synthese
    if os.environ.get("SANS_HEYGEN") == "1" or not os.environ.get("HEYGEN_API_KEY"):
        print("🎙️  Voix : Henri")
        return False
    import compilation_audio as ca
    ca.HEYGEN_VITESSE = HEYGEN_VITESSE_BIBLE
    os.makedirs("narration", exist_ok=True)
    try:
        ca.synthese_heygen("L'Éternel est mon berger.", "narration/essai_voix")
    except Exception as e:
        signaler_echec("Voix HeyGen (Bible audio)", f"{e} : Henri pour ce chapitre")
        print("🎙️  Voix : Henri")
        return False
    synthese = ca.synthese_heygen
    print("🎙️  Voix : LaBible.app Lecteur grave (HeyGen)")
    return True


def voix_henri():
    """Retour au Henri : la narration deja faite est jetee, pour une seule voix."""
    global synthese
    import psaume_meditation as _pm
    _pm.MOTEUR = "edge"                          # pas de nouvel essai HeyGen dans le repli
    synthese = _SYNTHESE_HENRI
    shutil.rmtree("narration", ignore_errors=True)
    print("🎙️  Voix : Henri (chapitre refait)")


def faire_video(livre, ch, versets, rang):
    """Rend la video du chapitre. Retourne (chemin_mp4, timeline)."""
    # Couleurs = celles de la vignette du livre (demande de BC, 5 nov. 2026).
    haut, bas, sil_v, acc = teinte_livre(livre)
    BG_TOP, BG_BOTTOM, GOLD = haut, bas, acc
    GOLD_BRIGHT = tuple(int(c * 0.6 + 255 * 0.4) for c in acc)
    WHITE = (246, 240, 228)
    SIL = tuple(int(c * 0.6 + 246 * 0.4) for c in sil_v)
    n = len(versets)

    # ─── Narration : une synthese par verset ───
    os.makedirs("narration", exist_ok=True)
    intro_lue = f"{nom_complet(livre)}. Chapitre {ch}."
    voix_intro = synthese(intro_lue, "narration/intro")
    voix = []
    for i, (vn, vt) in enumerate(versets):
        voix.append(synthese(texte_a_lire(texte_affiche(vt)), f"narration/v{i:03d}"))
        print(f"  🎙️  {i + 1}/{n}", end="\r")
    print()

    T_INTRO = 1.0
    intro_secs = max(SECS_INTRO_MIN, T_INTRO + len(voix_intro) / SR + 1.5)
    durees = [max(SECS_VERSE_MIN, LEAD + len(a) / SR + TAIL) for a in voix]
    debuts, t = [], intro_secs
    for d in durees:
        debuts.append(t)
        t += d
    fin_versets = t
    total = fin_versets + SECS_OUTRO
    n_frames = int(round(total * FPS))

    piste = np.zeros(int(total * SR) + SR, dtype=np.float32)

    def poser(audio, a):
        i0 = int(a * SR)
        piste[i0:i0 + len(audio)] += audio

    poser(voix_intro, T_INTRO)
    for d0, a in zip(debuts, voix):
        poser(a, d0 + LEAD)
    piste = piste[:int(total * SR)]
    env_voix = enveloppe_voix(piste)
    wav_path = "narration/narration.wav"
    with wave.open(wav_path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(piste, -1, 1) * 32767).astype(np.int16).tobytes())

    # ─── Mise en page ───
    BORDER, CARD_PAD = 80, 120
    MAX_TW = W - BORDER * 2 - CARD_PAD * 2
    max_text_h = int((H - BORDER * 2) * 0.55)
    import reel_scene                            # visuel 2027 (BC, 1er janv. 2027)
    etoiles = reel_scene.ciel_fixe(BG_TOP, BG_BOTTOM, GOLD, f"{livre} {ch}", (W, H), (100, W - 100, 255, H - 60))
    fond = etoiles.image if etoiles else gradient_bg(W, H, BG_TOP, BG_BOTTOM)
    ImageDraw.Draw(fond).rounded_rectangle(
        [BORDER, BORDER, W - BORDER, H - BORDER], radius=24,
        outline=tuple(int(c * 0.7) for c in GOLD), width=2)
    if etoiles:
        etoiles.poser(fond)

    d_tmp = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    layouts = []
    for vn, vt in versets:
        fv, lines, lh = autosize_font(d_tmp, f"« {texte_affiche(vt)} »", MAX_TW, max_text_h)
        layouts.append((vn, fv, lines, lh))

    f_livre  = ImageFont.truetype(FONT_SERIF_BOLD, 96)
    f_chap   = ImageFont.truetype(FONT_SERIF, 54)
    f_small  = ImageFont.truetype(FONT_SERIF, 34)
    f_vnum   = ImageFont.truetype(FONT_SERIF_BOLD, 48)
    f_ref    = ImageFont.truetype(FONT_SERIF, 42)
    f_wm     = ImageFont.truetype(FONT_SANS, 32)
    f_outro  = ImageFont.truetype(FONT_SERIF_BOLD, 110)
    f_osub   = ImageFont.truetype(FONT_SERIF, 38)

    titre_carte = nom_complet(livre)
    for size in range(96, 50, -4):
        f = ImageFont.truetype(FONT_SERIF_BOLD, size)
        if d_tmp.textlength(titre_carte, font=f) <= W - 2 * BORDER - 160:
            f_livre = f
            break

    def centre(draw, y, txt, font, col):
        bb = draw.textbbox((0, 0), txt, font=font)
        draw.text(((W - (bb[2] - bb[0])) // 2, y), txt, font=font, fill=col)

    # ─── Rendu : images brutes envoyees a ffmpeg par un tube ───
    out = f"bible_audio_{slugify_book(nom_affiche(livre))}_{ch}.mp4"
    music = pick_safe_music(rang + 1)
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", wav_path]
    if music:
        cmd += ["-stream_loop", "-1", "-i", music, "-filter_complex",
                filtre_musique(max(0.0, total - 3)),
                "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v", "-map", "1:a"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
            "-pix_fmt", "yuv420p", "-crf", "22", "-c:a", "aac", "-b:a", "160k",
            "-shortest", out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    cache = {}   # (etat, alpha arrondi) -> octets : les images fixes ne sont dessinees qu'une fois
    import bisect
    for f in range(n_frames):
        s = f / FPS
        if s < intro_secs:
            a = ease(s) if s < 1 else (ease(intro_secs - s) if s > intro_secs - 1 else 1.0)
            cle = ("intro", round(a, 2))
        elif s < fin_versets:
            i = min(bisect.bisect_right(debuts, s) - 1, n - 1)
            ls, du = s - debuts[i], durees[i]
            a = ease(ls / FADE) if ls < FADE else (ease((du - ls) / FADE) if ls > du - FADE else 1.0)
            cle = ("v", i, round(a, 2))
        else:
            a = ease(s - fin_versets) if s - fin_versets < 1 else 1.0
            cle = ("outro", round(a, 2))

        if cle not in cache:
            img = fond.copy()
            dr = ImageDraw.Draw(img)
            a = cle[-1]
            if cle[0] == "intro":
                y = H // 2 - 150
                centre(dr, y, titre_carte, f_livre, lerp_color(BG_TOP, GOLD_BRIGHT, a))
                y += f_livre.size + 34
                centre(dr, y, f"Chapitre {ch}", f_chap, lerp_color(BG_TOP, WHITE, a))
                y += f_chap.size + 50
                dr.line([((W - 360) // 2, y), ((W + 360) // 2, y)], fill=lerp_color(BG_TOP, SIL, a * 0.8), width=1)
                centre(dr, y + 24, "Bible Louis Segond 1910", f_small, lerp_color(BG_TOP, SIL, a * 0.8))
            elif cle[0] == "v":
                vn, fv, lines, lh = layouts[cle[1]]
                dr.text((BORDER + 60, BORDER + 50), str(vn), font=f_vnum, fill=lerp_color(BG_TOP, GOLD, a * 0.85))
                ty = BORDER + (H - BORDER * 2) // 2 - lh * len(lines) // 2
                c_txt = lerp_color(BG_TOP, WHITE, a)
                c_sh = tuple(int(BG_TOP[k] * (1 - a * 0.5)) for k in range(3))
                for line in lines:
                    bb = dr.textbbox((0, 0), line, font=fv)
                    x = (W - (bb[2] - bb[0])) // 2
                    dr.text((x + 2, ty + 2), line, font=fv, fill=c_sh)
                    dr.text((x, ty), line, font=fv, fill=c_txt)
                    ty += lh
                c_ref = lerp_color(BG_TOP, GOLD, a * 0.7)
                dr.text((BORDER + CARD_PAD, H - BORDER - 70), f"{nom_affiche(livre)} {ch}:{vn}", font=f_ref, fill=c_ref)
                wm = dr.textbbox((0, 0), WATERMARK, font=f_wm)
                dr.text((W - BORDER - CARD_PAD - (wm[2] - wm[0]), H - BORDER - 65), WATERMARK, font=f_wm, fill=c_ref)
            else:
                centre(dr, H // 2 - 130, "Méditez la Parole chaque jour", f_ref, lerp_color(BG_TOP, SIL, a * 0.7))
                centre(dr, H // 2 - 30, "LaBible.app", f_outro, lerp_color(BG_TOP, GOLD_BRIGHT, a))
                centre(dr, H // 2 + 110, "Gratuit · Sans publicité · LSG 1910", f_osub, lerp_color(BG_TOP, SIL, a * 0.7))
            if len(cache) > 400:
                cache.clear()
            cache[cle] = img
        # Spectre de la voix : redessine a chaque image (il suit la voix).
        im = cache[cle].copy()
        if etoiles:
            etoiles.scintiller(im, s)
        if s < fin_versets + 0.8:
            force = 1.0 if s < fin_versets else max(0.0, 1 - (s - fin_versets) / 0.8)
            dessiner_spectre(im, env_voix, s, H - BORDER - 138, GOLD, force=force)
        proc.stdin.write(im.tobytes())

    proc.stdin.close()
    err = proc.stderr.read().decode(errors="replace")
    proc.wait()
    shutil.rmtree("narration", ignore_errors=True)
    if proc.returncode != 0 or not os.path.exists(out):
        raise RuntimeError(f"ffmpeg : {err[-300:]}")
    print(f"✅ Vidéo : {out} ({total / 60:.1f} min)")
    return out, {"debuts": debuts, "durees": durees, "versets": versets, "total": total}


# ─────────────────────────────────────────────────────────────────────────────
#  Textes YouTube
# ─────────────────────────────────────────────────────────────────────────────
def _hms(t, srt=False):
    t = max(0.0, t)
    h, m, sec = int(t // 3600), int(t % 3600 // 60), t % 60
    if srt:
        return f"{h:02d}:{m:02d}:{int(sec):02d},{min(999, int(round((sec % 1) * 1000))):03d}"
    return f"{h}:{m:02d}:{int(sec):02d}" if h else f"{m}:{int(sec):02d}"


def chapitres(tl):
    """Chapitres YouTube : 0:00 d'abord, au moins 3, 10 s minimum chacun."""
    groupes, cur = [], None
    for i, (d0, du) in enumerate(zip(tl["debuts"], tl["durees"])):
        if cur is None:
            cur = [i, i, 0.0 if not groupes else d0]
        cur[1] = i
        if d0 + du - cur[2] >= 15:
            groupes.append(cur)
            cur = None
    if cur is not None:
        if groupes and tl["total"] - cur[2] < 10:
            groupes[-1][1] = cur[1]
        else:
            groupes.append(cur)
    if len(groupes) < 3:
        return ""
    lignes = []
    for a, b, t0 in groupes:
        va, vb = tl["versets"][a][0], tl["versets"][b][0]
        mots = texte_a_lire(texte_affiche(tl["versets"][a][1])).split()
        debut = " ".join(mots[:6]) + ("…" if len(mots) > 6 else "")
        lignes.append(f"{_hms(t0)} v. {va}" + ("" if va == vb else f"-{vb}") + f" · {debut}")
    return "\n".join(lignes)


def srt(tl, path):
    blocs = []
    for i, ((vn, vt), d0, du) in enumerate(zip(tl["versets"], tl["debuts"], tl["durees"]), 1):
        blocs.append(f"{i}\n{_hms(d0 + LEAD - 0.2, True)} --> {_hms(d0 + du - FADE, True)}\n"
                     f"{texte_a_lire(texte_affiche(vt))}\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(blocs))
    return path


def post_to_facebook(vid, livre, ch):
    """Post Facebook avec le lien de la video YouTube (decision de BC, 8 nov. 2026 :
    la Bible audio va sur YouTube, Facebook et le site). Meme methode que les
    Psaumes narres : un post de lien ne demande que pages_manage_posts."""
    import requests
    jeton, page = os.environ.get("FB_PAGE_TOKEN", ""), os.environ.get("FB_PAGE_ID", "")
    if not jeton or not page:
        signaler_echec("Facebook Bible audio", "FB_PAGE_TOKEN ou FB_PAGE_ID vide")
        return
    nom = nom_affiche(livre)
    message = (
        f"🎧 {nom} {ch} | Lecture audio\n"
        f"{NOM_COMPLET.get(livre, nom)}, chapitre {ch}, lu à voix haute · Bible Louis Segond 1910\n\n"
        f"📖 Le texte : {chapter_url(livre, ch)}\n"
        f"🎧 Toute la Bible audio : {APP_URL}/bible-audio\n\n"
        f"#LaBibleApp #BibleAudio #Bible #LSG1910 #ParoleDeDieu"
    )
    r = requests.post(f"https://graph.facebook.com/v25.0/{page}/feed",
                      data={"message": __import__("youtube_garde").hashtags_reseau(message, "fb"), "link": f"https://www.youtube.com/watch?v={vid}",
                            "access_token": jeton}, timeout=60)
    if r.status_code == 200:
        print(f"✅ Facebook publié : {r.json().get('id')}")
    else:
        # Jamais l'URL de la requete : elle porte le jeton.
        signaler_echec("Facebook Bible audio", f"HTTP {r.status_code} {r.text[:200]}")


def titre_video(livre, ch):
    return f"{nom_affiche(livre)} {ch} | {TITLE_SUFFIX}"


def description(livre, ch, tl):
    url = chapter_url(livre, ch)
    nom = nom_affiche(livre)
    tag = "".join(c for c in nom.title() if c.isalnum())
    versets_txt = "\n".join(f"{nom} {ch}:{vn} · {texte_affiche(vt)}." for vn, vt in tl["versets"])
    ch_txt = chapitres(tl)
    desc = (
        f"{nom} chapitre {ch} lu à voix haute, en entier ({nom_complet(livre)}).\n"
        f"Bible Louis Segond 1910 (LSG 1910), texte intégral, sans commentaire. "
        f"Voix de synthèse, musique douce.\n\n"
        f"📖 Lire {nom} {ch} gratuitement : {url}\n"
        f"🎧 Toute la Bible audio : {APP_URL}/bible-audio\n\n"
        + (f"━━━━━━━━━━━━━━━━━━━━━\n{ch_txt}\n\n" if ch_txt else "")
        + f"━━━━━━━━━━━━━━━━━━━━━\n\n{versets_txt}\n\n━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🔔 Abonnez-vous : la Bible entière, lue chapitre après chapitre.\n"
        f"🔗 {APP_URL}/liens\n\n"
        f"#{tag}{ch} #BibleAudio #Bible #LSG1910 #ParoleDeDieu #LaBibleApp"
    )
    # YouTube compte 5000 OCTETS (14 dec. 2026 : Lévitique 7, 4 894 caracteres mais
    # 5 359 octets, refuse) ; on enleve des versets entiers jusqu'a 4 900 octets
    if len(desc.encode("utf-8")) > 4900:
        lignes = versets_txt.split("\n")
        while lignes:
            lignes.pop()
            essai = desc.replace(versets_txt, "\n".join(lignes) + f"\n… (suite : {url})")
            if len(essai.encode("utf-8")) <= 4900:
                desc = essai
                break
    return desc


def tags(livre, ch):
    nom = nom_affiche(livre)
    t = [f"{nom} {ch}", f"{nom} {ch} audio", f"{nom} {ch} lecture", f"{nom} chapitre {ch}",
         nom_complet(livre), f"{nom} Louis Segond", "Bible audio", "Bible audio français",
         "Bible Louis Segond 1910", "LSG 1910", "lecture de la Bible", "Parole de Dieu",
         "Bible en français"]
    while len(",".join(t)) > 480:
        t.pop()
    return t


# ─────────────────────────────────────────────────────────────────────────────
#  YouTube
# ─────────────────────────────────────────────────────────────────────────────
def upload(video, livre, ch, tl, rang):
    if not (YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN):
        raise RuntimeError("identifiants OAuth YouTube vides ou absents")
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from google.auth.transport.requests import Request

    creds = Credentials(token=None, refresh_token=YT_REFRESH_TOKEN, client_id=YT_CLIENT_ID,
                        client_secret=YT_CLIENT_SECRET, token_uri="https://oauth2.googleapis.com/token",
                        scopes=None)
    creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds)
    from youtube_garde import verifier_chaine
    verifier_chaine(yt)
    body = {
        "snippet": {"title": titre_video(livre, ch), "description": description(livre, ch, tl),
                    "tags": tags(livre, ch), "categoryId": "22",
                    "defaultLanguage": "fr", "defaultAudioLanguage": "fr"},
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
    }
    req = yt.videos().insert(part="snippet,status", body=__import__("youtube_garde").hashtags_youtube(body),
                             media_body=MediaFileUpload(video, mimetype="video/mp4",
                                                        resumable=True, chunksize=4 * 1024 * 1024))
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"  ⏳ Upload : {int(status.progress() * 100)}%")
    vid = resp["id"]
    print(f"✅ YouTube : https://youtube.com/watch?v={vid}")
    import yt_commentaire
    yt_commentaire.commenter(yt, vid, chapter_url(livre, ch), titre=f"{nom_affiche(livre)} {ch}", audio=True)

    poser_vignette(yt, vid, livre, ch, rang)

    # Sous-titres et playlist du livre : demandent le scope youtube.force-ssl.
    # Avec le jeton actuel (youtube.upload) : 403, simple avertissement.
    try:
        yt.captions().insert(
            part="snippet",
            body={"snippet": {"videoId": vid, "language": "fr", "name": "Français", "isDraft": False}},
            media_body=MediaFileUpload(srt(tl, "chapitre.srt"), mimetype="application/octet-stream"),
        ).execute()
        print("✅ Sous-titres envoyés")
    except Exception as e:
        print(f"⚠️  Sous-titres non envoyés (scope OAuth ?) : {str(e)[:160]}")
    # Deux playlists (creees a la main le 6 nov. 2026, memes titres) : celle du
    # livre, « 📖 Livre | Bible audio LSG 1910 », et la Bible complete.
    # Une playlist de livre absente est creee (premier chapitre d'un livre).
    try:
        mes_pl = {}
        r = yt.playlists().list(part="snippet", mine=True, maxResults=50)
        while r is not None:
            res = r.execute()
            for it in res.get("items", []):
                mes_pl.setdefault(it["snippet"]["title"], it["id"])
            r = yt.playlists().list_next(r, res)
        if PLAYLIST_COMPLETE not in mes_pl and PLAYLIST_COMPLETE_ANCIEN in mes_pl:
            mes_pl[PLAYLIST_COMPLETE] = mes_pl[PLAYLIST_COMPLETE_ANCIEN]
        nom_pl = f"📖 {nom_affiche(livre)} | Bible audio LSG 1910"
        if nom_pl not in mes_pl:
            mes_pl[nom_pl] = yt.playlists().insert(part="snippet,status", body={
                "snippet": {"title": nom_pl, "defaultLanguage": "fr",
                            "description": f"{nom_complet(livre)}, lu à voix haute, chapitre après chapitre, "
                                           f"dans le texte de la Bible Louis Segond 1910 (domaine public), "
                                           f"sans commentaire ajouté. Le texte complet est accessible "
                                           f"gratuitement, hors ligne et sans publicité sur LaBible.app."},
                "status": {"privacyStatus": "public"}}).execute()["id"]
            try:
                import couvertures
                couvertures.poser(yt, mes_pl[nom_pl], couvertures.couverture_livre_audio(
                    nom_affiche(livre), "couverture_livre.jpg"))
                print(f"🖼️  Couverture posée : {nom_pl}")
            except Exception as e:
                print(f"⚠️  Couverture non posée : {str(e)[:160]}")
        for titre in (nom_pl, PLAYLIST_COMPLETE):
            if titre in mes_pl:
                snip = {"playlistId": mes_pl[titre], "resourceId": {"kind": "youtube#video", "videoId": vid}}
                if titre == PLAYLIST_COMPLETE:
                    # A sa place dans l'ordre de la Bible, pas a la fin.
                    try:
                        videos = load_json(VIDEOS_FILE) if os.path.exists(VIDEOS_FILE) else {}
                        snip["position"] = position_canonique(
                            yt, mes_pl[titre], f"{slugify_book(nom_affiche(livre))}/{ch}", videos)
                    except Exception as e:
                        print(f"⚠️  Position canonique inconnue, ajout a la fin : {str(e)[:120]}")
                try:
                    yt.playlistItems().insert(part="snippet", body={"snippet": snip}).execute()
                except Exception as e:
                    if "position" not in snip:
                        raise
                    # Playlist pas en tri « manuel » (reglage du Studio) : a la fin.
                    print(f"⚠️  Position refusée ({str(e)[:100]}), ajout à la fin")
                    snip.pop("position")
                    yt.playlistItems().insert(part="snippet", body={"snippet": snip}).execute()
                print(f"✅ Ajoutée à la playlist « {titre} »"
                      + (f" (position {snip['position'] + 1})" if "position" in snip else ""))
    except Exception as e:
        print(f"⚠️  Playlists non mises à jour (scope OAuth ?) : {str(e)[:160]}")
    return vid


# ─────────────────────────────────────────────────────────────────────────────
def youtube_client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from google.auth.transport.requests import Request
    creds = Credentials(token=None, refresh_token=YT_REFRESH_TOKEN, client_id=YT_CLIENT_ID,
                        client_secret=YT_CLIENT_SECRET, token_uri="https://oauth2.googleapis.com/token",
                        scopes=None)
    creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds)
    from youtube_garde import verifier_chaine
    verifier_chaine(yt)
    return yt


def poser_vignette(yt, vid, livre, ch, rang, essais=3):
    """YouTube refuse parfois la vignette d'une video encore en traitement
    (403 « can't be set », Genese 39 le 24 nov. 2026) : on reessaie apres une pause."""
    import time
    from googleapiclient.http import MediaFileUpload
    thumb = vignette_bible(livre, ch, rang, "thumb_bible.png")
    for n in range(essais):
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(thumb, mimetype="image/png")).execute()
            print("✅ Vignette définie")
            return True
        except Exception as e:
            if n == essais - 1:
                signaler_echec("YouTube vignette", f"{nom_affiche(livre)} {ch} : {str(e)[:160]}")
                return False
            print(f"  ⏳ Vignette refusée, nouvel essai dans {60 * (n + 1)} s")
            time.sleep(60 * (n + 1))


# Audio seul du chapitre pour l'application mobile (BC, 5 dec. 2026) : les
# videos YouTube ne peuvent pas jouer ecran eteint. Le son de la video (voix et
# musique) est extrait en m4a (AAC 64 kb/s mono) et publie dans la release
# « audio-lsg » de ce depot ; audio_chapitres.json liste les chapitres
# disponibles ({"marc/1": "marc-1.m4a"}). Un echec ici ne bloque jamais la
# publication de la video.
AUDIO_TAG = "audio-lsg"
AUDIO_FILE = "audio_chapitres.json"


def publier_audio(video, cle):
    nom = cle.replace("/", "-") + ".m4a"
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", video, "-vn",
                        "-ac", "1", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", nom],
                       check=True)
        if subprocess.run(["gh", "release", "view", AUDIO_TAG], capture_output=True).returncode != 0:
            subprocess.run(["gh", "release", "create", AUDIO_TAG, "--title", "Bible audio LSG 1910 (fichiers)",
                            "--notes", "Audio des chapitres de la Bible Louis Segond 1910, pour l'application LaBible.app."],
                           check=True, capture_output=True)
        subprocess.run(["gh", "release", "upload", AUDIO_TAG, nom, "--clobber"], check=True, capture_output=True)
        liste = load_json(AUDIO_FILE) if os.path.exists(AUDIO_FILE) else {}
        liste[cle] = nom
        save_json(AUDIO_FILE, liste)
        print(f"🎧 Audio pour l'application : {nom}")
    except Exception as e:
        print(f"⚠️  Audio de l'application non publie : {str(e)[:160]}")


# Refaire avec la voix HeyGen les chapitres lus par Henri (BC, 21 dec. 2026 :
# « um livro importante a começar seria o Apocalipse »). File d'attente dans
# REFAIRE_FILE ({"file": ["apocalypse/1", ...], "faits": {...}}). La nouvelle
# video prend la place de l'ancienne dans les deux playlists ; l'ancienne reste
# publique (comme les lectures pour dormir refaites).
REFAIRE_FILE = "refaire_bible_audio.json"


def remplacer_dans_playlists(yt, ancien, nouveau, livre):
    titres = {f"📖 {nom_affiche(livre)} | Bible audio LSG 1910", PLAYLIST_COMPLETE, PLAYLIST_COMPLETE_ANCIEN}
    r = yt.playlists().list(part="snippet", mine=True, maxResults=50)
    pids = []
    while r is not None:
        res = r.execute()
        pids += [it["id"] for it in res.get("items", []) if it["snippet"]["title"] in titres]
        r = yt.playlists().list_next(r, res)
    for pid in dict.fromkeys(pids):
        items, req = [], yt.playlistItems().list(part="snippet", playlistId=pid, maxResults=50)
        while req is not None:
            rep = req.execute()
            items += rep.get("items", [])
            req = yt.playlistItems().list_next(req, rep)
        vieux = [it for it in items if it["snippet"]["resourceId"]["videoId"] == ancien]
        neuf = [it for it in items if it["snippet"]["resourceId"]["videoId"] == nouveau]
        if not vieux:
            continue
        pos = vieux[0]["snippet"]["position"]
        if neuf:
            it = neuf[0]
            yt.playlistItems().update(part="snippet", body={"id": it["id"], "snippet": {
                "playlistId": pid, "position": pos,
                "resourceId": {"kind": "youtube#video", "videoId": nouveau}}}).execute()
        else:
            yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": pid, "position": pos,
                "resourceId": {"kind": "youtube#video", "videoId": nouveau}}}).execute()
        for it in vieux:
            yt.playlistItems().delete(id=it["id"]).execute()
        print(f"🔁 Playlist {pid} : ancienne video remplacee (position {pos + 1})")


def envoyer_dailymotion(video, livre, ch, tl, rang):
    """Copie sur Dailymotion (essai d'un mois, BC 21 dec. 2026), apres YouTube."""
    import dailymotion
    if not dailymotion.actif():
        return
    vignette = "/tmp/vignette_dailymotion.png"
    try:
        vignette_bible(livre, ch, rang, vignette)
    except Exception as e:
        print(f"⚠️  Vignette Dailymotion : {str(e)[:160]}")
        vignette = None
    publier("Dailymotion Bible audio", dailymotion.envoyer, video, titre_video(livre, ch),
            description(livre, ch, tl), tags(livre, ch), PLAYLIST_COMPLETE, vignette, reserve=3)


def main():
    par_chap = charger_bible()
    chapitres_ordre = liste_chapitres(par_chap)
    args = sys.argv[1:]
    progress = None
    refaire = None
    if os.environ.get("REFAIRE") == "1" and not args:
        refaire = load_json(REFAIRE_FILE) if os.path.exists(REFAIRE_FILE) else {"file": [], "faits": {}}
        reste = [c for c in refaire.get("file", []) if c not in refaire.get("faits", {})]
        if not reste:
            print("🏁 Rien a refaire.")
            return
        cle_r = reste[0]
        slug, _, n = cle_r.partition("/")
        livre = next(l for l in ORDRE if slugify_book(nom_affiche(l)) == slug)
        args = [nom_affiche(livre), n]
        print(f"🔁 Refaire avec la voix HeyGen : {cle_r} ({len(reste)} restant(s))")
    if args:
        livre, ch = " ".join(args[:-1]), int(args[-1])
        livre = {v: k for k, v in NOM_AFFICHE.items()}.get(livre, livre)
        if (livre, ch) not in par_chap or livre not in ORDRE:
            sys.exit(f"Chapitre introuvable : {livre} {ch}")
        rang = chapitres_ordre.index((livre, ch))
        if os.environ.get("VIGNETTE_SEULE") == "1":
            # Remet seulement la vignette d'un chapitre deja publie, rien d'autre.
            videos = load_json(VIDEOS_FILE) if os.path.exists(VIDEOS_FILE) else {}
            vid = videos.get(f"{slugify_book(nom_affiche(livre))}/{ch}")
            if not vid:
                sys.exit(f"Pas de video publiee pour {nom_affiche(livre)} {ch}")
            print(f"🖼️  {nom_affiche(livre)} {ch} ({vid})")
            if not poser_vignette(youtube_client(), vid, livre, ch, rang):
                sys.exit(1)
            return
    else:
        progress = load_json(PROGRESS_FILE) if os.path.exists(PROGRESS_FILE) else {}
        piste = (os.environ.get("TESTAMENT") or "at").strip().lower()
        if piste not in PISTES:
            sys.exit(f"TESTAMENT inconnu : {piste} (at ou nt)")
        # Une lecture terminee laisse sa place a l'autre.
        for p in (piste, "nt" if piste == "at" else "at"):
            liste = chapitres_piste(par_chap, p)
            pos = int(progress.get(p, 0) or 0)
            if pos < len(liste):
                piste = p
                break
        else:
            print("🏁 Toute la Bible a été publiée.")
            return
        livre, ch = liste[pos]
        rang = chapitres_ordre.index((livre, ch))
        print(f"📖 {NOM_PISTE[piste]} : {pos + 1}/{len(liste)}")
    print(f"📖 {nom_affiche(livre)} {ch}")

    heygen = voix_heygen()
    if refaire is not None and not heygen:
        sys.exit("Refaire : HeyGen indisponible, on ne refait pas avec Henri.")
    try:
        try:
            video, tl = faire_video(livre, ch, par_chap[(livre, ch)], rang)
        except Exception as e:
            if not heygen:
                raise
            signaler_echec("Voix HeyGen (Bible audio)",
                           f"{type(e).__name__} : {e} : chapitre refait avec Henri")
            voix_henri()
            video, tl = faire_video(livre, ch, par_chap[(livre, ch)], rang)
    except Exception as e:
        signaler_echec("Bible audio (vidéo)", f"{type(e).__name__} : {e}")
        finaliser("bible audio")
        sys.exit(1)

    if ESSAI:
        os.makedirs("echantillons", exist_ok=True)
        shutil.copy(video, "echantillons/")
        srt(tl, f"echantillons/{os.path.splitext(os.path.basename(video))[0]}.srt")
        with open("echantillons/description.txt", "w", encoding="utf-8") as f:
            f.write(titre_video(livre, ch) + "\n\n" + description(livre, ch, tl))
        vignette_bible(livre, ch, rang, "echantillons/vignette.png")
        print("🧪 ESSAI : rien n'est publié.")
        return

    cle_ch = f"{slugify_book(nom_affiche(livre))}/{ch}"
    ancien = (load_json(VIDEOS_FILE) if os.path.exists(VIDEOS_FILE) else {}).get(cle_ch)
    vid = publier("YouTube Bible audio", upload, video, livre, ch, tl, rang)
    if vid and refaire is not None:
        if ancien:
            try:
                remplacer_dans_playlists(youtube_client(), ancien, vid, livre)
            except Exception as e:
                print(f"⚠️  Playlists non remplacees : {str(e)[:160]}")
        videos = load_json(VIDEOS_FILE) if os.path.exists(VIDEOS_FILE) else {}
        videos[cle_ch] = vid
        save_json(VIDEOS_FILE, videos)
        publier_audio(video, cle_ch)
        refaire.setdefault("faits", {})[cle_ch] = {"nouveau": vid, "ancien": ancien}
        save_json(REFAIRE_FILE, refaire)
        print(f"💾 Refait : {cle_ch} ({ancien} -> {vid})")
        finaliser("bible audio")
        return
    if vid:
        publier("Facebook Bible audio", post_to_facebook, vid, livre, ch)
        videos = load_json(VIDEOS_FILE) if os.path.exists(VIDEOS_FILE) else {}
        videos[f"{slugify_book(nom_affiche(livre))}/{ch}"] = vid
        save_json(VIDEOS_FILE, videos)
        publier_audio(video, f"{slugify_book(nom_affiche(livre))}/{ch}")
        envoyer_dailymotion(video, livre, ch, tl, rang)
    # La progression n'avance que si la video est en ligne : sinon le meme
    # chapitre est retente au prochain passage (quota YouTube epuise, etc.).
    if vid and progress is not None:
        progress.pop("index", None)
        progress[piste] = pos + 1
        save_json(PROGRESS_FILE, progress)
        print(f"💾 {NOM_PISTE[piste]} : prochain chapitre {pos + 2}/{len(liste)}")
    finaliser("bible audio")


if __name__ == "__main__":
    main()

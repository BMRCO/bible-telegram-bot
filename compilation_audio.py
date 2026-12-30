"""compilation_audio.py : lectures longues pour ecouter (YouTube, 16:9).

Decision de BC (21 novembre 2026) : des videos longues de 20 a 60 min a ecouter,
« Psaumes pour la nuit », « L'Evangile de Jean »... Le texte biblique est lu tel
quel (voix du Henri, celle des Psaumes narres), verset apres verset, sur une
musique libre de Content ID qui baisse sous la voix. Rien n'est ajoute au texte :
le titre de la compilation, la reference de chaque verset, rien d'autre.

Compilations : compilations_audio.json (dans l'ordre de publication). Chaque
passage est « Livre N » (chapitre entier), « theme:<slug> » (versets d'un theme
du site) ou « liste:<fichier.json> » (liste de references). Jamais deux fois la
meme compilation : progress_compilations.json ({"faites": [...]}).

Video : une image fixe par verset (verset, reference), assemblee par ffmpeg,
donc rapide meme pour une heure. Chapitres YouTube dans la description.

    python compilation_audio.py                 -> compilation suivante
    python compilation_audio.py psaumes-nuit    -> compilation precise
    ESSAI=1 LIMITE=12 python compilation_audio.py psaumes-nuit
                                                -> echantillons/, rien n'est publie

N'affiche jamais de jeton ni de secret.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import bot
from bot import (APP_URL, clean_text, strip_rubric, is_rubric, load_json, save_json, publier,
                 signaler_echec, finaliser, slugify_book, get_bible_index, BOOK_NAME_MAP)
import psaume_meditation as pm
import yt_themes
from musique_revendiquee import libres

COMPILATIONS = "compilations_audio.json"
PROGRESS_FILE = "progress_compilations.json"
VIDEOS_FILE = "videos_compilations.json"
ESSAI = os.environ.get("ESSAI") == "1"
LIMITE = int(os.environ.get("LIMITE", "0") or 0)       # essai court : N versets seulement

W, H = 1920, 1080
SR = pm.SR
GAR = "fonts/EBGaramond-Regular.ttf"
GAR_IT = "fonts/EBGaramond-Italic.ttf"
# Lettre grasse et etroite des miniatures « pour dormir » (BC, 27 nov. 2026 : capes
# lisibles sur un telephone). Anton, SIL Open Font License (fonts/OFL-Anton.txt).
ANTON = "fonts/Anton-Regular.woff"
OR = (214, 178, 106)
OR_CLAIR = (236, 210, 150)
CREME = (244, 236, 218)
GRIS = (150, 140, 124)
FOND_HAUT, FOND_BAS = (12, 11, 16), (34, 28, 22)

AVANT, APRES = 0.5, 1.6          # silence avant / apres chaque verset (s)
TITRE_DUREE_MIN = 10.5     # un chapitre YouTube dure au moins 10 s
FIN_DUREE = 8.0
PLAYLIST = "🎧 Lectures pour méditer | Louis Segond 1910"
PLAYLIST_DESC = ("Des lectures longues de la Bible Louis Segond 1910, à écouter : Psaumes, "
                 "Évangiles, versets par thème. Le texte seul, lu calmement. "
                 "LaBible.app, gratuite et sans publicité : https://labible.app")
# Playlist propre aux videos « pour dormir » (BC, 4 dec. 2026). Elles restent aussi
# dans la playlist generale ci-dessus.
PLAYLIST_DORMIR = "🌙 La Bible pour dormir | Louis Segond 1910"
PLAYLIST_DORMIR_DESC = ("Endormez-vous avec la Parole de Dieu 🌧️ La Bible Louis Segond 1910 lue "
                        "lentement, au son d'une pluie douce, sur des paysages de nature. "
                        "LaBible.app, gratuite et sans publicité : https://labible.app")
# Playlist des prieres de la Bible (BC, 4 dec. 2026 : « prières só com a leitura da
# Bíblia. Não nossas. ») : uniquement des passages ou l'on parle a Dieu, lus tels quels.
PLAYLIST_PRIERES = "🙏 Prières de la Bible | Louis Segond 1910"
PLAYLIST_PRIERES_DESC = ("Les prières de la Bible, lues telles qu'elles sont écrites dans la "
                         "Bible Louis Segond 1910 : Psaumes, Notre Père, bénédictions. "
                         "LaBible.app, gratuite et sans publicité : https://labible.app")
HASHTAGS = "#Bible #LouisSegond #LSG1910 #ParoleDeDieu #BibleAudio #LaBibleApp"


# ─── Contenu ────────────────────────────────────────────────────────────────
def nom_livre(livre):
    return BOOK_NAME_MAP.get(livre, livre)


def chapitre(livre, ch):
    idx = get_bible_index()
    reel = nom_livre(livre)
    if reel not in idx:
        reel = next((k for k in idx if k.lower() == reel.lower()), reel)
    vs = idx[reel][str(ch)]
    return [(int(v), vs[v]) for v in sorted(vs, key=int)]


def tete(livre, ch):
    return f"Psaume {ch}" if livre == "Psaumes" else f"{livre} {ch}"


def segments(comp):
    """[(titre du segment ou None, [(reference affichee, texte), ...])]"""
    out = []
    for p in comp["passages"]:
        if p.startswith("theme:"):
            refs = [(b, int(c), int(v)) for b, c, v in yt_themes.themes()[p[6:]]["refs"]]
            out.append((None, [(f"{b} {c}:{v}", bot.load_verse(b, c, v)) for b, c, v in refs]))
        elif p.startswith("liste:"):
            items = []
            for r in load_json(p[6:]):
                # « Livre C:V » ou une plage « Livre C:V-W » (derniers temps, 22 nov. 2026)
                m = re.match(r"^(.+?)\s+(\d+):(\d+)(?:-(\d+))?$", r)
                livre, ch, v = m.group(1), int(m.group(2)), int(m.group(3))
                for n in range(v, int(m.group(4) or v) + 1):
                    items.append((f"{livre} {ch}:{n}", bot.load_verse(livre, ch, n)))
            out.append((None, items))
        elif p.startswith("plage:"):
            # « plage:Titre|Livre C:V-W » : un passage titre (paraboles, 25 nov. 2026)
            titre_p, r = p[6:].split("|", 1)
            m = re.match(r"^(.+?)\s+(\d+):(\d+)(?:-(\d+))?$", r.strip())
            livre, ch, v = m.group(1), int(m.group(2)), int(m.group(3))
            out.append((titre_p.strip(), [(f"{livre} {ch}:{n}", bot.load_verse(livre, ch, n))
                                          for n in range(v, int(m.group(4) or v) + 1)]))
        else:
            m = re.match(r"^(.+?)\s+(\d+)$", p)
            livre, ch = m.group(1), int(m.group(2))
            vs = [(n, t) for n, t in chapitre(livre, ch) if not (n == 1 and is_rubric(t))]
            out.append((tete(livre, ch), [(f"{tete(livre, ch)}:{n}" if livre != "Psaumes"
                                           else f"Psaume {ch}:{n}", t) for n, t in vs]))
    # pas deux fois le meme verset dans une compilation
    vus, propre = set(), []
    for titre, items in out:
        garde = []
        for ref, t in items:
            if ref not in vus:
                vus.add(ref); garde.append((ref, t))
        if garde:
            propre.append((titre, garde))
    return propre


# ─── Images ─────────────────────────────────────────────────────────────────
def _f(path, size):
    return ImageFont.truetype(path, size)


def fond():
    a = np.linspace(0, 1, H)[:, None, None]
    g = (np.array(FOND_HAUT) * (1 - a) + np.array(FOND_BAS) * a) * np.ones((1, W, 1))
    y, x = np.ogrid[:H, :W]
    halo = np.exp(-(((x - W / 2) / (W * 0.45)) ** 2 + ((y - H * 0.48) / (H * 0.5)) ** 2))
    g = g + halo[..., None] * np.array([26, 20, 10])
    return Image.fromarray(np.clip(g, 0, 255).astype(np.uint8))


FOND = None
NATURE = None      # chemin de la boucle video de nature (series « pour dormir »)
ZONE = None        # comp["zone_texte"] = [x0, y0, x1, y1] : le texte dans une partie de l'image
VOILE = 150        # voile sombre sur le fond de nature (comp["voile"] : plus clair le matin)

# Fonds de nature (Pixabay, licence Pixabay, sans Content ID), choisis par BC le
# 27 nov. 2026. Telecharges a la fabrication, jamais gardes dans le depot.
NATURE_VIDEOS = {
    "pluie-feuilles": "https://cdn.pixabay.com/video/2021/09/04/87476-601149398_large.mp4",
    "foret-rayons": "https://cdn.pixabay.com/video/2025/10/20/311049_large.mp4",
    "foret-brume": "https://cdn.pixabay.com/video/2026/10/14/382582_large.mp4",
    "brume-matin": "https://cdn.pixabay.com/video/2022/10/23/136182-764387455_large.mp4",
    # Levers du soleil pour les prieres du matin (choisis par BC le 4 dec. 2026,
    # sans construction ni personne : planches n.os 2, 3, 4, 5, 9)
    "aube-nuages": "https://cdn.pixabay.com/video/2025/07/06/289855_large.mp4",
    "aube-plage": "https://cdn.pixabay.com/video/2024/02/02/199001-909564581_large.mp4",
    "aube-montagnes": "https://cdn.pixabay.com/video/2017/01/07/7127-336300875_large.mp4",
    "aube-foret": "https://cdn.pixabay.com/video/2023/11/19/189813-887078786_large.mp4",
    "aube-brouillard": "https://cdn.pixabay.com/video/2025/02/23/260397_large.mp4",
    # Feu de bois pour les lectures « au coin du feu » (BC, 22 dec. 2026 : « modelo
    # tipo lareira acesa ») : braises et buches, sans personne ni decor de fete
    "feu-braises": "https://cdn.pixabay.com/video/2025/02/10/257593_large.mp4",
    "feu-buches": "https://cdn.pixabay.com/video/2021/09/05/87634-601467001_large.mp4",
    "feu-foyer": "https://cdn.pixabay.com/video/2021/09/11/88187-602915532_large.mp4",
    "feu-flammes": "https://cdn.pixabay.com/video/2016/02/29/2336-157269911_large.mp4",
    # Images fournies par BC (30 dec. 2026), feu anime par scripts/animer_feu.py
    "bible-feu-pluie": "assets/fonds_feu/bible-feu-pluie.mp4",      # video de BC
    "bible-cheminee": "assets/fonds_feu/bible-cheminee.mp4",
    "foyer-pierre": "assets/fonds_feu/foyer-pierre.mp4",
    "feu-lac-etoiles": "assets/fonds_feu/feu-lac-etoiles.mp4",
    # Soir et nuit pour les prieres du soir (choisis par BC le 4 dec. 2026 ; grillons gardes)
    "soir-ciel": "https://cdn.pixabay.com/video/2024/01/29/198475-907576412_large.mp4",
    "nuit-lac-lune": "https://cdn.pixabay.com/video/2025/08/07/295982_large.mp4",
    "soir-lac-arbres": "https://cdn.pixabay.com/video/2018/04/24/15779-266806346_large.mp4",
    "soir-reflet": "https://cdn.pixabay.com/video/2022/11/02/137444-766326317_large.mp4",
    "soir-nuages": "https://cdn.pixabay.com/video/2024/03/13/204006-923133925_large.mp4",
    # Eau, pluie et matin calme pour les Shorts de priere (verifies en 9:16 le 9 dec. 2026,
    # planche « apercus » : sans construction ni personne)
    "ruisseau-foret": "https://cdn.pixabay.com/video/2022/06/17/120641-721759658_large.mp4",
    "eau-feuilles": "https://cdn.pixabay.com/video/2022/10/23/136189-764387475_large.mp4",
    "ruisseau-vert": "https://cdn.pixabay.com/video/2024/06/10/216137_large.mp4",
    "ruisseau-calme": "https://cdn.pixabay.com/video/2024/06/10/216138_large.mp4",
    "cascade-douce": "https://cdn.pixabay.com/video/2024/06/10/216134_large.mp4",
    "ruisseau-rayons": "https://cdn.pixabay.com/video/2021/10/08/91342-629589170_large.mp4",
    "ruisseau-mousse": "https://cdn.pixabay.com/video/2026/10/13/382385_large.mp4",
    "etang-automne": "https://cdn.pixabay.com/video/2022/12/11/142580-780232346_large.mp4",
    "perce-neige": "https://cdn.pixabay.com/video/2025/03/25/267473_large.mp4",
    "pluie-feuille": "https://cdn.pixabay.com/video/2022/11/08/138222-769141498_large.mp4",
    "pluie-sombre": "https://cdn.pixabay.com/video/2020/12/06/58461-488804256_large.mp4",
    "pluie-lierre": "https://cdn.pixabay.com/video/2022/03/21/111523-691223030_large.mp4",
    "pluie-branches": "https://cdn.pixabay.com/video/2022/05/21/117653-712422054_large.mp4",
}

# Sons de la nature sous la voix (BC, 4 dec. 2026 : « fundos com barulhos da manhã »,
# « barulhos calmos da noite ») : vrais enregistrements CC0 d'OpenGameArt, en boucle.
#   oiseaux  : « Ambient Bird Sounds », isaiah658 (CC0), 30 s
#   riviere  : « Sea and river wave sounds », RandomMind (CC0), 5 min
#   grillons : « Crickets Ambient Noise - loopable » (CC0), 11 s
# BC, 4 dec. : « barulhos mais calmos, não muito agressivos » : volume bas et aigus
# adoucis (passe-bas), pour un fond lointain qui ne couvre jamais la voix.
AMBIANCES = {
    "oiseaux": ("https://opengameart.org/sites/default/files/birds-isaiah658.ogg", 0.12, 3500),
    "riviere": ("https://opengameart.org/sites/default/files/VistulaShort.mp3", 0.16, 2500),
    "grillons": ("https://opengameart.org/sites/default/files/crickets_1.mp3", 0.08, 4000),
    # plus calmes (4 dec.) : « Birds and Wind - Ambient » de Spring (CC0, sans synthe),
    # « Forest Ambience » de TinyWorlds (CC0, boucle sans raccord)
    "oiseaux-vent": ("https://opengameart.org/sites/default/files/Birds%20and%20Wind%20-%20Ambient_0.ogg", 0.18, 4000),
    "foret": ("https://opengameart.org/sites/default/files/Forest_Ambience.mp3", 0.18, 4000),
}


def ambiances(noms, dossier):
    """[(fichier, filtre ffmpeg)] des sons demandes ; un son indisponible est saute."""
    import requests
    out = []
    for nom in noms:
        url, vol, passe_bas = AMBIANCES[nom]
        try:
            r = requests.get(url, timeout=120, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            f = os.path.join(dossier, f"ambiance_{nom}{os.path.splitext(url)[1]}")
            open(f, "wb").write(r.content)
            out.append((f, f"lowpass=f={passe_bas},volume={vol}"))
            print(f"🐦 Ambiance : {nom}")
        except Exception as e:
            print(f"⚠️  Ambiance {nom} indisponible ({str(e)[:100]})")
    return out


# Vraie pluie enregistree (BC, 27 nov. : le bruit genere « parece interferencia ») :
# « Rain (loopable) » de Ylmir, OpenGameArt, licence CC0 (sans attribution),
# quatre boucles de 25 a 45 s enregistrees a une fenetre.
PLUIE_ZIP = "https://opengameart.org/sites/default/files/Rain%20OGG.zip"
# pluie legere (BC, 28 nov. 2026) ; plus douce encore (BC, 16 dec. 2026 : « suavizar a
# chuva, ta muito forte ») : environ -5 dB et aigus plus adoucis
PLUIE_FILTRE = "lowpass=f=3000,volume=0.12"


# Feu de bois enregistre : « Fireplace Sound loop » de PagDev, OpenGameArt, licence CC0
# (sans attribution). Une lecture avec "feu": true garde tout le reste des lectures
# « pour dormir » ("pluie": true) ; seul le son et les mots changent.
FEU_WAV = "https://opengameart.org/sites/default/files/fire.wav"
FEU_FILTRE = "lowpass=f=6000,volume=0.16"


def feu_enregistre(dossier):
    """Telecharge la boucle de feu de bois (wav). None si indisponible."""
    import requests
    try:
        r = requests.get(FEU_WAV, timeout=180, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        brut = os.path.join(dossier, "feu_brut.wav")
        open(brut, "wb").write(r.content)
        sortie = os.path.join(dossier, "feu.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", brut,
                        "-ar", "48000", "-ac", "2", sortie], check=True)
        print("🔥 Feu de bois enregistré")
        return sortie
    except Exception as e:
        print(f"⚠️  Feu de bois indisponible ({str(e)[:120]})")
        return None


def feu_et_pluie(dossier):
    """Le bois qui crepite devant, la pluie sur la vitre derriere (15 min, en boucle)."""
    feu, pluie = feu_enregistre(dossier), pluie_enregistree(dossier)
    if not (feu and pluie):
        return feu or pluie
    sortie = os.path.join(dossier, "feu_pluie.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-stream_loop", "-1", "-i", feu,
                    "-stream_loop", "-1", "-i", pluie, "-filter_complex",
                    "[1:a]aformat=sample_rates=48000:channel_layouts=stereo,lowpass=f=3000,volume=0.45[p];"
                    "[0:a]aformat=sample_rates=48000:channel_layouts=stereo[f];"
                    "[f][p]amix=inputs=2:duration=first:normalize=0", "-t", "900", sortie], check=True)
    return sortie


def pluie_enregistree(dossier):
    """Telecharge les boucles de pluie et les enchaine en une piste d'environ 2 min,
    en fondu croise, qui tournera en boucle sous la voix. None si indisponible."""
    import io
    import zipfile
    import requests
    try:
        r = requests.get(PLUIE_ZIP, timeout=120, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        z = zipfile.ZipFile(io.BytesIO(r.content))
        noms = sorted(n for n in z.namelist() if n.lower().endswith((".ogg", ".mp3", ".wav")))
        if not noms:
            return None
        fichiers = []
        for n in noms:
            f = os.path.join(dossier, "pluie_" + os.path.basename(n))
            open(f, "wb").write(z.read(n))
            fichiers.append(f)
        sortie = os.path.join(dossier, "pluie.wav")
        if len(fichiers) == 1:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", fichiers[0],
                            "-ar", "48000", "-ac", "2", sortie], check=True)
            return sortie
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-nostdin"]
        for f in fichiers:
            cmd += ["-i", f]
        fc, prec = "", "[0:a]"
        for i in range(1, len(fichiers)):
            fc += f"{prec}[{i}:a]acrossfade=d=3[x{i}];"
            prec = f"[x{i}]"
        fc = fc.rstrip(";")
        subprocess.run(cmd + ["-filter_complex", fc, "-map", prec, "-ar", "48000", "-ac", "2", sortie],
                       check=True)
        print(f"🌧️  Pluie enregistrée : {len(fichiers)} boucle(s)")
        return sortie
    except Exception as e:
        print(f"⚠️  Pluie enregistrée indisponible ({str(e)[:120]}) : pluie générée")
        return None


def boucle_nature(nom, dossier):
    """Telecharge la video et en fait une boucle sans raccord visible : la fin se
    fond dans le debut (fondu de 1,5 s). 1920x1080, 24 i/s, sans son."""
    import requests
    brut = os.path.join(dossier, f"nature_{nom}.mp4")
    if NATURE_VIDEOS[nom].startswith("assets/"):
        brut = NATURE_VIDEOS[nom]                  # boucle gardee dans le depot
    else:
        r = requests.get(NATURE_VIDEOS[nom], timeout=180, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        open(brut, "wb").write(r.content)
    d = min(bot.duree_media(brut) or 20.0, 40.0)
    boucle = os.path.join(dossier, f"boucle_{nom}.mp4")
    f = 1.5
    fc = (f"[0:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=24,"
          f"format=yuv420p,split=2[a][b];"
          f"[a]trim={f}:{d},setpts=PTS-STARTPTS[corps];[b]trim=0:{f},setpts=PTS-STARTPTS[debut];"
          f"[corps][debut]xfade=transition=fade:duration={f}:offset={d - 2 * f:.3f}[v]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", brut, "-filter_complex", fc,
                    "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", boucle],
                   check=True)
    return boucle


def cycle_nature(noms, dossier, plan=180, fondu=4):
    """Plusieurs paysages a la suite (BC, 27 nov. 2026 : « varias paisagens ») :
    chacun reste `plan` secondes, puis se fond lentement dans le suivant, et le
    dernier se fond dans le premier, si bien que le cycle tourne sans raccord
    sous une lecture de plusieurs heures."""
    boucles = [boucle_nature(n, dossier) for n in noms]
    if len(boucles) == 1:
        return boucles[0]
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-nostdin"]
    for b in boucles + [boucles[0]]:
        cmd += ["-stream_loop", "-1", "-i", b]
    n = len(boucles)
    fc = f"[0:v]trim={fondu}:{plan},setpts=PTS-STARTPTS[s0];"
    for k in range(1, n):
        fc += f"[{k}:v]trim=0:{plan},setpts=PTS-STARTPTS[s{k}];"
    fc += f"[{n}:v]trim=0:{fondu},setpts=PTS-STARTPTS[s{n}];"
    prec, long = "[s0]", plan - fondu
    for k in range(1, n + 1):
        lk = plan if k < n else fondu
        fc += f"{prec}[s{k}]xfade=transition=fade:duration={fondu}:offset={long - fondu:.3f}[x{k}];"
        prec, long = f"[x{k}]", long + lk - fondu
    cycle = os.path.join(dossier, "cycle_nature.mp4")
    subprocess.run(cmd + ["-filter_complex", fc.rstrip(";"), "-map", prec, "-an", "-c:v", "libx264",
                          "-preset", "veryfast", "-crf", "20", "-t", f"{long:.3f}", cycle], check=True)
    return cycle


def _lignes(d, texte, font, largeur):
    # La ponctuation haute (; : ! ? ») reste collee au mot d'avant, et « au mot
    # d'apres : jamais un « ! » seul en debut de ligne (vu le 4 dec. 2026).
    # Affichage seulement : le texte LSG ne change pas.
    import re
    texte = re.sub(r"\s+([;:!?»])", "\u2060\\1", texte)
    texte = re.sub(r"«\s+", "«\u2060", texte)
    mots, lignes, cur = [m.replace("\u2060", " ") for m in texte.split()], [], ""
    for m in mots:
        t = (cur + " " + m).strip()
        if d.textlength(t, font=font) <= largeur:
            cur = t
        else:
            if cur:
                lignes.append(cur)
            cur = m
    if cur:
        lignes.append(cur)
    return lignes


def _centre(d, y, txt, font, fill):
    x = ((ZONE[0] + ZONE[2] if ZONE else W) - d.textlength(txt, font=font)) / 2
    if NATURE:
        d.text((x + 3, y + 3), txt, font=font, fill=(0, 0, 0, 170))
    d.text((x, y), txt, font=font, fill=fill)


def voile_zone():
    """Voile leger partout, plus sombre (bords fondus) derriere le texte seulement :
    le feu et la Bible gardent leur lumiere (BC, 30 dec. 2026)."""
    from PIL import ImageFilter
    a = Image.new("L", (W, H), VOILE)
    ImageDraw.Draw(a).rectangle([ZONE[0], -200, W + 200, ZONE[3]], fill=165)
    a = a.filter(ImageFilter.GaussianBlur(70))
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    im.putalpha(a)
    return im


def cadre(titre_comp):
    if NATURE:
        # calque transparent pose sur la video : un voile sombre pour la lecture
        im = voile_zone() if ZONE else Image.new("RGBA", (W, H), (0, 0, 0, VOILE))
    else:
        im = FOND.copy()
    d = ImageDraw.Draw(im)
    _centre(d, 50, "LaBible.app  ·  Bible Louis Segond 1910", _f(GAR, 40 if NATURE else 34), GRIS)
    mil = (ZONE[0] + ZONE[2]) / 2 if ZONE else W / 2
    d.line([(mil - 60, 124), (mil + 60, 124)], fill=OR, width=2)
    if not ZONE:
        _centre(d, H - 96, titre_comp, _f(GAR_IT, 42 if NATURE else 36), GRIS)
    return im, d


def decalage():
    return (ZONE[1] + ZONE[3]) // 2 - H // 2 if ZONE else 0


def image_verset(titre_comp, ref, texte, chemin):
    im, d = cadre(titre_comp)
    txt = f"« {texte} »"
    # BC, 29 nov. 2026 : « o tamanho das letras poderia ser um pouco maior »
    # BC, 29 nov. 2026 (soir) : « as letras poderias preencher mais » : le verset
    # occupe presque tout l'ecran, dans les deux formats
    larg, haut = (ZONE[2] - ZONE[0], ZONE[3] - ZONE[1] - 90) if ZONE else (W - 200, 760)
    for taille in range(76 if ZONE else 100, 33, -2):
        f = _f(GAR, taille)
        lg = _lignes(d, txt, f, larg)
        hl = int(taille * 1.32)
        if len(lg) * hl <= haut:
            break
    bloc = len(lg) * hl + 40 + 50
    y = ((ZONE[1] + ZONE[3] if ZONE else H) - bloc) // 2 + 10
    for l in lg:
        _centre(d, y, l, f, CREME)
        y += hl
    _centre(d, y + 30, ref, _f(GAR, 58), OR_CLAIR)
    im.save(chemin, quality=92)


def image_titre(comp, chemin, minutes=None):
    im, d = cadre("")
    _centre(d, 380 + decalage(), comp["titre"], _f(GAR, 96), CREME)
    _centre(d, 520 + decalage(), comp["sous_titre"], _f(GAR_IT, 54), OR_CLAIR)
    if minutes and minutes >= 60:
        # sans la duree en dessous d'une heure (comme le titre et la miniature)
        h_, m_ = divmod(minutes, 60)
        _centre(d, 640 + decalage(), f"{h_} h" + (f" {m_:02d}" if m_ else ""), _f(GAR, 40), GRIS)
    im.save(chemin, quality=92)


def image_segment(titre_comp, titre_seg, chemin):
    im, d = cadre(titre_comp)
    _centre(d, 470 + decalage(), titre_seg, _f(GAR, 110), OR_CLAIR)
    im.save(chemin, quality=92)


def image_fin(chemin):
    im, d = cadre("")
    _centre(d, 420 + decalage(), "LaBible.app", _f(GAR, 110), CREME)
    _centre(d, 570 + decalage(), "La Bible Louis Segond 1910, gratuite et sans publicité", _f(GAR_IT, 48), OR_CLAIR)
    im.save(chemin, quality=92)


DMS = "fonts/DMSerifDisplay-Regular.ttf"
DMS_IT = "fonts/DMSerifDisplay-Italic.ttf"
POPPINS = "fonts/Poppins-Medium.ttf"


def _espace(d, xy, txt, ft, fill, track):
    x, y = xy
    for c in txt:
        d.text((x, y), c, font=ft, fill=fill)
        x += d.textlength(c, font=ft) + track


def miniature_illustree(comp, minutes, chemin):
    """Capa ilustrada (BC, 16 dec. 2026 : « agora sim ») : cena da historia sem
    rostos (fotografia de cinema ou pintura a oleo), o nome em grande, uma frase
    LSG do momento forte, « HISTOIRE BIBLIQUE POUR DORMIR » em cima e
    « PLUIE DOUCE · duree · LABIBLE.APP » em baixo.
    comp["capa"] = {"image", "nom", "citation", "ref", "cote": "gauche"|"droite",
    "surtitre" (facultatif)}"""
    from PIL import ImageFilter
    c = comp["capa"]
    w, h = 1280, 720
    im = Image.open(c["image"]).convert("RGB").resize((w, h)).convert("RGBA")
    droite = c.get("cote") == "droite"
    voile = Image.new("L", (w, h))
    dv = ImageDraw.Draw(voile)
    for x in range(w):
        t = x / w if droite else 1 - x / w
        dv.line([(x, 0), (x, h)], fill=int(max(0, min(215, (t - 0.35) * 2.2 * 215))))
    im.alpha_composite(Image.merge("RGBA", (*Image.new("RGB", (w, h), (6, 8, 12)).split(), voile)))
    cal = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(cal)
    x0 = 700 if droite else 70
    larg = w - x0 - 60 if droite else 560
    dore, creme = (214, 170, 92, 255), (244, 236, 222, 255)
    _espace(d, (x0, 150), c.get("surtitre", "HISTOIRE BIBLIQUE POUR DORMIR"), _f(POPPINS, 21), dore, 3)
    t = 150
    while t > 60 and d.textlength(c["nom"], font=_f(DMS, t)) > larg:
        t -= 6
    d.text((x0 - 4, 185), c["nom"], font=_f(DMS, t), fill=creme)
    y = 185 + int(t * 1.05) + 10
    d.line([(x0, y), (x0 + 90, y)], fill=dore, width=3)
    y += 26
    fc = _f(DMS_IT, 38)
    lignes, ligne = [], ""
    for m in ("« " + c["citation"] + " »").split():
        if ligne and d.textlength(ligne + " " + m, font=fc) > larg:
            lignes.append(ligne)
            ligne = m
        else:
            ligne = (ligne + " " + m).strip()
    lignes.append(ligne)
    for l in lignes:
        d.text((x0, y), l, font=fc, fill=(236, 226, 206, 240))
        y += 48
    d.text((x0, y + 8), c["ref"], font=_f(POPPINS, 20), fill=(200, 190, 170, 230))
    pied = ("AU COIN DU FEU  ·  " if comp.get("feu") else "PLUIE DOUCE  ·  ") if comp.get("pluie") else ""
    pied += (duree_lisible(minutes) + "  ·  " if minutes >= 60 else "") + "LABIBLE.APP"   # pas de minutes (BC, 24 nov.)
    _espace(d, (x0, h - 70), pied, _f(POPPINS, 19), (214, 200, 176, 220), 2)
    ombre = Image.new("RGBA", (w, h), (0, 0, 0, 200))
    ombre.putalpha(cal.split()[3].filter(ImageFilter.GaussianBlur(6)))
    im.alpha_composite(ombre, (2, 4))
    im.alpha_composite(cal)
    im.convert("RGB").save(chemin, quality=92)


def miniature(comp, minutes, chemin):
    w, h = 1280, 720
    if comp.get("capa") and os.path.exists(comp["capa"]["image"]):
        return miniature_illustree(comp, minutes, chemin)
    if comp.get("miniature_image") and comp.get("miniature_lignes"):
        return miniature_forte(comp, minutes, Image.open(comp["miniature_image"]).convert("RGB").resize((w, h)), chemin)
    if NATURE:
        image = chemin + ".nature.jpg"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-ss", "3", "-i", NATURE,
                        "-frames:v", "1", "-vf", f"scale={w}:{h}", image], check=True)
        im = Image.open(image).convert("RGB")
        if comp.get("miniature_lignes"):
            return miniature_forte(comp, minutes, im, chemin)
        im = Image.blend(im, Image.new("RGB", (w, h), (0, 0, 0)), 0.5)
        return miniature_nature(comp, minutes, im, chemin)
    if comp.get("miniature_lignes"):
        return miniature_forte(comp, minutes, FOND.resize((w, h)).convert("RGB"), chemin)
    im = FOND.resize((w, h))
    d = ImageDraw.Draw(im)
    for taille in range(112, 50, -4):
        f = _f(GAR, taille)
        lg = _lignes(d, comp["titre"], f, w - 140)
        if len(lg) <= 2:
            break
    hl = int(taille * 1.12)
    f2 = _f(GAR_IT, 50)
    # Sans la duree (BC, 24 nov. 2026 : « tira os minutos da capa ») ; YouTube
    # l'affiche deja. Seule une lecture d'une heure ou plus la porte.
    if minutes >= 60:
        h_, m_ = divmod(minutes, 60)
        t2 = f"{h_} h" + (f" {m_:02d}" if m_ else "") + " · Bible Louis Segond 1910"
    else:
        t2 = "Bible Louis Segond 1910"
    bloc = len(lg) * hl + 50 + 60
    y = (h - bloc) // 2
    bas = y
    for l in lg:
        x = (w - d.textlength(l, font=f)) / 2
        d.text((x, y), l, font=f, fill=CREME)
        bas = d.textbbox((x, y), l, font=f)[3]
        y += hl
    y = bas + 30
    d.line([(w / 2 - 70, y), (w / 2 + 70, y)], fill=OR, width=3)
    d.text(((w - d.textlength(t2, font=f2)) / 2, y + 24), t2, font=f2, fill=OR_CLAIR)
    im.save(chemin, quality=92)


def miniature_forte(comp, minutes, im, chemin):
    """Miniature en lettres grasses : premiere ligne dorée, les suivantes en blanc,
    la derniere plus petite ; « LaBible.app · Louis Segond 1910 » discret en bas.
    comp["miniature_lignes"] : liste de lignes, {duree} remplace par la duree."""
    from PIL import ImageFilter
    w, h = im.size
    # assombrir, plus fort sur les bords
    y_, x_ = np.ogrid[:h, :w]
    vign = comp.get("miniature_sombre", 0.38) + 0.37 * np.clip(((x_ - w / 2) / (w * 0.6)) ** 2 + ((y_ - h / 2) / (h * 0.6)) ** 2, 0, 1)
    a = np.asarray(im.convert("RGB"), dtype=np.float32) * (1 - vign[..., None])
    base = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")
    lignes = [avec_duree(l, minutes).upper() for l in comp["miniature_lignes"]]
    calque = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(calque)
    polices = []
    for i, l in enumerate(lignes):
        maxi = 150 if i < len(lignes) - 1 else 74
        t = maxi
        while t > 30 and d.textlength(l, font=_f(ANTON, t)) > w - 110:
            t -= 4
        polices.append(_f(ANTON, t))
    hauteurs = [int(f.size * 1.08) for f in polices]
    if len(hauteurs) > 1:
        hauteurs[-2] += 22          # un peu d'air avant la ligne du bas
    y = comp.get("miniature_y", (h - sum(hauteurs) - 40) // 2)
    for i, (l, f) in enumerate(zip(lignes, polices)):
        couleur = (247, 205, 92) if i == 0 else (250, 248, 242)
        d.text(((w - d.textlength(l, font=f)) / 2, y), l, font=f, fill=couleur + (255,))
        y += hauteurs[i]
    pied = _f(GAR, 30)
    marque = "LaBible.app  ·  Louis Segond 1910"
    d.text(((w - d.textlength(marque, font=pied)) / 2, h - 62), marque, font=pied, fill=CREME + (230,))
    ombre = calque.split()[3].filter(ImageFilter.GaussianBlur(8))
    base.paste(Image.new("RGBA", (w, h), (0, 0, 0, 255)), (5, 7), ombre)
    base.alpha_composite(calque)
    base.convert("RGB").save(chemin, quality=93)


def miniature_nature(comp, minutes, im, chemin):
    """Grandes lettres dorees en capitales, lisibles sur un telephone."""
    from PIL import ImageFilter
    w, h = im.size
    titre = comp.get("titre_miniature", comp["titre"]).upper()
    calque = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(calque)
    for taille in range(150, 60, -6):
        f = _f(GAR, taille)
        lg = _lignes(d, titre, f, w - 120)
        if len(lg) <= 2:
            break
    hl = int(taille * 1.02)
    if comp.get("sous_miniature"):
        t2 = comp["sous_miniature"].format(duree=duree_lisible(minutes))
    elif minutes >= 60:
        t2 = duree_lisible(minutes) + " · Bible Louis Segond 1910"
    else:
        t2 = "Bible Louis Segond 1910"
    f2 = _f(GAR_IT, 60)
    y = (h - (len(lg) * hl + 90)) // 2
    for l in lg:
        # trait epaissi (la marque n'a pas de graisse grasse) : lisible sur un telephone
        d.text(((w - d.textlength(l, font=f)) / 2, y), l, font=f, fill=OR_CLAIR + (255,),
               stroke_width=3, stroke_fill=OR_CLAIR + (255,))
        y += hl
    d.text(((w - d.textlength(t2, font=f2)) / 2, y + 26), t2, font=f2, fill=CREME + (255,))
    ombre = calque.split()[3].filter(ImageFilter.GaussianBlur(10)).point(lambda v: min(255, int(v * 1.4)))
    base = im.convert("RGBA")
    base.paste(Image.new("RGBA", (w, h), (0, 0, 0, 255)), (4, 6), ombre)
    base.alpha_composite(calque)
    base.convert("RGB").save(chemin, quality=92)


# ─── Montage ────────────────────────────────────────────────────────────────
def hms(s):
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def musique_longue(duree, dossier):
    pistes = sorted(os.path.join("music_meditation", f) for f in os.listdir("music_meditation")
                    if f.lower().endswith((".mp3", ".m4a", ".ogg", ".wav")))
    pistes = libres(pistes) or []
    if not pistes:
        return None
    import random
    random.Random(int(duree)).shuffle(pistes)
    total, choix = 0.0, []
    while total < duree + 10:
        for p in pistes:
            choix.append(p)
            # bot.duree_media : marche aussi sans ffprobe (secours imageio-ffmpeg) ;
            # une piste illisible compte pour 2 min, pour ne jamais boucler sans fin
            total += bot.duree_media(p) or 120.0
            if total >= duree + 10:
                break
    liste = os.path.join(dossier, "musique.txt")
    with open(liste, "w") as f:
        for p in choix:
            f.write(f"file '{os.path.abspath(p)}'\n")
    sortie = os.path.join(dossier, "musique.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", liste,
                    "-ar", "48000", "-ac", "2", sortie], check=True)
    return sortie


# Musique des videos « pour dormir » : pistes de The Cynic Project (cynicmusic.com),
# CC0 sur OpenGameArt, hors Bibliotheque audio du YouTube. « Another August »
# choisie par BC le 28 nov. 2026 ; le 30 nov. : « ta muito repetitivo » (une piste
# de 3 min 30 en boucle sur 4 h). Desormais plusieurs pistes calmes s'enchainent
# en fondu (~25 min avant que le cycle ne recommence).
MUSIQUES_DORMIR = [
    "013_Another_August.mp3",      # Another August
    "007_Synthwave_421k.mp3",      # Calm Relax 1
    "001_Synthwave_4k.mp3",        # Calm Ambient 1
    "006_lifeWave2k.mp3",          # Calm Ambient 3
    "002_Synthwave_15k.mp3",       # Calm Ambient 2 (sautee si le nom ne repond pas)
]
# BC, 30 nov. 2026 : « para dormir tem que ser bem suave e variado » : pas de piano
# enjoue (Calm Piano 1 retiree), aigus adoucis, fondus longs entre les pistes.
MUSIQUE_FILTRE = "lowpass=f=5000,loudnorm=I=-22:TP=-3:LRA=9"
OGA = "https://opengameart.org/sites/default/files/"


def musique_dormir(dossier, fondu=12.0):
    """Les pistes s'enchainent en fondu, et la derniere se fond dans la premiere :
    le cycle tourne sans raccord avec -stream_loop. Une piste indisponible est
    sautee ; aucune : None (voix et pluie seules)."""
    import requests
    pistes = []
    for nom in MUSIQUES_DORMIR:
        try:
            src = os.path.join(dossier, "md_" + nom)
            r = requests.get(OGA + nom, timeout=120, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            open(src, "wb").write(r.content)
            wav = os.path.join(dossier, "md_" + nom + ".wav")
            # meme niveau pour toutes les pistes
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", src, "-af",
                            MUSIQUE_FILTRE + ",aformat=sample_rates=48000:channel_layouts=stereo",
                            wav], check=True)
            long = bot.duree_media(wav)
            if long and long > 3 * fondu:
                pistes.append((wav, long))
        except Exception as e:
            print(f"⚠️  Musique {nom} indisponible : {e}")
    if not pistes:
        print("⚠️  Aucune musique « pour dormir » : voix et pluie seules")
        return None
    if len(pistes) == 1:
        pistes = pistes * 2
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-nostdin"]
    for w, _ in pistes + [pistes[0]]:
        cmd += ["-i", w]
    n = len(pistes)
    fc = f"[0:a]atrim={fondu}:{pistes[0][1]:.3f},asetpts=PTS-STARTPTS[s0];"
    for k in range(1, n):
        fc += f"[{k}:a]anull[s{k}];"
    fc += f"[{n}:a]atrim=0:{fondu},asetpts=PTS-STARTPTS[s{n}];"
    prec = "[s0]"
    for k in range(1, n + 1):
        fc += f"{prec}[s{k}]acrossfade=d={fondu}:c1=tri:c2=tri[x{k}];"
        prec = f"[x{k}]"
    sortie = os.path.join(dossier, "musique_dormir_cycle.wav")
    subprocess.run(cmd + ["-filter_complex", fc.rstrip(";"), "-map", prec, sortie], check=True)
    print(f"🎵 Musique : {len(pistes)} pistes CC0 en cycle de {bot.duree_media(sortie) / 60:.0f} min")
    return sortie

# Voix HeyGen « LaBible.app Lecteur grave », creee le 30 nov. 2026 et choisie par
# BC pour les videos « pour dormir » (baryton grave, lent, solennel ; creee a partir
# d'une description, elle n'imite personne). API payante, au caractere : la cle
# HEYGEN_API_KEY est posee par BC dans les secrets du depot.
HEYGEN_VOIX = "730fedfb2c2344c5a29c303fc87eb70a"
HEYGEN_URL = "https://api.heygen.com/v3/models/audio/tts"
HEYGEN_ACTIF = False
HEYGEN_VITESSE = 0.85      # lent pour dormir ; les Shorts « Lire et comprendre » prennent 0.95
PARALLELE = 6


def synthese_heygen(texte, base):
    """Meme contrat que pm.synthese : texte -> np.float32 mono a pm.SR."""
    import requests
    import time
    mp3 = base + ".heygen.mp3"
    if not os.path.exists(mp3):
        corps = {"voice_id": HEYGEN_VOIX, "text": texte, "language": "fr", "speed": HEYGEN_VITESSE,
                 "expressiveness_boost": 0.4, "output_format": {"encoding": "mp3"}}
        derniere = None
        for essai in range(10):
            attente = 5 * (essai + 1)
            try:
                r = requests.post(HEYGEN_URL, json=corps, timeout=120,
                                  headers={"X-Api-Key": os.environ["HEYGEN_API_KEY"]})
                if r.status_code == 200:
                    j = r.json()
                    url = (j.get("data") or j)["audio_url"]
                    open(mp3, "wb").write(requests.get(url, timeout=120).content)
                    break
                derniere = f"HTTP {r.status_code} : {r.text[:200]}"
                if r.status_code in (400, 401, 402, 403):
                    break
                if r.status_code == 429:          # trop d'appels : on ralentit
                    try:
                        attente = max(float(r.headers.get("Retry-After", 0)), 15 * (essai + 1))
                    except ValueError:
                        attente = 15 * (essai + 1)
            except Exception as e:
                derniere = f"{type(e).__name__} : {e}"
            time.sleep(min(attente, 120))
        if not os.path.exists(mp3):
            raise RuntimeError(f"HeyGen : {derniere}")
    brut = subprocess.run(["ffmpeg", "-loglevel", "error", "-nostdin", "-i", mp3, "-f", "s16le",
                           "-ac", "1", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(brut, dtype=np.int16).astype(np.float32) / 32768.0


def activer_voix(comp, dossier):
    """Pour une lecture avec "voix": "heygen" : essai d'une phrase, puis toute la
    lecture avec cette voix. Si l'essai echoue (pas de cle, plus de credits), toute
    la lecture garde la voix habituelle : jamais deux voix dans une meme video."""
    # BC, 16 dec. 2026 : « fazemos todas as vozes com o heygen » ; HeyGen par
    # defaut, "voix": "henri" dans l'entree pour garder l'ancienne voix.
    if comp.get("voix") == "henri" or not os.environ.get("HEYGEN_API_KEY"):
        pm.MOTEUR = "edge"
        print("⚠️  Voix habituelle (Henri)")
        return
    try:
        synthese_heygen("L'Éternel est mon berger.", os.path.join(dossier, "essai_voix"))
    except Exception as e:
        pm.MOTEUR = "edge"                       # repli : Henri pour toute la lecture
        signaler_echec("Voix HeyGen", f"{e} : voix habituelle pour cette lecture")
        return
    global HEYGEN_ACTIF, PARALLELE
    pm.synthese = synthese_heygen
    HEYGEN_ACTIF = True
    PARALLELE = 2          # 30 nov. 2026 : 6 appels en parallele -> HTTP 429
    print("🎙️  Voix : LaBible.app Lecteur grave (HeyGen)")

def lecture_posee(texte, base):
    """Lecture lente et posee (series « pour dormir », BC 27 nov. 2026 : « a leitura
    deve ser mais lenta e cuidada ») : chaque phrase est lue a part, avec un silence
    apres ; ; : . ! ? (les virgules restent dans le souffle de la phrase)."""
    morceaux = [m.strip() for m in re.findall(r"[^.;:!?]+[.;:!?»]*", texte) if m.strip()]
    if len(morceaux) <= 1 or HEYGEN_ACTIF:     # la voix HeyGen pose elle-meme ses pauses
        return pm.synthese(texte, base)
    sons = []
    for i, m in enumerate(morceaux):
        sons.append(pm.synthese(m, f"{base}_{i}"))
        if i < len(morceaux) - 1:
            sons.append(np.zeros(int(SR * (0.75 if m.rstrip("»").endswith((".", "!", "?")) else 0.55)),
                                 dtype=np.float32))
    return np.concatenate(sons)


# Sous-titres exacts (BC, 5 dec. 2026 : « avança ») : le texte lu, tel qu'il
# s'affiche (LSG, clean_text), au lieu des sous-titres automatiques de YouTube.
# Un verset long est coupe en morceaux d'environ 84 signes, chacun avec une
# part du temps de lecture proportionnelle a sa longueur.
def _srt_t(x):
    ms = int(round(x * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s_, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s_:02d},{ms:03d}"


def _morceaux(texte, maxi=84):
    mots, out, cur = texte.split(), [], ""
    for w in mots:
        if cur and len(cur) + 1 + len(w) > maxi:
            out.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        out.append(cur)
    return out


def ecrire_srt(cues, chemin):
    n, lignes = 0, []
    for d0, d1, texte in cues:
        parts = _morceaux(texte)
        total = sum(len(p) for p in parts) or 1
        t = d0
        for p in parts:
            fin = t + (d1 - d0) * len(p) / total
            n += 1
            lignes += [str(n), f"{_srt_t(t)} --> {_srt_t(fin)}", p, ""]
            t = fin
    with open(chemin, "w", encoding="utf-8") as f:
        f.write("\n".join(lignes))
    return chemin


def fabriquer(comp):
    global FOND, NATURE, VOILE, ZONE
    ZONE = comp.get("zone_texte")
    FOND = fond()
    VOILE = int(comp.get("voile", 150))
    dossier = "compilation_tmp"
    shutil.rmtree(dossier, ignore_errors=True)
    os.makedirs(dossier)
    NATURE = None
    if comp.get("nature"):
        try:
            noms = comp["nature"] if isinstance(comp["nature"], list) else [comp["nature"]]
            NATURE = cycle_nature(noms, dossier)
            print(f"🌿 Fond de nature : {', '.join(noms)}")
        except Exception as e:
            print(f"⚠️  Fond de nature indisponible ({str(e)[:120]}) : fond habituel")
    EXT = ".png" if NATURE else ".jpg"
    # Reglages de lecture propres a une compilation (« pour dormir ») : debit
    # plus lent (prosodie native de la voix, pas d'etirement du son) et silences
    # plus longs. Les autres lectures longues gardent les reglages habituels.
    pm.DEBIT_VOIX = comp.get("debit", "-8%")
    avant, apres = comp.get("avant", AVANT), comp.get("apres", APRES)
    activer_voix(comp, dossier)
    lire = lecture_posee if comp.get("lecture_posee") else pm.synthese
    segs = segments(comp)
    if LIMITE:
        reste, court = LIMITE, []
        for t, items in segs:
            if reste <= 0:
                break
            court.append((t, items[:reste])); reste -= len(items[:reste])
        segs = court
    n_total = sum(len(i) for _, i in segs)
    print(f"📖 {comp['titre']} : {len(segs)} passage(s), {n_total} versets")

    plans, pistes, chapitres = [], [], []    # plans : (image, duree)
    t = 0.0
    k = 0

    sous_titres = []                         # (debut, fin, texte) : sous-titres exacts (LSG)

    def ajouter(img, audio, avant, apres, minimum=0.0, texte=None):
        nonlocal t
        d = max(minimum, avant + (len(audio) / SR if audio is not None else 0) + apres)
        if audio is not None:
            pistes.append((t + avant, audio))
            if texte:
                sous_titres.append((t + avant, t + avant + len(audio) / SR, texte))
        plans.append((img, d))
        t += d

    # titre (sans voix : la musique s'installe). Les videos « pour dormir »
    # commencent sans attendre (BC, 28 nov. 2026 : deux tiers des spectateurs
    # partaient dans la premiere minute) : pluie et voix des la premiere seconde.
    sans_attente = bool(comp.get("pluie"))
    if not sans_attente:
        chapitres.append((0, comp["titre"]))   # sinon le 1er passage ouvre les chapitres a 0:00
        img = os.path.join(dossier, "titre" + EXT)
        image_titre(comp, img)
        ajouter(img, None, 0, 0, TITRE_DUREE_MIN)

    # 1) toutes les voix d'abord, en parallele : une lecture de plusieurs heures
    #    compte des milliers de syntheses (27 nov. 2026, series « pour dormir »)
    from concurrent.futures import ThreadPoolExecutor
    travaux, kk = [], k
    for titre_seg, items in segs:
        if titre_seg:
            kk += 1
            travaux.append((pm.synthese, f"{titre_seg}.", os.path.join(dossier, f"a{kk:04d}")))
        for ref, texte in items:
            kk += 1
            propre = clean_text(strip_rubric(texte)).rstrip(".")
            travaux.append((lire, pm.texte_a_lire(propre), os.path.join(dossier, f"a{kk:04d}")))
    fait = [0]

    def un(job):
        f, txt, base = job
        # entiers 16 bits : quatre fois moins de memoire pour une nuit de lecture
        r = (np.clip(f(txt, base), -1, 1) * 32767).astype(np.int16)
        fait[0] += 1
        if fait[0] % 50 == 0:
            print(f"  🎙️  {fait[0]}/{len(travaux)}")
        return r
    with ThreadPoolExecutor(max_workers=PARALLELE) as ex:
        voix_lues = list(ex.map(un, travaux))
    # "repeter" : la meme lecture plusieurs fois de suite (toute la nuit) ; les
    # voix ne sont faites qu'une fois. Un seul chapitre par reprise.
    fois = max(1, int(comp.get("repeter", 1)))
    voix_lues = voix_lues * fois
    voix_lues.reverse()

    # 2) images et minutage, dans l'ordre
    for rang, (titre_seg, items) in enumerate(segs * fois):
        reprise = rang // len(segs)
        if reprise and rang % len(segs) == 0:
            chapitres.append((t, f"{reprise + 1}e lecture"))
        if titre_seg:
            if not reprise:
                chapitres.append((t, titre_seg))
            img = os.path.join(dossier, f"s{k:04d}{EXT}"); k += 1
            image_segment(comp["titre"], titre_seg, img)
            ajouter(img, voix_lues.pop(), 0.8, 1.6, texte=f"{titre_seg}.")
        for ref, texte in items:
            propre = clean_text(strip_rubric(texte)).rstrip(".")
            img = os.path.join(dossier, f"v{k:04d}{EXT}"); k += 1
            image_verset(comp["titre"], ref, propre, img)
            ajouter(img, voix_lues.pop(), avant, apres, texte=propre + ".")
    print()
    img = os.path.join(dossier, "fin" + EXT)
    image_fin(img)
    ajouter(img, None, 0, 0, FIN_DUREE)
    total = t
    minutes = max(1, round(total / 60))
    image_titre(comp, os.path.join(dossier, "titre" + EXT), minutes)   # avec la duree

    # voix
    voix = np.zeros(int(total * SR) + SR, dtype=np.int16)
    for t0, a in pistes:
        i0 = int(t0 * SR)
        voix[i0:i0 + len(a)] += a
    voix = voix[:int(total * SR)]
    wav = os.path.join(dossier, "voix.wav")
    with wave.open(wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        for i0 in range(0, len(voix), SR * 600):
            w.writeframes(voix[i0:i0 + SR * 600].tobytes())
    del voix

    # images -> video (concat : chaque image tient sa duree)
    liste = os.path.join(dossier, "images.txt")
    with open(liste, "w") as f:
        for img, d in plans:
            f.write(f"file '{os.path.abspath(img)}'\nduration {d:.3f}\n")
        f.write(f"file '{os.path.abspath(plans[-1][0])}'\n")
    # "sans_musique" (BC, 30 dec. 2026 : le bois qui crepite, sans musique)
    musique = (None if comp.get("sans_musique") else
               musique_dormir(dossier) if comp.get("pluie") else musique_longue(total, dossier))
    musique_boucle = bool(comp.get("pluie") and musique)
    sortie = f"compilation_{comp['id']}.mp4"
    tmp = sortie + ".tmp.mp4"
    # Avec un fond de nature, la boucle video passe en entree 0 et les images
    # (transparentes) se posent dessus ; les entrees audio decalent d'un rang.
    o = 1 if NATURE else 0
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-nostdin"]
    if NATURE:
        cmd += ["-stream_loop", "-1", "-i", NATURE]
    cmd += ["-f", "concat", "-safe", "0", "-i", liste, "-i", wav]
    if musique:
        cmd += (["-stream_loop", "-1"] if musique_boucle else []) + ["-i", musique]
        fc = (f"[{1 + o}:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[v][sc];"
              f"[{2 + o}:a]volume={comp.get('volume_musique', 0.14)},afade=t=in:d=3,afade=t=out:st={max(0, total - 6):.2f}:d=6[m0];"
              f"[m0][sc]sidechaincompress={pm.DUCKING}[m];"
              f"[v][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[a]")
    else:
        fc = f"[{1 + o}:a]aformat=sample_rates=48000:channel_layouts=stereo,loudnorm=I=-16:TP=-1.5:LRA=11[a]"
    pluie = ((feu_et_pluie(dossier) if comp.get("feu") == "pluie" else
              feu_enregistre(dossier) if comp.get("feu") else pluie_enregistree(dossier))
             if comp.get("pluie") else None)
    if comp.get("pluie"):
        fc = fc.replace("loudnorm=I=-16:TP=-1.5:LRA=11[a]", "loudnorm=I=-16:TP=-1.5:LRA=11[a0]")
        if pluie:
            # vraie pluie en boucle, assez presente pour s'entendre, sous la voix
            cmd += ["-stream_loop", "-1", "-i", pluie]
            ip = (3 if musique else 2) + o
            # BC, 28 nov. 2026 : « chuva mais ligeira » : plus bas, aigus adoucis,
            # entree progressive sur 8 s (la voix, elle, commence tout de suite)
            fc += (f";[{ip}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                   f"{comp.get('filtre_son') or (FEU_FILTRE if comp.get('feu') else PLUIE_FILTRE)},"
                   f"afade=t=in:d=8,afade=t=out:st={max(0, total - 6):.2f}:d=6[pl];"
                   f"[a0][pl]amix=inputs=2:duration=first:normalize=0[a]")
        else:
            # repli : pluie generee (bruit rose filtre + grondement brun)
            fc += (f";anoisesrc=c=pink:a=0.5:d={total + 1:.1f},highpass=f=500,lowpass=f=7000,volume=0.45[rp];"
                   f"anoisesrc=c=brown:a=0.5:d={total + 1:.1f},lowpass=f=700,volume=0.7[rb];"
                   f"[rp][rb]amix=inputs=2:normalize=0,aformat=sample_rates=48000:channel_layouts=stereo,"
                   f"volume=0.09,afade=t=in:d=4,afade=t=out:st={max(0, total - 6):.2f}:d=6[pl];"
                   f"[a0][pl]amix=inputs=2:duration=first:normalize=0[a]")
    if comp.get("ambiance") and not comp.get("pluie"):
        sons = ambiances(comp["ambiance"], dossier)
        if sons:
            fin = fc.rfind("[a]")
            fc = fc[:fin] + "[a0]" + fc[fin + 3:]
            labels = []
            for k, (f, filtre) in enumerate(sons):
                idx = cmd.count("-i")
                cmd += ["-stream_loop", "-1", "-i", f]
                fc += (f";[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,{filtre},"
                       f"afade=t=in:d=4,afade=t=out:st={max(0, total - 6):.2f}:d=6[amb{k}]")
                labels.append(f"[amb{k}]")
            fc += f";[a0]{''.join(labels)}amix=inputs={len(labels) + 1}:duration=first:normalize=0[a]"
    if NATURE:
        # au-dela de 3 h : 1280x720, pour un fichier et un rendu raisonnables
        # Le texte est mis a l'echelle et converti UNE fois par image, avant fps
        # (31 dec. 2026 : 4 fois plus rapide, meme rendu ; 7 h tiennent dans un job).
        ech = "scale=1280:720," if total > 3 * 3600 else ""
        fc += (f";[0:v]{ech}fps=24[fond];[1:v]{ech}format=yuva420p,fps=24[cal];"
               "[fond][cal]overlay=format=yuv420[vid]")
        cmd += ["-filter_complex", fc, "-map", "[vid]", "-map", "[a]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-maxrate", "3500k", "-bufsize", "7000k"]
    else:
        cmd += ["-filter_complex", fc, "-map", "0:v", "-map", "[a]",
                "-vf", "fps=24,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
                "-crf", "22"]
    cmd += ["-c:a", "aac", "-b:a", "160k", "-t", f"{total:.2f}", "-movflags", "+faststart", tmp]
    subprocess.run(cmd, check=True)
    os.replace(tmp, sortie)
    ecrire_srt(sous_titres, f"compilation_{comp['id']}.srt")
    vignette = f"compilation_{comp['id']}.jpg"
    miniature(comp, minutes, vignette)
    print(f"✅ Vidéo : {sortie} ({hms(total)})")
    return sortie, vignette, minutes, chapitres


# ─── YouTube ────────────────────────────────────────────────────────────────
def duree_lisible(minutes):
    h, m = divmod(minutes, 60)
    return f"{h} h" + (f" {m:02d}" if m else "") if h else f"{m} min"


def avec_duree(texte, minutes):
    """{duree} seulement a partir d'une heure (BC, 22 nov. 2026 : pas de minutes) ;
    en dessous, la duree et son separateur disparaissent."""
    if minutes >= 60:
        return texte.format(duree=duree_lisible(minutes))
    for motif in (" | {duree}", " · {duree}", "{duree}"):
        texte = texte.replace(motif, "")
    return texte.strip()


def titre_video(comp, minutes):
    """Sans la duree (BC, 22 nov. 2026 : le YouTube l'affiche deja sur la miniature).
    Seule une lecture d'une heure ou plus la porte, car c'est elle qu'on cherche.
    Une compilation peut imposer son titre (« titre_youtube », avec {duree}) :
    series « pour dormir », titre approuve par BC le 27 nov. 2026."""
    if comp.get("titre_youtube"):
        return avec_duree(comp["titre_youtube"], minutes)[:100]
    if minutes >= 60:
        h, m = divmod(minutes, 60)
        duree = f"{h} h" + (f" {m:02d}" if m else "")
        return f"{comp['titre']} | {duree} | Bible Louis Segond 1910"[:100]
    return f"{comp['titre']} | Bible Louis Segond 1910"[:100]


def poser_miniature(yt, vid, vignette, essais=3):
    """Reessayee : une video encore en traitement refuse parfois sa miniature (403)."""
    import time
    from googleapiclient.http import MediaFileUpload
    for n in range(essais):
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(vignette, mimetype="image/jpeg")).execute()
            print("✅ Miniature")
            return True
        except Exception as e:
            if n == essais - 1:
                print(f"⚠️  Miniature non posée : {str(e)[:200]}")
                return False
            time.sleep(60 * (n + 1))


def remettre_miniatures():
    """compilation = « --vignettes » : refait la miniature des lectures longues deja
    publiees (format actuel, sans la duree). Ne publie rien."""
    global FOND, NATURE
    FOND = fond()
    NATURE = None
    comps = {c["id"]: c for c in load_json(COMPILATIONS)}
    videos = load_json(VIDEOS_FILE) if os.path.exists(VIDEOS_FILE) else {}
    yt = youtube()
    for cle, vid in videos.items():
        item = yt.videos().list(part="contentDetails", id=vid).execute()["items"][0]
        d = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?", item["contentDetails"]["duration"])
        minutes = int(d.group(1) or 0) * 60 + int(d.group(2) or 0)
        chemin = f"miniature_{cle}.jpg"
        miniature(comps[cle], minutes, chemin)
        if poser_miniature(yt, vid, chemin):
            print(f"🖼️  {cle}")


def remettre_metadonnees(cle, seulement_duree=False):
    """compilation = « --metadonnees <id> » : titre, description, mots-cles et
    miniature actuels pour une lecture deja publiee. Les chapitres de l'ancienne
    description sont gardes. Ne republie pas la video.
    « --duree <id> » (BC, 29 dec. 2026, video raccourcie dans Studio) : titre et
    miniature seulement ; description et mots-cles restent tels quels."""
    global FOND, NATURE
    FOND = fond()
    comp = next(c for c in load_json(COMPILATIONS) if c["id"] == cle)
    vid = load_json(VIDEOS_FILE)[cle]
    yt = youtube()
    item = yt.videos().list(part="snippet,contentDetails", id=vid).execute()["items"][0]
    sn = item["snippet"]
    d = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?", item["contentDetails"]["duration"])
    minutes = int(d.group(1) or 0) * 60 + int(d.group(2) or 0)
    chapitres = []
    for l in sn.get("description", "").splitlines():
        m = re.match(r"^(?:(\d+):)?(\d+):(\d\d) (.+)$", l.strip())
        if m:
            t = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            chapitres.append((t, m.group(4)))
    corps = {"id": vid, "snippet": {"title": titre_video(comp, minutes),
                                    "description": description(comp, chapitres, liens="À écouter ensuite" in sn.get("description", "")),
                                    "categoryId": sn["categoryId"], "tags": tags_video(comp),
                                    "defaultLanguage": "fr", "defaultAudioLanguage": "fr"}}
    if seulement_duree:
        corps["snippet"]["description"] = sn.get("description", "")
        corps["snippet"]["tags"] = sn.get("tags", [])
    yt.videos().update(part="snippet", body=corps).execute()
    print(f"✅ {cle} : {sn['title']} -> {corps['snippet']['title']} ({len(chapitres)} chapitres)")
    if comp.get("nature"):
        dossier = "travail_metadonnees"
        os.makedirs(dossier, exist_ok=True)
        noms = comp["nature"] if isinstance(comp["nature"], list) else [comp["nature"]]
        NATURE = boucle_nature(noms[0], dossier)
    else:
        NATURE = None
    chemin = f"miniature_{cle}.jpg"
    miniature(comp, minutes, chemin)
    if poser_miniature(yt, vid, chemin):
        print(f"🖼️  miniature {cle}")
    os.makedirs("echantillons", exist_ok=True)       # pour relire la miniature
    shutil.copy(chemin, "echantillons/")


def retitrer():
    """compilation = « --titres » : remet au format actuel le titre des lectures
    longues deja publiees (videos_compilations.json). Ne publie rien."""
    comps = {c["id"]: c for c in load_json(COMPILATIONS)}
    videos = load_json(VIDEOS_FILE) if os.path.exists(VIDEOS_FILE) else {}
    yt = youtube()
    for cle, vid in videos.items():
        item = yt.videos().list(part="snippet,contentDetails", id=vid).execute()["items"][0]
        sn = item["snippet"]
        d = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?", item["contentDetails"]["duration"])
        minutes = int(d.group(1) or 0) * 60 + int(d.group(2) or 0)
        nouveau = titre_video(comps[cle], minutes)
        if sn["title"] == nouveau:
            print(f"= {cle} : {nouveau}")
            continue
        corps = {"id": vid, "snippet": {"title": nouveau, "description": sn.get("description", ""),
                                        "categoryId": sn["categoryId"], "tags": sn.get("tags", []),
                                        "defaultLanguage": sn.get("defaultLanguage", "fr"),
                                        "defaultAudioLanguage": sn.get("defaultAudioLanguage", "fr")}}
        yt.videos().update(part="snippet", body=corps).execute()
        print(f"✅ {cle} : {sn['title']} -> {nouveau}")


def texte_reference(ref):
    """« Matthieu 13:3 » -> texte LSG 1910 (clean_text), lu dans le fichier de la Bible."""
    m = re.match(r"^(.+?) (\d+):(\d+)$", ref)
    livre = bot.BOOK_NAME_MAP.get(m.group(1), m.group(1))
    for x in load_json("bible/lsg1910.json")["verses"]:
        if x["book_name"] == livre and x["chapter"] == int(m.group(2)) and x["verse"] == int(m.group(3)):
            return clean_text(strip_rubric(x["text"]))
    raise ValueError(f"{ref} introuvable")


def verset_psaume(ch, v):
    for x in load_json("bible/lsg1910.json")["verses"]:
        if x["book_name"].startswith("Psaume") and x["chapter"] == ch and x["verse"] == v:
            return clean_text(x["text"])
    raise ValueError(f"Psaumes {ch}:{v} introuvable")


# Videos « pour dormir » (BC, 30 nov. 2026) : description et mots-cles tournes vers
# ce que les gens cherchent (dormir, sommeil, pluie, psaume 91...). Texte approuve.
def hashtags_dormir(comp):
    if comp.get("hashtags"):          # histoires de la Bible (BC, 12 dec. 2026)
        return comp["hashtags"]
    if "psaume" in comp["id"]:
        return "#Psaumes #Dormir #Bible #Sommeil #PsaumesPourDormir #LouisSegond #LaBibleApp"
    if "proverbe" in comp["id"]:
        return "#Proverbes #Dormir #Bible #Sommeil #BiblePourDormir #LouisSegond #LaBibleApp"
    return "#Bible #Dormir #Sommeil #VersetsBibliques #BiblePourDormir #LouisSegond #LaBibleApp"
TAGS_DORMIR = ["bible pour dormir", "dormir avec la Bible", "versets pour dormir", "sommeil", "pluie",
               "bruit de pluie", "Louis Segond", "Bible", "Parole de Dieu", "LSG1910"]


def famille(comp):
    """Groupe de lectures voisines, pour « A ecouter ensuite »."""
    if "psaume" in comp["id"]:
        return "psaumes"
    if "Histoire biblique" in comp.get("titre_youtube", ""):
        return "histoires"
    return "lectures"


def lecture_suivante(comp):
    """(titre, videoId) d'une autre lecture « pour dormir » deja publiee : la plus
    recente de la meme famille, sinon la plus recente. « suite » dans la compilation
    impose un choix. None s'il n'y en a pas."""
    videos = load_json(VIDEOS_FILE) if os.path.exists(VIDEOS_FILE) else {}
    comps = {c["id"]: c for c in load_json(COMPILATIONS)}
    dispo = [k for k in videos if k in comps and k != comp["id"] and comps[k].get("pluie")]
    if not dispo:
        return None
    voisines = [k for k in dispo if famille(comps[k]) == famille(comp)]
    cle = comp["suite"] if comp.get("suite") in dispo else (voisines or dispo)[-1]
    return comps[cle]["titre"], videos[cle]


def liens_dormir(comp):
    """Liens entre les videos « pour dormir » (BC, 29 dec. 2026) : la lecture suivante,
    ouverte dans la playlist pour que l'ecoute continue seule. YouTube seulement,
    videos nouvelles seulement."""
    progress = load_json(PROGRESS_FILE) if os.path.exists(PROGRESS_FILE) else {}
    pid, suite = progress.get("playlist_dormir"), lecture_suivante(comp)
    lignes = []
    if suite:
        lignes.append(f"▶️ À écouter ensuite : {suite[0]}\nhttps://youtu.be/{suite[1]}"
                      + (f"?list={pid}" if pid else ""))
    if pid:
        lignes.append(f"🌙 Toutes les lectures pour dormir :\nhttps://www.youtube.com/playlist?list={pid}")
    return lignes


def description(comp, chapitres, liens=False):
    if comp.get("pluie"):
        intro = comp.get("description_intro") or comp["titre"]
        son = ("🔥", "au coin du feu, au son d'un feu de bois") if comp.get("feu") else \
              ("🌧️", "au son d'une pluie douce, sur des paysages de nature")
        if comp.get("feu") and "au coin du feu" in intro:      # deja dit dans l'intro
            son = (son[0], "au son d'un feu de bois")
        lignes = [f"Endormez-vous avec la Parole de Dieu {son[0]}",
                  # intro deja complete (phrase finie) : ne pas redire la pluie ou le feu
                  intro if intro.rstrip().endswith((".", "!", "?")) else f"{intro}, {son[1]}.", "",
                  f"« {verset_psaume(4, 8)} » Psaumes 4:8", ""]
    elif comp.get("description_intro"):
        lignes = [comp["description_intro"], ""]
        if comp.get("description_verset"):
            ref = comp["description_verset"]
            lignes += [f"« {texte_reference(ref)} » {ref}", ""]
    else:
        lignes = [f"{comp['titre']}. {comp['sous_titre']}.",
                  "Le texte de la Bible Louis Segond 1910, lu verset après verset.", ""]
    if chapitres and chapitres[0][0] > 0:          # YouTube exige un chapitre a 0:00
        chapitres = [(0, comp["titre"])] + list(chapitres)
    if len(chapitres) >= 3:
        lignes += [f"{hms(t)} {nom}" for t, nom in chapitres] + [""]
    suite = liens_dormir(comp) if liens and comp.get("pluie") else []
    lignes += suite + [""] if suite else []
    lignes += [f"📖 Lire la Bible : {APP_URL}"]
    lignes += ([] if suite else [f"🎧 Toutes les lectures : la playlist « {PLAYLIST} »"]) + ["",
               hashtags_dormir(comp) if comp.get("pluie") else comp.get("hashtags", HASHTAGS)]
    return "\n".join(lignes)[:4900]


def tags_video(comp):
    if comp.get("pluie"):
        propres = (["psaumes pour dormir", "psaume 91", "psaume 23"] if "psaume" in comp["id"]
                   else ["proverbes pour dormir", "proverbes"] if "proverbe" in comp["id"] else [])
        # histoires de la Bible (BC, 12 dec. 2026) : les mots que l'on cherche (« histoire de Joseph »)
        propres = comp.get("tags", []) + ["histoires de la Bible"] + propres if comp.get("tags") else propres
        base = TAGS_DORMIR
        if comp.get("feu"):
            base = [t for t in TAGS_DORMIR if "pluie" not in t] + ["feu de cheminée", "feu de bois", "au coin du feu"]
        return propres + base + [comp["titre"]]
    if comp.get("tags"):
        return comp["tags"] + ["Bible", "Louis Segond", "LSG1910", "Parole de Dieu"]
    return ["Bible", "Bible audio", "lecture de la Bible", "Louis Segond", "LSG1910",
            "Parole de Dieu", comp["titre"]]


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


def playlist(yt, progress, titre=PLAYLIST, desc=PLAYLIST_DESC, cle="playlist"):
    if progress.get(cle):
        return progress[cle]
    req = yt.playlists().list(part="snippet", mine=True, maxResults=50)
    while req is not None:
        rep = req.execute()
        for p in rep.get("items", []):
            if p["snippet"]["title"] == titre:
                progress[cle] = p["id"]
                return p["id"]
        req = yt.playlists().list_next(req, rep)
    pid = yt.playlists().insert(part="snippet,status", body={
        "snippet": {"title": titre, "description": desc, "defaultLanguage": "fr"},
        "status": {"privacyStatus": "public"}}).execute()["id"]
    print(f"✅ Playlist créée : {titre}")
    progress[cle] = pid
    return pid


def playlist_dormir(yt, progress):
    return playlist(yt, progress, PLAYLIST_DORMIR, PLAYLIST_DORMIR_DESC, "playlist_dormir")


# Playlists propres a une serie, en plus de la generale : (titre, description, cle)
PLAYLIST_FEU = "🔥 Au coin du feu avec la Parole de Dieu"
PLAYLIST_FEU_DESC = ("La Bible Louis Segond 1910 lue au coin du feu : les Psaumes et la Parole de Dieu, "
                     "avec le bois qui crépite.\n\n📖 Lire la Bible : https://labible.app")
CIBLES = {"feu": (PLAYLIST_FEU, PLAYLIST_FEU_DESC, "playlist_feu"),
          "dormir": (PLAYLIST_DORMIR, PLAYLIST_DORMIR_DESC, "playlist_dormir"),
          "prieres": (PLAYLIST_PRIERES, PLAYLIST_PRIERES_DESC, "playlist_prieres")}


def cible_serie(comp):
    """« dormir » (videos avec pluie), « prieres » (comp["prieres"]) ou None."""
    if comp.get("pluie"):
        return "dormir"
    if comp.get("prieres"):
        return "prieres"
    return None


def ajouter_playlist(yt, vid, progress, essais=4, dormir=False, cible=None):
    """Une playlist tout juste creee repond parfois 409 « The operation was aborted »
    (22 nov. 2026, premiere lecture longue) : on reessaie apres une pause."""
    import time
    if dormir:
        cible = "dormir"
    titre = CIBLES[cible][0] if cible else PLAYLIST
    for n in range(essais):
        try:
            pid = playlist(yt, progress, *CIBLES[cible]) if cible else playlist(yt, progress)
            yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": pid,
                "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
            print(f"✅ Ajoutée à « {titre} »")
            return True
        except Exception as e:
            if n == essais - 1:
                print(f"⚠️  Playlist non mise à jour : {str(e)[:200]}")
                return False
            time.sleep(10 * (n + 1))


def contenu_playlist(yt, pid):
    """Videos deja dans la playlist. Une playlist toute neuve repond 404 quelques
    instants (constate le 4 dec. 2026) : elle est vide, on continue."""
    deja, req = set(), yt.playlistItems().list(part="contentDetails", playlistId=pid, maxResults=50)
    while req is not None:
        try:
            rep_ = req.execute()
        except Exception as e:
            if "playlistNotFound" in str(e):
                return deja
            raise
        deja |= {i["contentDetails"]["videoId"] for i in rep_.get("items", [])}
        req = yt.playlistItems().list_next(req, rep_)
    return deja


def rattraper_playlist():
    """compilation = « --playlist » : remet dans les playlists les lectures longues
    deja publiees qui n'y sont pas (videos_compilations.json) : la playlist generale
    pour toutes, « pour dormir » pour celles avec pluie. Ne publie rien."""
    progress = load_json(PROGRESS_FILE) if os.path.exists(PROGRESS_FILE) else {}
    videos = load_json(VIDEOS_FILE) if os.path.exists(VIDEOS_FILE) else {}
    comps = {c["id"]: c for c in load_json(COMPILATIONS)}
    yt = youtube()
    deja = contenu_playlist(yt, playlist(yt, progress))
    deja_serie = {}
    for cle, vid in videos.items():
        if vid in deja:
            print(f"= {cle} déjà dans la playlist")
        else:
            ajouter_playlist(yt, vid, progress)
        cible = cible_serie(comps.get(cle, {}))
        if cible:
            if cible not in deja_serie:
                deja_serie[cible] = contenu_playlist(yt, playlist(yt, progress, *CIBLES[cible]))
            if vid in deja_serie[cible]:
                print(f"= {cle} déjà dans « {CIBLES[cible][0]} »")
            else:
                ajouter_playlist(yt, vid, progress, cible=cible)
    save_json(PROGRESS_FILE, progress)


def upload(video, vignette, comp, minutes, chapitres, progress):
    from googleapiclient.http import MediaFileUpload
    import yt_commentaire
    yt = youtube()
    body = {"snippet": {"title": titre_video(comp, minutes), "description": description(comp, chapitres, liens=True),
                        "tags": tags_video(comp),
                        "categoryId": "22", "defaultLanguage": "fr", "defaultAudioLanguage": "fr"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
    vid = yt.videos().insert(part="snippet,status", body=__import__("youtube_garde").hashtags_youtube(body),
                             media_body=MediaFileUpload(video, mimetype="video/mp4", resumable=True,
                                                        chunksize=50 * 1024 * 1024)).execute()["id"]
    print(f"✅ YouTube : https://youtube.com/watch?v={vid}")
    poser_miniature(yt, vid, vignette)
    srt = f"compilation_{comp['id']}.srt"
    if os.path.exists(srt):
        try:
            yt.captions().insert(
                part="snippet",
                body={"snippet": {"videoId": vid, "language": "fr", "name": "Français", "isDraft": False}},
                media_body=MediaFileUpload(srt, mimetype="application/octet-stream"),
            ).execute()
            print("✅ Sous-titres envoyés")
        except Exception as e:
            print(f"⚠️  Sous-titres non envoyés : {str(e)[:160]}")
    ajouter_playlist(yt, vid, progress)
    if cible_serie(comp):
        ajouter_playlist(yt, vid, progress, cible=cible_serie(comp))
    if comp.get("feu"):
        ajouter_playlist(yt, vid, progress, cible="feu")
    yt_commentaire.commenter(yt, vid, APP_URL, titre=comp["titre"], audio=True)
    return vid


# ─── Facebook : lien vers chaque lecture longue (BC, 27 nov. 2026 : « coloca
# sempre o link »). Les videos « pour dormir » tournent sur trois textes
# approuves par BC le 27 nov. 2026 ; le verset est lu dans la Bible et passe
# par clean_text (Éternel accentue). Les autres : titre et lien.
TEXTES_DORMIR = [
    ("Ce soir, endormez-vous dans la paix de Dieu 🌧️", 4, 8,
     "Fermez les yeux. Laissez la Parole veiller sur votre nuit."),
    ("Le sommeil ne vient pas ? Écoutez la Parole 🌧️", 121, 4,
     "Pendant que vous dormez, Il veille."),
    ("Déposez la journée. Reposez-vous dans la Parole 🌧️", 23, 2,
     "Les Psaumes, au son de la pluie, pour toute la nuit."),
]


def message_facebook(comp, lien, progress):
    if comp.get("pluie") or "dormir" in comp["id"]:
        i = progress.get("fb_dormir", 0)
        # le 3e texte parle des Psaumes : les autres livres ne prennent que les deux premiers
        textes = TEXTES_DORMIR if "psaume" in comp["id"] else TEXTES_DORMIR[:2]
        accroche, ch, v, fin = textes[i % len(textes)]
        progress["fb_dormir"] = i + 1
        return f"{accroche}\n\n« {verset_psaume(ch, v)} » Psaumes {ch}:{v}\n\n{fin}\n▶️ {lien}"
    return f"{comp['titre']} 📖\n\n▶️ {lien}"


def lien_facebook(comp, vid, progress):
    lien = f"https://youtu.be/{vid}"
    try:
        bot.post_lien_facebook(message_facebook(comp, lien, progress), lien)
    except Exception as e:
        signaler_echec("Facebook lien (compilation)", f"{type(e).__name__} : {e}")


# ─────────────────────────────────────────────────────────────────────────────
def envoyer_dailymotion(video, vignette, comp, minutes, chapitres):
    """Copie sur Dailymotion (essai d'un mois, BC 21 dec. 2026), apres YouTube."""
    import dailymotion
    if not dailymotion.actif():
        return
    nom = CIBLES[cible_serie(comp)][0] if cible_serie(comp) else PLAYLIST
    publier("Dailymotion compilation", dailymotion.envoyer, video, titre_video(comp, minutes),
            description(comp, chapitres), tags_video(comp), nom, vignette)


def attendre_heure():
    """ATTENDRE=19:30 : les longues lectures (3 h de rendu) partent dans l'apres-midi
    et ne sont publiees qu'a cette heure de Paris. Heure passee : tout de suite."""
    import datetime
    import time
    from zoneinfo import ZoneInfo
    cible = os.environ.get("ATTENDRE", "").strip()
    if not cible:
        return
    la = datetime.datetime.now(ZoneInfo("Europe/Paris"))
    h, m = (int(x) for x in cible.split(":"))
    reste = (la.replace(hour=h, minute=m, second=0, microsecond=0) - la).total_seconds()
    if reste > 0:
        print(f"⏳ Rendu fini, publication à {cible} (dans {reste / 60:.0f} min)", flush=True)
        time.sleep(reste)


def main():
    comps = load_json(COMPILATIONS)
    progress = load_json(PROGRESS_FILE) if os.path.exists(PROGRESS_FILE) else {}
    faites = progress.setdefault("faites", [])
    if len(sys.argv) > 1 and sys.argv[1].strip() == "--vignettes":
        remettre_miniatures()
        return
    if len(sys.argv) > 1 and sys.argv[1].strip() == "--titres":
        retitrer()
        return
    if len(sys.argv) > 1 and sys.argv[1].strip() == "--playlist":
        rattraper_playlist()
        return
    if len(sys.argv) > 1 and sys.argv[1].strip().startswith("--duree "):
        remettre_metadonnees(sys.argv[1].split()[-1], seulement_duree=True)
        return
    if len(sys.argv) > 1 and sys.argv[1].strip().startswith("--metadonnees"):
        remettre_metadonnees(sys.argv[1].split()[-1])
        return
    if len(sys.argv) > 1 and sys.argv[1].strip().startswith("--facebook"):
        # rattrapage : lien Facebook d'une lecture deja publiee (« --facebook <id> »)
        cid = sys.argv[1].split()[-1]
        vid = load_json(VIDEOS_FILE).get(cid)
        comp = next((c for c in comps if c["id"] == cid), None)
        if not (vid and comp):
            sys.exit(f"pas de video publiee pour {cid}")
        lien_facebook(comp, vid, progress)
        save_json(PROGRESS_FILE, progress)
        finaliser("compilation")
        return
    if len(sys.argv) > 1 and sys.argv[1].strip():
        comp = next((c for c in comps if c["id"] == sys.argv[1].strip()), None)
        if not comp:
            sys.exit(f"compilation inconnue : {sys.argv[1]}")
        # lancement par l'horloge (ATTENDRE) : ne jamais republier une lecture deja sortie
        if os.environ.get("ATTENDRE", "").strip() and comp["id"] in faites and not ESSAI:
            print(f"= {comp['id']} déjà publiée : rien à faire.")
            return
    else:
        # "attente": true : lecture preparee mais pas encore approuvee par BC (essai seulement)
        comp = next((c for c in comps if c["id"] not in faites and not c.get("attente")), None)
        if not comp:
            print("🏁 Toutes les compilations ont été publiées : ajouter des entrées à compilations_audio.json.")
            return
    try:
        video, vignette, minutes, chapitres = fabriquer(comp)
    except Exception as e:
        signaler_echec("Compilation (vidéo)", f"{type(e).__name__} : {e}")
        finaliser("compilation")
        sys.exit(1)
    if ESSAI:
        os.makedirs("echantillons", exist_ok=True)
        for f in (video, vignette, f"compilation_{comp['id']}.srt"):
            if os.path.exists(f):
                shutil.copy(f, "echantillons/")
        with open("echantillons/compilation.txt", "w", encoding="utf-8") as f:
            f.write(titre_video(comp, minutes) + "\n\n" + description(comp, chapitres, liens=True))
        print("🧪 ESSAI : rien n'est publié.")
        return
    attendre_heure()
    vid = publier("YouTube compilation", upload, video, vignette, comp, minutes, chapitres, progress)
    if vid:
        faites.append(comp["id"])
        videos = load_json(VIDEOS_FILE) if os.path.exists(VIDEOS_FILE) else {}
        videos[comp["id"]] = vid
        save_json(VIDEOS_FILE, videos)
        lien_facebook(comp, vid, progress)
        save_json(PROGRESS_FILE, progress)
        envoyer_dailymotion(video, vignette, comp, minutes, chapitres)
    finaliser("compilation")


if __name__ == "__main__":
    main()

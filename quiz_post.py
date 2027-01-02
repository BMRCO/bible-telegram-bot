#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
quiz_post.py — Publication quotidienne du quiz biblique (midi, heure de France).

Genere une video verticale courte : un verset incomplet, trois suites
proposees, un temps de reflexion, puis la revelation de la bonne reponse.
Publie sur Telegram, Facebook, Instagram, Threads, Pinterest et YouTube.

La banque de questions est celle de la PWA (data/quiz.json), afin que le
site et les reseaux montrent exactement le meme contenu.

Usage :
    python quiz_post.py                # question suivante (rotation)
    python quiz_post.py psaumes        # force un theme
    python quiz_post.py --annonce      # carte d'annonce (1re publication)
"""

import os
import re
import sys
import json
import math
import random
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont

import requests

import bot
from bot import (
    FONT_SERIF, FONT_SERIF_BOLD, FONT_SANS,
    REEL_PALETTE_BY_CAT,
    send_video, send_photo,
    upload_video_public, upload_to_cloudinary,
    # Alertes de panne : importees de bot.py, pas redefinies ici.
    # bot.py porte aussi socket.setdefaulttimeout(120), applique des
    # l'import — googleapiclient/httplib2 n'a aucun timeout par defaut.
    signaler_echec, publier, finaliser,
)

MUSIC_DIR = "music_meditation"

# Pistes ayant deja fait l'objet d'une revendication Content ID sur la chaine :
# elles restent dans le dossier pour les anciennes videos mais ne sont plus
# utilisees pour les nouvelles publications.
# Liste unique dans musique_revendiquee.py (11 novembre 2026).


def pick_music(seed):
    """Choisit une piste libre de droits, en rotation, en ecartant les pistes
    deja revendiquees. Retourne None si aucune piste n'est disponible."""
    if not os.path.isdir(MUSIC_DIR):
        return None
    tracks = sorted(
        os.path.join(MUSIC_DIR, f) for f in os.listdir(MUSIC_DIR)
        if f.lower().endswith((".mp3", ".m4a", ".ogg", ".wav"))
    )
    from musique_revendiquee import libres
    tracks = libres(tracks)
    if not tracks:
        print("⚠️  Aucune piste disponible — vidéo sans musique.")
        return None
    return tracks[seed % len(tracks)]


QUIZ_FILE = "data/quiz.json"
PROGRESS_FILE = "progress_quiz.json"
APP_URL = "https://labible.app"
QUIZ_URL = f"{APP_URL}/quiz"

W, H = 1080, 1920
FPS = 30
SEC_QUESTION = 18     # lecture du verset + des trois options, sans pression
SEC_COUNT = 8         # compte a rebours : court, il cree la tension
SEC_REVEAL = 8        # revelation de la reponse
TOTAL_SEC = SEC_QUESTION + SEC_COUNT + SEC_REVEAL

# cle du quiz -> cle de categorie du bot (pour reutiliser les palettes)
CAT_MAP = {
    "psaumes": "psaume",
    "promesses": "promise",
    "jesus": "jesus",
    "proverbes": "proverbe",
    "propheties": "prophetie",
    "protection": "protection",
}
# BC, 2 janv. 2027 : « Muda o tipo de questão, tira o completar. » Plus de « suite »
# ni de « debut » : seulement « dans quel livre » et « de quel Psaume ». Le theme
# proverbes n'a que des versets a completer : il sort de la rotation.
ROTATION = ["psaumes", "promesses", "jesus", "propheties", "protection"]
TYPES = ("livre", "psaume")
# Le meme verset, ou presque, se lit aussi dans un autre livre propose : deux
# reponses seraient justes (les 30 cas trouves en comparant les 618 questions).
AMBIGUES = {
    "Matthieu 4:4", "Matthieu 6:33", "Matthieu 7:7", "Matthieu 16:24", "Matthieu 16:26",
    "Matthieu 22:37", "Matthieu 24:35", "Matthieu 24:36", "Matthieu 24:44", "Matthieu 26:64",
    "Marc 1:17", "Marc 8:34", "Marc 8:35", "Marc 8:36", "Marc 10:14", "Marc 10:15",
    "Marc 10:27", "Marc 10:43", "Marc 10:45", "Marc 13:26",
    "Luc 6:27-28", "Luc 6:31", "Luc 9:23", "Luc 10:27", "Luc 11:9-10", "Luc 12:40",
    "Luc 18:16", "Luc 19:10",
}


def convient(q):
    return q.get("t") in TYPES and q.get("r") not in AMBIGUES

LABEL_EMOJI = {
    "psaumes": "🎵", "promesses": "🌿", "jesus": "✝️",
    "proverbes": "💡", "propheties": "📯", "protection": "🛡️",
}



# ---------------------------------------------------------------
#  Publication — legendes propres au quiz
#  Les fonctions de bot.py reconstruisent leur propre message a partir
#  du verset ; ici il faut publier la legende du quiz telle quelle.
# ---------------------------------------------------------------
def fb_reel(video_path, caption):
    if not bot.FB_PAGE_TOKEN:
        signaler_echec("Facebook quiz", "FB_PAGE_TOKEN vide ou absent")
        return
    bot.publier_reel_facebook(video_path, caption, "Facebook quiz")


def ig_reel(video_url, caption):
    if not bot.FB_PAGE_TOKEN:
        signaler_echec("Instagram quiz", "FB_PAGE_TOKEN vide ou absent")
        return
    if not video_url:
        signaler_echec("Instagram quiz", "hébergement de la vidéo échoué")
        return
    r = requests.post(
        f"https://graph.facebook.com/v25.0/{bot.IG_ACCOUNT_ID}/media",
        data={"media_type": "REELS", "video_url": video_url, "caption": __import__("youtube_garde").hashtags_reseau(caption, "ig"),
              "access_token": bot.FB_PAGE_TOKEN, "thumb_offset": "1000"}, timeout=60)
    if r.status_code != 200:
        signaler_echec("Instagram quiz", f"container — HTTP {r.status_code} — {r.text[:200]}")
        return
    cid = r.json().get("id")
    import time
    # Sans ce drapeau, une attente qui s'epuise publiait quand meme un
    # container non pret : l'erreur accusait la publication au lieu de
    # l'attente, et masquait la vraie panne.
    pret = False
    for attempt in range(10):
        time.sleep(15)
        rs = requests.get(f"https://graph.facebook.com/v25.0/{cid}",
                          params={"fields": "status_code",
                                  "access_token": bot.FB_PAGE_TOKEN}, timeout=30)
        st = rs.json().get("status_code", "")
        print(f"  ⏳ {st} ({attempt + 1})")
        if st == "FINISHED":
            pret = True
            break
        if st == "ERROR":
            signaler_echec("Instagram quiz", "container en ERROR côté Meta")
            return
    if not pret:
        signaler_echec("Instagram quiz", f"container jamais prêt (dernier statut : {st or 'inconnu'})")
        return
    r2 = requests.post(
        f"https://graph.facebook.com/v25.0/{bot.IG_ACCOUNT_ID}/media_publish",
        data={"creation_id": cid, "access_token": bot.FB_PAGE_TOKEN}, timeout=60)
    if r2.status_code == 200:
        print(f"✅ Instagram publié — {r2.json().get('id')}")
    else:
        signaler_echec("Instagram quiz", f"publication — HTTP {r2.status_code} — {r2.text[:200]}")


def threads_reel(video_url, caption):
    if not bot.THREADS_ACCESS_TOKEN:
        signaler_echec("Threads quiz", "THREADS_ACCESS_TOKEN vide ou absent")
        return
    if not video_url:
        signaler_echec("Threads quiz", "hébergement de la vidéo échoué")
        return
    r = requests.post("https://graph.threads.net/v1.0/me/threads",
                      data={"media_type": "VIDEO", "video_url": video_url,
                            "text": caption,
                            "access_token": bot.THREADS_ACCESS_TOKEN}, timeout=60)
    if r.status_code != 200:
        signaler_echec("Threads quiz", f"container — HTTP {r.status_code} — {r.text[:200]}")
        return
    # Threads traite la video avant de pouvoir la publier. Une attente fixe de
    # 30 s ne suffisait pas toujours (7 nov. 2026 : « Media Not Found ») : on
    # interroge le statut du container jusqu'a FINISHED, 6 minutes au plus (14 nov. 2026 : 3 minutes ne suffisaient pas).
    import time
    container_id = r.json().get("id")
    statut = ""
    for _ in range(36):
        time.sleep(10)
        try:
            rs = requests.get(f"https://graph.threads.net/v1.0/{container_id}",
                              params={"fields": "status,error_message",
                                      "access_token": bot.THREADS_ACCESS_TOKEN}, timeout=30)
            statut = rs.json().get("status", "")
        except Exception:
            continue
        if statut == "FINISHED":
            bot._threads_publish(container_id)
            return
        if statut == "ERROR":
            signaler_echec("Threads quiz", f"container — {rs.json().get('error_message')}")
            return
    signaler_echec("Threads quiz", f"container jamais prêt (dernier statut : {statut or 'inconnu'})")


def pinterest_pin(image_path, title, description):
    """Pinterest ne prend pas la video du quiz : on epingle l'image de la
    reponse, qui contient le verset complet et la reference."""
    if not bot.PINTEREST_ACCESS_TOKEN or not bot.PINTEREST_BOARD_ID:
        signaler_echec("Pinterest quiz", "PINTEREST_ACCESS_TOKEN ou PINTEREST_BOARD_ID vide")
        return
    img_url = upload_to_cloudinary(image_path)
    if not img_url:
        signaler_echec("Pinterest quiz", "hébergement de l'image échoué")
        return
    r = requests.post(
        "https://api.pinterest.com/v5/pins",
        headers={"Authorization": f"Bearer {bot.PINTEREST_ACCESS_TOKEN}"},
        json={"board_id": bot.PINTEREST_BOARD_ID,
              "title": title[:100],
              "description": description[:500],
              "link": QUIZ_URL,
              "media_source": {"source_type": "image_url", "url": img_url}},
        timeout=60)
    if r.status_code in (200, 201):
        print(f"✅ Pinterest publié — {r.json().get('id')}")
    else:
        signaler_echec("Pinterest quiz", f"HTTP {r.status_code} — {r.text[:200]}")



def yt_upload(video_path, theme, q, seed):
    """Upload YouTube avec un titre pense pour la recherche.

    bot.post_to_youtube construit son propre titre au format des versets
    quotidiens : il annonce la reference exacte, ce qui devoile la reponse,
    et ne contient jamais le mot « quiz », alors que c'est precisement ce que
    les gens tapent. D'ou cette fonction dediee.
    """
    if not (bot.YT_CLIENT_ID and bot.YT_CLIENT_SECRET and bot.YT_REFRESH_TOKEN):
        signaler_echec("YouTube quiz", "identifiants OAuth YouTube vides ou absents")
        return
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        from google.auth.transport.requests import Request

        creds = Credentials(
            token=None, refresh_token=bot.YT_REFRESH_TOKEN,
            client_id=bot.YT_CLIENT_ID, client_secret=bot.YT_CLIENT_SECRET,
            token_uri="https://oauth2.googleapis.com/token",
            scopes=None)
        creds.refresh(Request())
        youtube = build("youtube", "v3", credentials=creds)
        from youtube_garde import verifier_chaine
        verifier_chaine(youtube)

        label = bank[theme]["label"]
        titles = {
            "suite":  f"Quiz biblique : quelle est la suite de ce verset ? | {label} LSG 1910",
            "debut":  f"Quiz biblique : quel est le début de ce verset ? | {label} LSG 1910",
            "livre":  f"Quiz biblique : dans quel livre se trouve ce verset ? | {label} LSG 1910",
            "psaume": f"Quiz biblique : de quel Psaume vient ce verset ? | Bible LSG 1910",
        }
        title = (q.get("titre_yt") or titles.get(q.get("t"), titles["suite"]))[:100]

        # La reference n'apparait qu'en fin de description : elle ne doit pas
        # devoiler la reponse dans l'apercu.
        description = (
            f"{q['q']}\n\n"
            f"Testez votre connaissance biblique. "
            f"Saurez-vous répondre avant la fin de la vidéo ?\n\n"
            f"Thème : {label} — Bible Louis Segond 1910.\n\n"
            f"📖 Le quiz complet, en six thèmes, gratuit et sans compte :\n"
            f"{QUIZ_URL}\n\n"
            f"🔔 Un quiz biblique chaque jour à midi 🙏\n\n"
            f"Réponse : {q['o'][q['a']]}\n"
            f"({q['r']} — LSG 1910)\n\n"
            f"#QuizBiblique #Bible #LSG1910 #LaBibleApp #ParoleDeDieu #Shorts")

        description = q.get("desc_yt") or description      # quiz_connaissances.py
        body = {
            "snippet": {
                "title": title,
                "description": description,
                "tags": ["quiz biblique", "quiz bible", "bible quiz français",
                         "test connaissance biblique", "verset biblique",
                         "Louis Segond 1910", "LSG 1910", "Bible", label,
                         "culture biblique", "Shorts"],
                "categoryId": "22",
            },
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
        }
        media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
        req = youtube.videos().insert(part="snippet,status", body=__import__("youtube_garde").hashtags_youtube(body), media_body=media)
        resp = None
        while resp is None:
            status, resp = req.next_chunk()
            if status:
                print(f"  ⏳ YouTube : {int(status.progress() * 100)}%")
        vid = resp.get("id")
        print(f"✅ YouTube Short — https://youtube.com/shorts/{vid}")
        import yt_playlists
        yt_playlists.ranger(youtube, vid, "quiz")

        # Vignette : la question, sans les options ni la reponse.
        try:
            thumb_path = "/tmp/quiz_thumb.png"
            make_quiz_thumb(theme, q).save(thumb_path)
            youtube.thumbnails().set(
                videoId=vid,
                media_body=MediaFileUpload(thumb_path, mimetype="image/png")).execute()
            print("✅ Vignette définie")
        except Exception as e:
            print(f"⚠️  Vignette : {str(e)[:160]}")
    except Exception as e:
        signaler_echec("YouTube quiz", f"{type(e).__name__} : {e}")


def make_quiz_thumb(theme, q):
    """Vignette 1280x720 : annonce le quiz, sans devoiler la reponse."""
    BG, GOLD, REF, TXT, SIL = palette_quiz(theme)
    TW, TH_ = 1280, 720
    img = Image.new("RGB", (TW, TH_))
    d = ImageDraw.Draw(img)
    for yy in range(TH_):
        t = yy / TH_
        d.line([(0, yy), (TW, yy)],
               fill=tuple(int(BG[i] + (max(0, BG[i] - 8) - BG[i]) * t) for i in range(3)))
    d.rounded_rectangle([26, 26, TW - 26, TH_ - 26], radius=20, outline=GOLD, width=4)

    f_k = ImageFont.truetype(FONT_SERIF_BOLD, 46)
    kw = _tracked(d, "QUIZ", f_k, 58, GOLD, tracking=12, largeur=TW)
    ly = 58 + 46 * 0.40
    ecart = kw / 2 + 34
    d.line([(TW / 2 - ecart - 70, ly), (TW / 2 - ecart, ly)], fill=GOLD, width=3)
    d.line([(TW / 2 + ecart, ly), (TW / 2 + ecart + 70, ly)], fill=GOLD, width=3)

    prompt = q.get("sous_titre") or q.get("p", "Quelle est la suite de ce verset ?")
    f_p = ImageFont.truetype(FONT_SANS, 40)
    while d.textlength(prompt, font=f_p) > TW - 160 and f_p.size > 24:
        f_p = ImageFont.truetype(FONT_SANS, f_p.size - 2)
    d.text(((TW - d.textlength(prompt, font=f_p)) / 2, 130), prompt, font=f_p, fill=SIL)

    body = q["p"] if q.get("t") == "connaissance" else q["q"]   # jamais la reponse
    f_v, lines = fit_font(d, body, FONT_SERIF, TW - 180, 300, 62, 30, 12)
    yy = 230
    for ln in lines[:5]:
        d.text(((TW - d.textlength(ln, font=f_v)) / 2, yy), ln, font=f_v, fill=TXT)
        yy += f_v.size + 12

    f_f = ImageFont.truetype(FONT_SANS, 26)
    d.text((60, TH_ - 76), "LSG 1910", font=f_f, fill=SIL)
    bt = "LaBible.app"
    d.text((TW - 60 - d.textlength(bt, font=f_f), TH_ - 76), bt, font=f_f, fill=GOLD)
    return img


# ---------------------------------------------------------------
#  Etat
# ---------------------------------------------------------------
def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def next_question(bank, forced=None):
    """
    Rotation sequentielle des themes ; a l'interieur d'un theme, on avance
    dans la liste sans repeter, puis on repart au debut.

    La progression n'est PAS ecrite ici : l'etat calcule est renvoye au
    programme principal, qui l'enregistre seulement apres une publication
    reussie. Une execution qui echoue ne « brule » donc plus la question
    du jour, meme lancee a la main hors de GitHub Actions.
    """
    prog = load_json(PROGRESS_FILE, {}) or {}
    if forced:
        theme = forced
    else:
        theme = ROTATION[prog.get("theme_idx", 0) % len(ROTATION)]
        prog["theme_idx"] = (prog.get("theme_idx", 0) + 1) % len(ROTATION)

    qs = bank[theme]["questions"]
    used = prog.setdefault("used", {})
    i = used.get(theme, 0)
    if i >= len(qs):
        i = 0
        print(f"🔁 {theme} : toutes les questions ont ete publiees — retour au debut.")
    for k in range(len(qs)):                     # la prochaine question du bon type
        if convient(qs[(i + k) % len(qs)]):
            i = (i + k) % len(qs)
            break
    q = qs[i]
    used[theme] = i + 1

    return theme, q, i + 1, len(qs), prog


# ---------------------------------------------------------------
#  Rendu
# ---------------------------------------------------------------
def gradient(top, bot_):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)],
               fill=tuple(int(top[i] + (bot_[i] - top[i]) * t) for i in range(3)))
    return img


def typographie(t):
    """Mise en forme a l'affichage (data/quiz.json ne change pas) : les regles de
    bot.clean_text, sans toucher au debut ni a la fin, car ce sont des morceaux de
    verset. « Éternel » avec l'accent, apostrophe courbe, œ, espaces insecables."""
    # indications musicales des Psaumes, retirees partout ailleurs par clean_text
    net = re.sub(r"\s*[-\u2014]?\s*(?:Jeu d['\u2019]instruments|Pause|S[ée]lah)\b\.?", "",
                 t.replace("¶", ""), flags=re.I)
    if net != t:                                 # la fin du morceau garde un point
        t = re.sub(r"[,;:]\s*( »)?$", r".\1", net)
    t = t.replace("Eternel", "Éternel").replace("'", "\u2019")
    t = re.sub(r"[Oo][Ee]([Uu])", lambda m: ("Œ" if m.group(0)[0].isupper() else "œ") + m.group(1), t)
    t = re.sub(r"(?<=[^\s\d«…])\s*:(?!\d)", "\u00a0:", t)
    t = re.sub(r"(?<=[^\s«…!?])\s*([;!?])", "\u202f\\1", t)
    return t.replace("« ", "«\u00a0").replace(" »", "\u00a0»")


def question_affichee(q):
    return dict(q, q=typographie(q["q"]), o=[typographie(o) for o in q["o"]])


def palette_quiz(theme):
    """Les couleurs du theme, les memes que les Shorts de versets : l'accent du
    quiz (turquoise sur rouge, or sur bleu) ne suivait pas le fond (31 dec. 2026)."""
    try:
        import reel_scene as rs
        import thematic_meditation as tm
        pal = tm.THEMES[rs.PALETTE_DOUCE[CAT_MAP[theme]]]["palette"]
        return pal[0], pal[2], pal[3], pal[4], pal[5]
    except Exception as e:
        print(f"::warning::Quiz : palette du thème en panne ({type(e).__name__} : {e})")
        return REEL_PALETTE_BY_CAT[CAT_MAP[theme]]


_CIELS = {}


def ciel_quiz(theme, q):
    """Fond etoile (BC, 31 dec. 2026 : « Sim »), celui des Shorts de versets.
    Renvoie (image, etoiles qui scintillent), ou None : ancien degrade."""
    cle = (theme, q.get("r", ""))
    if cle not in _CIELS:
        try:
            import hashlib
            import numpy as np
            import reel_scene as rs
            import thematic_meditation as tm
            pal = tm.THEMES[rs.PALETTE_DOUCE[CAT_MAP[theme]]]["palette"]
            seed = int(hashlib.md5(cle[1].encode("utf-8")).hexdigest(), 16) % (2 ** 31)
            ciel, brill = rs.ciel_etoile(pal[0], pal[1], pal[2], seed, zone=(90, W - 90, 80, H - 40))
            _CIELS[cle] = (Image.fromarray(ciel.astype(np.uint8)), brill)
        except Exception as e:
            print(f"::warning::Quiz : fond étoilé en panne ({type(e).__name__} : {e}), ancien fond")
            _CIELS[cle] = None
    return _CIELS[cle]


def wrap(draw, text, font, max_w):
    # split(" ") et non split() : les espaces insecables ne coupent pas la ligne
    words, lines, cur = [w for w in text.split(" ") if w], [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=font) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit_font(draw, text, path, max_w, max_h, start, minimum=30, line_gap=16):
    size = start
    while size > minimum:
        f = ImageFont.truetype(path, size)
        lines = wrap(draw, text, f, max_w)
        if len(lines) * (size + line_gap) <= max_h:
            return f, lines
        size -= 2
    f = ImageFont.truetype(path, minimum)
    return f, wrap(draw, text, f, max_w)


def _tracked(d, text, font, y, fill, tracking=0, largeur=None):
    """Mot avec interlettrage, centre. PIL ne gere pas le letter-spacing :
    on dessine caractere par caractere. Retourne la largeur totale."""
    L = largeur or W
    total = sum(d.textlength(c, font=font) for c in text) + tracking * (len(text) - 1)
    x = (L - total) / 2
    for c in text:
        d.text((x, y), c, font=font, fill=fill)
        x += d.textlength(c, font=font) + tracking
    return total


def draw_frame(theme, q, phase, count_left=None, n_opts=None, bar=None):
    """phase : 'question' | 'count' | 'reveal'
    n_opts : n'afficher que les n premieres options (apparition progressive)
    bar    : fraction de temps restant (0..1) -> barre de progression"""
    BG, GOLD, REF, TXT, SIL = palette_quiz(theme)
    dark = tuple(max(0, c - 6) for c in BG)
    ciel = ciel_quiz(theme, q)
    img = ciel[0].copy() if ciel else gradient(BG, dark)
    d = ImageDraw.Draw(img)

    M = 60
    d.rounded_rectangle([M, M, W - M, H - M], radius=28, outline=GOLD, width=4)

    inner = W - 2 * M - 120
    x0 = M + 60
    # Zones couvertes par TikTok, les Reels et les Shorts (1er dec. 2026) :
    # les 380 px du bas (nom, legende) et, plus bas que y=1000, la colonne de
    # boutons a droite. Options, decompte et reponse restent hors de ces zones.
    x1 = W - 170

    # Bandeau haut : le mot « QUIZ » seul, traite comme un logo.
    # « Testez votre connaissance biblique » est passe dans la legende : dans
    # l'image, une ligne de 34 caracteres en petit ne se lisait pas au defilement
    # et volait la place au theme.
    f_kick = ImageFont.truetype(FONT_SERIF_BOLD, 62)
    kw = _tracked(d, "QUIZ", f_kick, 100, GOLD, tracking=16)
    ly = 100 + 62 * 0.40
    ecart = kw / 2 + 44
    d.line([(W / 2 - ecart - 92, ly), (W / 2 - ecart, ly)], fill=GOLD, width=3)
    d.line([(W / 2 + ecart, ly), (W / 2 + ecart + 92, ly)], fill=GOLD, width=3)

    f_theme = ImageFont.truetype(FONT_SERIF_BOLD, 40)
    lbl = bank[theme]["label"]
    d.text(((W - d.textlength(lbl, font=f_theme)) / 2, 204), lbl, font=f_theme, fill=SIL)

    # consigne : bien visible, avant le verset — beaucoup de gens ne lisent
    # pas la legende, l'instruction doit etre dans l'image.
    prompt = q.get("p", "Quelle est la suite de ce verset ?")
    f_p = ImageFont.truetype(FONT_SANS, 40)
    while d.textlength(prompt, font=f_p) > inner and f_p.size > 26:
        f_p = ImageFont.truetype(FONT_SANS, f_p.size - 2)
    pw = d.textlength(prompt, font=f_p)
    py = 286
    d.rounded_rectangle([(W - pw) / 2 - 34, py - 16, (W + pw) / 2 + 34, py + f_p.size + 20],
                        radius=14, outline=GOLD, width=2)
    d.text(((W - pw) / 2, py), prompt, font=f_p, fill=GOLD)

    # LE VERSET. Mesure avant d'etre dessine : sa position depend de celle des
    # options, calculee juste apres.
    #
    # Corps de depart porte de 60 a 76 px (12 septembre). Sur une question
    # courte — « ... le royaume de Dieu est au milieu de vous » — le bloc tenait
    # sur deux lignes de 60 px et laissait 452 px de vide entre lui et la
    # premiere option : un quart de la carte. La hauteur maximale (460) borne
    # toujours les questions longues, qui redescendent d'elles-memes.
    head = q["q"]
    haut_q = py + f_p.size + 78
    f_key = ImageFont.truetype(FONT_SANS, 34)
    opt_w = (x1 - x0) - 140

    def options(size):
        f = ImageFont.truetype(FONT_SERIF, size)
        w = [wrap(d, o, f, opt_w) for o in q["o"]]
        bx = [max(130, len(x) * (size + 12) + 52) for x in w]
        return f, w, bx, sum(bx) + 26 * (len(bx) - 1)

    # options : police commune, la plus grande qui fasse tenir les 3 en entier
    size = 42
    while size > 24 and max(len(x) for x in options(size)[1]) > 3:
        size -= 2
    # Tout le bloc (verset, options, decompte ou reponse : 190 px) doit finir
    # au-dessus des 380 px du bas. Sinon on reduit le verset, puis les options.
    haut_max_q = 460
    while True:
        f_q, q_lines = fit_font(d, head, FONT_SERIF, inner, haut_max_q, 76, 34, 18)
        hauteur_q = len(q_lines) * (f_q.size + 18)
        f_opt, wrapped, boxes, total_opts = options(size)
        if haut_q + hauteur_q + 40 + total_opts + 190 <= H - 380:
            break
        if haut_max_q > 280:
            haut_max_q -= 20
        elif size > 24:
            size -= 2
        else:
            break
    lh = size + 12

    # Bloc d'options : aussi bas que possible, la borne « H - 590 - total_opts »
    # reservant la place du decompte et de la barre de la phase « count » au-
    # dessus de la zone couverte par TikTok. Le plafond de 1010 empeche le bloc
    # de descendre trop sur les questions tres courtes.
    y = max(haut_q + hauteur_q + 40, min(1010, H - 590 - total_opts))

    # LE VERSET, dessine maintenant : centre dans l'espace qui lui revient,
    # entre la consigne et la premiere option. Colle en haut, il laissait tout
    # le vide d'un seul cote et la carte paraissait cassee ; centre, l'air se
    # repartit et le verset devient le centre optique de l'image — ce qui est
    # aussi ce qu'on veut dire.
    yq = haut_q + max(0, (y - 50 - haut_q - hauteur_q) // 2)
    for ln in q_lines:
        d.text(((W - d.textlength(ln, font=f_q)) / 2, yq), ln, font=f_q, fill=TXT)
        yq += f_q.size + 18

    shown = len(q["o"]) if n_opts is None else n_opts
    for i, opt in enumerate(q["o"]):
        if i >= shown:
            break
        good = (i == q["a"])
        reveal = (phase == "reveal")
        border = GOLD if (reveal and good) else (60, 58, 54)
        width = 5 if (reveal and good) else 2
        if reveal and not good:
            fill_txt = tuple(int(c * 0.42) for c in TXT)
            fill_key = tuple(int(c * 0.42) for c in GOLD)
        else:
            fill_txt, fill_key = TXT, GOLD
        bh = boxes[i]
        d.rounded_rectangle([x0, y, x1, y + bh], radius=16,
                            outline=border, width=width)
        d.text((x0 + 34, y + bh / 2 - 22), chr(65 + i), font=f_key, fill=fill_key)
        lines = wrapped[i]
        ty = y + bh / 2 - (len(lines) * lh) / 2
        for ln in lines:
            d.text((x0 + 100, ty), ln, font=f_opt, fill=fill_txt)
            ty += lh
        if reveal and good:
            f_mark = ImageFont.truetype(FONT_SANS, 46)
            d.text((x1 - 62, y + bh / 2 - 28), "\u2713", font=f_mark, fill=GOLD)
        y += bh + 26

    # bas de carte
    f_small = ImageFont.truetype(FONT_SANS, 32)
    if phase == "count":
        txt = str(count_left)
        f_c = ImageFont.truetype(FONT_SERIF_BOLD, 96)
        d.text(((x0 + x1 - d.textlength(txt, font=f_c)) / 2, y + 30), txt, font=f_c, fill=GOLD)
        if bar is not None:
            bx0, bx1 = x0 + 60, x1 - 60
            by = y + 150
            d.rounded_rectangle([bx0, by, bx1, by + 12], radius=6,
                                fill=tuple(int(c * 0.28) for c in GOLD))
            filled = bx0 + int((bx1 - bx0) * max(0.0, min(1.0, bar)))
            if filled > bx0 + 6:
                d.rounded_rectangle([bx0, by, filled, by + 12], radius=6, fill=GOLD)
    elif phase == "reveal":
        f_r = ImageFont.truetype(FONT_SERIF_BOLD, 42)
        rt = q["r"]
        d.text(((x0 + x1 - d.textlength(rt, font=f_r)) / 2, y + 46), rt, font=f_r, fill=GOLD)
        cta = "Le quiz complet sur labible.app/quiz"
        d.text(((x0 + x1 - d.textlength(cta, font=f_small)) / 2, y + 112), cta, font=f_small, fill=SIL)
    else:
        cta = "A, B ou C ?"
        d.text(((x0 + x1 - d.textlength(cta, font=f_small)) / 2, y + 46), cta, font=f_small, fill=SIL)

    # pied
    f_foot = ImageFont.truetype(FONT_SANS, 28)
    d.text((M + 40, H - M - 60), "LSG 1910", font=f_foot, fill=SIL)
    bt = "LaBible.app"
    d.text((W - M - 40 - d.textlength(bt, font=f_foot), H - M - 60), bt, font=f_foot, fill=GOLD)
    return img


def make_annonce_card(theme="psaumes"):
    cat = CAT_MAP[theme]
    BG, GOLD, REF, TXT, SIL = REEL_PALETTE_BY_CAT[cat]
    img = gradient(BG, tuple(max(0, c - 6) for c in BG))
    d = ImageDraw.Draw(img)
    M = 60
    d.rounded_rectangle([M, M, W - M, H - M], radius=28, outline=GOLD, width=4)
    f_k = ImageFont.truetype(FONT_SANS, 32)
    d.text(((W - d.textlength("N O U V E A U", font=f_k)) / 2, 300), "N O U V E A U", font=f_k, fill=GOLD)
    f_t = ImageFont.truetype(FONT_SERIF_BOLD, 92)
    for i, ln in enumerate(["Testez votre", "connaissance", "biblique"]):
        d.text(((W - d.textlength(ln, font=f_t)) / 2, 420 + i * 118), ln, font=f_t, fill=TXT)
    d.line([(W / 2 - 90, 810), (W / 2 + 90, 810)], fill=GOLD, width=3)
    f_s = ImageFont.truetype(FONT_SANS, 36)
    for i, ln in enumerate(["Six thèmes · Bible Louis Segond 1910",
                            "Un verset incomplet, trois suites.",
                            "À vous de reconnaître la bonne."]):
        d.text(((W - d.textlength(ln, font=f_s)) / 2, 890 + i * 62), ln, font=f_s, fill=SIL)
    f_u = ImageFont.truetype(FONT_SERIF_BOLD, 58)
    d.text(((W - d.textlength("labible.app/quiz", font=f_u)) / 2, 1210), "labible.app/quiz", font=f_u, fill=GOLD)
    f_g = ImageFont.truetype(FONT_SANS, 32)
    g = "Gratuit · sans compte · sans publicité"
    d.text(((W - d.textlength(g, font=f_g)) / 2, 1300), g, font=f_g, fill=SIL)
    f_foot = ImageFont.truetype(FONT_SANS, 28)
    d.text((M + 40, H - M - 60), "LSG 1910", font=f_foot, fill=SIL)
    bt = "LaBible.app"
    d.text((W - M - 40 - d.textlength(bt, font=f_foot), H - M - 60), bt, font=f_foot, fill=GOLD)
    return img


def build_video(theme, q, out_path, music=None):
    tmp = tempfile.mkdtemp(prefix="quiz_")
    frames = []
    n = 0

    def dump(img, seconds):
        nonlocal n
        p = os.path.join(tmp, f"f{n:04d}.png")
        img.save(p)
        frames.append((p, seconds))
        n += 1

    # Apparition progressive : le verset seul, puis les options une a une.
    # Un plan totalement fixe est mal distribue sur TikTok/Reels ; ces
    # changements donnent du mouvement sans trahir la sobriete de la marque.
    intro = min(3.0, SEC_QUESTION / 3.0)
    step = intro / 3.0
    for k in range(3):
        dump(draw_frame(theme, q, "question", n_opts=k), step)
    dump(draw_frame(theme, q, "question"), SEC_QUESTION - intro)

    # Compte a rebours : demi-secondes, avec barre de progression qui se vide.
    total = SEC_COUNT
    for i in range(total * 2):
        left = total - i / 2.0
        dump(draw_frame(theme, q, "count", math.ceil(left), bar=left / total), 0.5)

    dump(draw_frame(theme, q, "reveal"), SEC_REVEAL)

    listfile = os.path.join(tmp, "list.txt")
    with open(listfile, "w") as f:
        for p, s in frames:
            f.write(f"file '{p}'\nduration {s}\n")
        f.write(f"file '{frames[-1][0]}'\n")

    ciel, scintille = ciel_quiz(theme, q), None
    if ciel:
        try:
            import reel_scene as rs
            scintille = rs.boucle_etoiles(None, ciel[1], os.path.join(tmp, "etoiles.mp4"))
        except Exception as e:
            print(f"::warning::Quiz : étoiles fixes ({type(e).__name__} : {e})")

    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listfile]
    if music:
        cmd += ["-i", music]
    if scintille:
        cmd += ["-stream_loop", "-1", "-i", scintille]
    # Leger zoom continu (~4% sur toute la duree) : le flux ne parait jamais
    # fige, ce qui aide la distribution sur les plateformes video.
    frames_total = FPS * TOTAL_SEC
    zoom = (f"fps={FPS},scale={W * 2}:{H * 2},"
            f"zoompan=z='min(1+0.04*on/{frames_total},1.04)'"
            f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d=1:s={W}x{H}:fps={FPS}")
    if scintille:                                # etoiles posees sur la carte, apres le zoom
        k = 2 if music else 1
        cmd += ["-filter_complex",
                f"[0:v]{zoom},format=gbrp[x];[{k}:v]fps={FPS},format=gbrp[y];"
                f"[x][y]blend=all_mode=screen:shortest=1,format=yuv420p[v]"]
    else:
        cmd += ["-vf", f"{zoom},format=yuv420p"]
    if scintille and not music:
        cmd += ["-map", "[v]"]
    cmd += ["-c:v", "libx264",
            "-preset", "medium", "-crf", "22", "-movflags", "+faststart"]
    if music:
        fade_out = max(0, TOTAL_SEC - 2)
        cmd += ["-c:a", "aac", "-b:a", "128k",
                "-af", (f"volume=0.32,afade=t=in:st=0:d=1.2,"
                        f"afade=t=out:st={fade_out}:d=2"),
                "-map", "[v]" if scintille else "0:v:0", "-map", "1:a:0", "-shortest"]
    cmd += [out_path]
    subprocess.run(cmd, check=True, capture_output=True)
    return out_path


# ---------------------------------------------------------------
#  Legendes
# ---------------------------------------------------------------
# Accroches variees, adaptees au type de question : evite la repetition
# d'un titre unique jour apres jour.
HOOKS = {
    "suite": [
        "📖 Quiz : quelle est la suite de ce verset ?",
        "📖 Quiz biblique : sauriez-vous compléter ce verset ?",
        "📖 Quiz : comment se termine ce verset ?",
    ],
    "debut": [
        "📖 Quiz : par quoi commence ce verset ?",
        "📖 Quiz biblique : reconnaissez-vous le début de ce verset ?",
        "📖 Quiz : quel est le début de ce verset ?",
    ],
    "livre": [
        "📖 Quiz : dans quel livre se trouve ce verset ?",
        "📖 Quiz biblique : sauriez-vous situer ce verset ?",
        "📖 Quiz : de quel livre vient ce verset ?",
    ],
    "psaume": [
        "📖 Quiz : de quel Psaume vient ce verset ?",
        "📖 Quiz biblique : sauriez-vous retrouver ce Psaume ?",
        "📖 Quiz : quel Psaume dit cela ?",
    ],
}

HASHTAGS_TIKTOK = ("#bible #versetdujour #quizbiblique #foi #chretien "
                   "#parolededieu #louissegond #dieu #priere #jesus")


# Formulation de reference par type de question. C'est TOUT ce que le modele
# recoit : ni le verset, ni les options, ni la reference. Il ne peut donc pas
# reveler ce qu'il ne voit pas — la garantie anti-spoiler est structurelle,
# pas declarative.
ASK_BY_TYPE = {
    "suite":  "quelle est la suite de ce verset",
    "debut":  "par quoi commence ce verset",
    "livre":  "dans quel livre se trouve ce verset",
    "psaume": "de quel Psaume vient ce verset",
}

_QUIZ_HOOK_CACHE = {}


def _hook_fixe(q, seed):
    """Repli : rotation dans les 3 variantes ecrites a la main du type voulu.
    Deterministe par question (meme question -> meme accroche) mais bien
    repartie, contrairement a un simple compteur."""
    variants = HOOKS.get(q.get("t"), HOOKS["suite"])
    h = sum(ord(c) for c in q.get("r", "")) + seed
    return variants[h % len(variants)]


def generate_quiz_hook_ai(q):
    """Reformule la question d'accroche. Retourne None en cas d'echec —
    ne leve JAMAIS : un souci d'API ne doit pas bloquer la publication."""
    if not bot.ANTHROPIC_API_KEY:
        return None
    ask = ASK_BY_TYPE.get(q.get("t"))
    if not ask:
        return None
    try:
        prompt = (
            "Tu reformules la question d'accroche d'un quiz biblique quotidien "
            "(LaBible.app).\n\n"
            f"Formulation de reference : « {ask} ? »\n\n"
            "Ecris UNE autre maniere de poser exactement la meme question.\n\n"
            "Regles strictes :\n"
            "- Francais, vouvoiement si la phrase s'adresse au lecteur.\n"
            "- Ton sobre et serieux. Aucun clickbait, aucune exageration, "
            "aucune promesse, aucune flatterie.\n"
            "- Tu ne connais pas le verset : n'ecris rien sur son contenu.\n"
            "- Aucun nom de livre biblique, aucun nom propre, aucun chiffre.\n"
            "- Les trois reponses proposees sont des GROUPES de mots, jamais "
            "un mot isole. N'ecris donc jamais « quel mot » : la question ne "
            "correspondrait pas aux reponses affichees.\n"
            "- 10 mots maximum. Termine par un point d'interrogation.\n"
            "- Reponds UNIQUEMENT avec la question, sans guillemets."
        )
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": bot.ANTHROPIC_API_KEY,
                     "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={"model": bot.ANTHROPIC_MODEL, "max_tokens": 60,
                  "messages": [{"role": "user", "content": prompt}]},
            timeout=10,
        )
        if r.status_code != 200:
            print(f"⚠️  Accroche quiz IA ({r.status_code}) : {r.text[:150]}")
            return None
        txt = "".join(b.get("text", "") for b in r.json().get("content", [])
                      if b.get("type") == "text").strip().strip('"').strip("«»").strip()
        # Garde-fous : question courte, sans chiffre (un numero de Psaume
        # fuiterait), et qui ne contient aucun mot de la reponse.
        # 10 mots + « ? » au maximum, comme demande dans le prompt.
        if not txt or not txt.endswith("?") or len(txt) > 70 or len(txt.split()) > 11:
            print(f"⚠️  Accroche quiz rejetee (forme) : {txt[:60]!r}")
            return None
        # Ordre ou ponctuation double : « complétez ce verset.? » (26 dec. 2026)
        if re.search(r"[.!;,:…]\s*\?$", txt) or re.match(r"(complétez|trouvez|retrouvez|devinez|citez|dites)\b", txt, re.I):
            print(f"⚠️  Accroche quiz rejetee (pas une question) : {txt[:60]!r}")
            return None
        if any(c.isdigit() for c in txt):
            print(f"⚠️  Accroche quiz rejetee (chiffre) : {txt[:60]!r}")
            return None
        # « mot » au singulier : les trois options sont des groupes de mots,
        # jamais un mot isole. Sorti le 10 septembre — « Quiz : quel mot ouvre
        # ce verset ? » au-dessus de trois options du genre « Le soir, le
        # matin, et a midi ». La question ne correspondait pas aux reponses.
        # Le pluriel passe : « par quels mots s'ouvre ce verset ? » est juste.
        if re.search(r"\bmot\b", txt, re.I):
            print(f"⚠️  Accroche quiz rejetee (« mot » au singulier) : {txt[:60]!r}")
            return None
        # « Quiz : » est ajoute par le code ; sinon on obtiendrait « Quiz : quiz... ».
        if txt.lower().startswith("quiz"):
            print(f"⚠️  Accroche quiz rejetee (repete « Quiz ») : {txt[:60]!r}")
            return None
        # Meme liste de formules interdites que les accroches de versets.
        if bot._HOOK_INTERDIT.search(txt):
            print(f"⚠️  Accroche quiz rejetee (formule interdite) : {txt[:60]!r}")
            return None
        bas = txt.lower()
        interdits = set()
        for mot in (q.get("r", "") + " " + q["o"][q["a"]]).replace(":", " ").split():
            if len(mot) > 3:
                interdits.add(mot.lower().strip(",.;!?"))
        if any(m in bas for m in interdits):
            print(f"⚠️  Accroche quiz rejetee (mot de la reponse) : {txt[:60]!r}")
            return None
        return txt
    except Exception as e:
        print(f"⚠️  Accroche quiz indisponible : {str(e)[:150]}")
        return None


def hook_for(q, seed):
    """Accroche du quiz : « 📖 Quiz : <question> ».

    Les 12 formulations ecrites a la main servaient 2032 questions — qui suit
    le canal voyait la meme phrase tous les jours. L'IA en propose une autre a
    chaque publication ; le pool fixe reste le repli.
    Mise en cache : hook_for est appele deux fois (legendes + titre Pinterest)."""
    cle = (q.get("r", ""), q.get("t", ""), seed)
    if cle in _QUIZ_HOOK_CACHE:
        return _QUIZ_HOOK_CACHE[cle]
    phrase = None
    if bot.USE_AI_HOOK:
        phrase = generate_quiz_hook_ai(q)
        if phrase:
            print(f"✍️  Accroche quiz IA : {phrase}")
    hook = f"📖 Quiz : {phrase[0].lower()}{phrase[1:]}" if phrase else _hook_fixe(q, seed)
    _QUIZ_HOOK_CACHE[cle] = hook
    return hook


def captions(theme, q, seed=0):
    label = bank[theme]["label"]
    head = q["q"]
    hook = hook_for(q, seed)
    plain = hook.replace("📖 ", "")

    fb = (f"{hook}\n\nTestez votre connaissance biblique.\n\n{head}\n\n"
          f"La réponse apparaît à la fin de la vidéo.\n\n"
          f"Thème du jour : {label}. Le quiz complet, en six thèmes, est disponible ici :\n"
          f"{QUIZ_URL}\n\nGratuit, sans compte, sans publicité.\n\n"
          f"#Bible #LouisSegond #LaBibleApp #QuizBiblique #Foi")
    ig = (f"{head}\n\n{plain}\nTestez votre connaissance biblique.\n\n"
          f"La réponse apparaît à la fin.\n\n"
          f"Thème du jour : {label}.\n\n📖 Quiz complet — lien en bio\n\n"
          f"#Bible #LouisSegond #LaBibleApp #QuizBiblique #VersetDuJour #Foi #Chrétien")
    # ---------------------------------------------------------------
    # Telegram — c'est la legende SOURCE, pas seulement celle du canal.
    # ---------------------------------------------------------------
    # BC la recopie a la main vers TikTok, WhatsApp et X. Elle doit donc
    # survivre a un copier-coller, ce qui impose deux choses :
    #
    # 1. HASHTAGS. Elles ne servent a rien SUR Telegram — une hashtag n'y
    #    cherche que dans la conversation courante — mais elles comptent sur
    #    TikTok et sur X. Elles restent en fin de message, APRES le lien, hors
    #    du chemin de lecture. Le quiz n'en avait aucune alors que les six
    #    publications de bot.py en portent depuis le 6 septembre : dans le
    #    canal, une publication sur neuf sortait sans. Quatre, pas plus : c'est
    #    la limite au-dela de laquelle X penalise.
    #
    # 2. LIEN EN TEXTE BRUT. Le lien etait masque dans un <a href>. Sur
    #    Telegram il s'affiche bien, mais un copier-coller n'emporte QUE le
    #    texte visible — « Le quiz complet sur labible.app » arrivait sur
    #    TikTok et WhatsApp sans aucune URL derriere. bot.py ecrit l'URL en
    #    clair pour cette raison exacte ; le quiz fait pareil desormais.
    #    Ne pas « ameliorer » ceci en remettant un lien masque.
    tg_tags = bot.CATEGORIES[CAT_MAP[theme]]["tag"]
    tg = (f"📖 <b>{plain}</b>\n\nTestez votre connaissance biblique.\n\n{head}\n\n"
          f"La réponse apparaît à la fin de la vidéo.\n\n"
          f"Thème du jour : {label}.\n\n"
          f"👉 Le quiz complet, en six thèmes :\n{QUIZ_URL}\n\n"
          f"#LaBibleApp #LSG1910 #QuizBiblique {tg_tags}")
    th = (f"{head}\n\n{plain}\nTestez votre connaissance biblique.\n\n"
          f"La réponse à la fin de la vidéo.\n\n"
          f"Thème du jour : {label}.\n\n👉 labible.app/quiz")
    tt = (f"{plain}\n\n{head}\n\nRéponse à la fin 🙏\n\n"
          f"Quiz complet sur labible.app/quiz\n\n{HASHTAGS_TIKTOK}")
    return fb, ig, tg, th, tt


# ---------------------------------------------------------------
#  Main
# ---------------------------------------------------------------
# Jours sans quiz (heure de Paris) : le creneau de 10:00 sert a autre chose.
# BC, 24 dec. 2026 : le 25 dec., la video de la naissance de Jesus a la place.
JOURS_SANS_QUIZ = {"2026-12-25", "2027-01-01"}      # 1er janv. : benedictions

if __name__ == "__main__":
    from datetime import datetime
    from zoneinfo import ZoneInfo
    if datetime.now(ZoneInfo("Europe/Paris")).strftime("%Y-%m-%d") in JOURS_SANS_QUIZ:
        print("Pas de quiz aujourd'hui (JOURS_SANS_QUIZ).")
        sys.exit(0)
    args = [a for a in sys.argv[1:]]
    annonce = "--annonce" in args
    args = [a for a in args if not a.startswith("--")]

    bank = load_json(QUIZ_FILE)
    if not bank:
        signaler_echec("Quiz", f"{QUIZ_FILE} introuvable")
        finaliser("quiz")
        sys.exit(1)

    if annonce:
        img = make_annonce_card()
        path = "/tmp/quiz_annonce.png"
        img.save(path)
        cap = ("📖 Testez votre connaissance biblique\n\n"
               "Une nouvelle page est disponible sur LaBible.app : un quiz en six thèmes, "
               "fondé sur la Bible Louis Segond 1910.\n\n"
               "Un verset vous est présenté, incomplet. Trois suites vous sont proposées. "
               "À vous de reconnaître la bonne.\n\n"
               "À partir d'aujourd'hui, une question chaque jour à midi.\n\n"
               f"👉 {QUIZ_URL}\n\nGratuit, sans compte, sans publicité.")
        tg_cap = cap.replace(f"👉 {QUIZ_URL}",
                             f"👉 <a href=\"{QUIZ_URL}\">labible.app/quiz</a>")
        print("📤 Annonce…")
        publier("Telegram annonce", bot.send_photo, path, tg_cap)
        try:
            if bot.FB_PAGE_TOKEN:
                with open(path, "rb") as f:
                    r = requests.post(
                        f"https://graph.facebook.com/v25.0/{bot.FB_PAGE_ID}/photos",
                        data={"message": __import__("youtube_garde").hashtags_reseau(cap, "fb"), "access_token": bot.FB_PAGE_TOKEN},
                        files={"source": f}, timeout=90)
                if r.status_code == 200:
                    print("✅ Facebook publié")
                else:
                    signaler_echec("Facebook annonce", f"HTTP {r.status_code} — {r.text[:200]}")
        except Exception as e:
            signaler_echec("Facebook annonce", f"{type(e).__name__} : {e}")

        img_url = publier("Hébergement annonce", upload_to_cloudinary, path)

        try:
            if img_url and bot.FB_PAGE_TOKEN:
                r = requests.post(
                    f"https://graph.facebook.com/v25.0/{bot.IG_ACCOUNT_ID}/media",
                    data={"image_url": img_url, "caption": __import__("youtube_garde").hashtags_reseau(cap, "ig"),
                          "access_token": bot.FB_PAGE_TOKEN}, timeout=60)
                if r.status_code == 200:
                    cid = r.json().get("id")
                    import time
                    time.sleep(8)
                    r2 = requests.post(
                        f"https://graph.facebook.com/v25.0/{bot.IG_ACCOUNT_ID}/media_publish",
                        data={"creation_id": cid,
                              "access_token": bot.FB_PAGE_TOKEN}, timeout=60)
                    if r2.status_code == 200:
                        print("✅ Instagram publié")
                    else:
                        signaler_echec("Instagram annonce", f"HTTP {r2.status_code} — {r2.text[:200]}")
                else:
                    signaler_echec("Instagram annonce", f"container — HTTP {r.status_code} — {r.text[:200]}")
        except Exception as e:
            signaler_echec("Instagram annonce", f"{type(e).__name__} : {e}")

        try:
            if img_url and bot.THREADS_ACCESS_TOKEN:
                u = img_url.replace("/upload/", "/upload/f_jpg/")
                r = requests.post("https://graph.threads.net/v1.0/me/threads",
                                  data={"media_type": "IMAGE", "image_url": u,
                                        "text": cap,
                                        "access_token": bot.THREADS_ACCESS_TOKEN},
                                  timeout=60)
                if r.status_code == 200:
                    import time
                    time.sleep(10)
                    bot._threads_publish(r.json().get("id"))
                else:
                    signaler_echec("Threads annonce", f"container — HTTP {r.status_code} — {r.text[:200]}")
        except Exception as e:
            signaler_echec("Threads annonce", f"{type(e).__name__} : {e}")
        print("✅ Annonce publiée.")
        finaliser("annonce quiz")
        sys.exit(0)

    forced = args[0].lower() if args else None
    if forced and forced not in bank:
        signaler_echec("Quiz", f"thème inconnu : {forced}")
        finaliser("quiz")
        sys.exit(1)

    theme, q, pos, total, prog = next_question(bank, forced)
    q = question_affichee(q)
    print(f"🎯 {bank[theme]['label']} — question {pos}/{total}")
    print(f"   {q['q'][:70]}…")
    print(f"   réponse : {q['o'][q['a']][:60]}  ({q['r']})")

    video = "/tmp/quiz_du_jour.mp4"
    # Meme valeur qu'avant : "prog" contient deja le theme_idx incremente
    # (rotation) ou celui du fichier (theme force).
    seed = prog.get("theme_idx", 0) + pos
    music = pick_music(seed)
    if music:
        print(f"🎵 {os.path.basename(music)}")
    build_video(theme, q, video, music)
    print(f"🎬 Vidéo prête ({TOTAL_SEC}s).")

    fb, ig, tg, th, tt = captions(theme, q, seed)
    cat = CAT_MAP[theme]
    ref = q["r"]

    # Plus de Telegram pour le quiz quotidien (BC, 4 dec. 2026 : 4 messages par jour
    # sur le canal). Les autres reseaux gardent tout.
    publier("Facebook quiz", fb_reel, video, fb)
    video_url = publier("Hébergement vidéo quiz", upload_video_public, video)
    publier("Instagram quiz", ig_reel, video_url, ig)
    publier("Threads quiz", threads_reel, video_url, th)
    publier("YouTube quiz", yt_upload, video, theme, q, seed)

    try:
        reveal_png = "/tmp/quiz_reveal.png"
        draw_frame(theme, q, "reveal").save(reveal_png)
        pin_title = hook_for(q, seed).replace("📖 ", "")
        pin_desc = (f"{q['q']}\n\nRéponse : {q['o'][q['a']]}\n{q['r']} — "
                    f"Bible Louis Segond 1910.\nLe quiz complet sur labible.app/quiz")
        publier("Pinterest quiz", pinterest_pin, reveal_png, pin_title, pin_desc)
    except Exception as e:
        signaler_echec("Pinterest quiz", f"image de réponse — {type(e).__name__} : {e}")

    # ─── Progression (uniquement apres publication reussie) ───
    # Un theme force est un tir ponctuel : il ne fait pas avancer la rotation.
    if not forced:
        save_json(PROGRESS_FILE, prog)
        print(f"💾 Progression enregistree — prochain thème : "
              f"{ROTATION[prog.get('theme_idx', 0) % len(ROTATION)]}")

    print("✅ Quiz du jour publié.")
    print("\n" + "─" * 56)
    print("TikTok — à publier manuellement, texte à copier :")
    print("─" * 56)
    print(tt)
    print("─" * 56)

    # Derniere instruction : sans echec, silence et run vert ; avec echecs,
    # alerte privee puis sortie en code 1. La progression est deja ecrite
    # au-dessus, et le workflow commite avec `if: ${{ !cancelled() }}`.
    finaliser("quiz")

"""tiktok_court.py : version courte du reel, pour le test TikTok.

Demande de BC (15 dec. 2026, « Faz entao uma versao para o Tiktok para
testar ») : sur TikTok chaque video plafonne vers 500 a 650 vues ; le signal
qui pese le plus est la part des gens qui la regardent jusqu'au bout. Cette
version garde le visuel des reels (faire_reel_doux) mais :
  - le verset et sa reference sont entiers des la premiere image ;
  - pas de carton de cloture ni de fondu : la video boucle proprement ;
  - duree selon la longueur du verset (7 a 14 s au lieu de 21 s) ;
  - piste audio muette : BC ajoute un son de la bibliotheque TikTok.

Elle ne part que dans le canal prive TELEGRAM_SAUVEGARDE, jamais dans le canal
public : BC la reposte a la main sur TikTok, a cote de la version normale, et
on compare les vues. Jamais bloquant : une erreur n'arrete pas la publication.
Le texte biblique n'est pas modifie : le verset, sa reference, LSG 1910.

    envoyer(texte, ref, cat_name)
"""
import hashlib
import math
import os
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from reel_scene import W, H, FPS, PALETTE_DOUCE, _bande, _composer_bande

SORTIE = "tiktok_court.mp4"


def duree_pour(texte):
    """~3 mots par seconde, plus 3 s pour entrer dans le texte ; de 7 a 14 s."""
    mots = len(texte.split())
    return round(max(7.0, min(14.0, 3.0 + mots / 3.0)), 1)


def faire(texte, ref, cat_name, sortie=SORTIE):
    import thematic_meditation as tm
    from bot import FONT_SERIF, FONT_SERIF_BOLD, FONT_SANS
    pal = tm.THEMES[PALETTE_DOUCE.get(cat_name, "paix")]["palette"]
    TOP, BOT, ACC, ACC2, BLANC, SIL = pal
    soir = cat_name == "psaume"
    duree = duree_pour(texte)
    seed = int(hashlib.md5(ref.encode("utf-8")).hexdigest(), 16) % (2 ** 31)
    rng = np.random.default_rng(seed)
    BORD = 80

    fond = tm.gradient_bg(W, H, TOP, BOT)
    d = ImageDraw.Draw(fond)
    d.rounded_rectangle([BORD, BORD, W - BORD, H - BORD], radius=26,
                        outline=tuple(int(c * 0.7) for c in ACC), width=2)

    # verset et pied poses une fois pour toutes dans le fond : ils sont la des
    # la premiere image et ne bougent plus.
    mesure = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    fv, lignes, lh = tm.autosize_font(mesure, f"« {texte.rstrip('.')} »", W - 2 * (BORD + 120),
                                      int((H - 2 * BORD) * 0.55))
    calque = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(calque)
    y = BORD + (H - 2 * BORD) // 2 - lh * len(lignes) // 2 - 40
    for l in lignes:
        x = (W - d.textlength(l, font=fv)) // 2
        d.text((x + 2, y + 2), l, font=fv, fill=tuple(int(c * 0.5) for c in TOP) + (255,))
        d.text((x, y), l, font=fv, fill=BLANC + (255,))
        y += lh
    cx, oy = W // 2, H - BORD - 290
    for i in range(150):
        k = 0.95 * (1 - i / 150) ** 1.2
        d.line([cx - 40 - i, oy - 1, cx - 40 - i, oy + 1], fill=ACC + (int(255 * k),))
        d.line([cx + 40 + i, oy - 1, cx + 40 + i, oy + 1], fill=ACC + (int(255 * k),))
    for dx, r in ((-22, 3), (0, 5), (22, 3)):
        d.ellipse([cx + dx - r, oy - r, cx + dx + r, oy + r], fill=ACC + (255,))
    for taille in range(44, 26, -2):
        fr = ImageFont.truetype(FONT_SERIF_BOLD, taille)
        if d.textlength(ref, font=fr) <= W - 2 * (BORD + 120):
            break
    d.text((cx, H - BORD - 232), ref, font=fr, fill=ACC + (255,), anchor="ms")
    d.text((cx, H - BORD - 190), "LSG 1910", font=ImageFont.truetype(FONT_SERIF, 28), fill=SIL + (255,), anchor="ms")
    d.text((cx, H - BORD - 56), "LaBible.app", font=ImageFont.truetype(FONT_SANS, 28), fill=ACC + (255,), anchor="ms")
    fond = Image.alpha_composite(fond.convert("RGBA"), calque).convert("RGB")
    fond = np.asarray(fond, dtype=np.float32)

    # particules : meme poussiere lumineuse que le reel ; le scintillement a une
    # periode qui tombe juste sur la duree, pour que la boucle ne clignote pas.
    n = 90 if soir else 28
    px = rng.uniform(BORD + 10, W - BORD - 10, n)
    py = rng.uniform(BORD + 10, H - BORD - 10, n)
    haut = H - 2 * BORD - 20
    vit = rng.uniform(4, 14, n)                          # px par seconde, vers le haut
    ph = rng.uniform(0, 2 * math.pi, n)
    tours = rng.integers(2, 6, n)                        # scintillement periodique
    tai = rng.choice([1, 1, 1, 2], n)
    coul = np.array([255, 248, 230], np.float32) * 0.6 + np.array(ACC2, np.float32) * 0.4

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
           "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "64k",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-t", str(duree), "-shortest", "-movflags", "+faststart", sortie]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(int(duree * FPS)):
        t = i / FPS
        cadre = fond.copy()
        yy = (py - vit * t - BORD) % haut + BORD + 10
        ecl = 0.35 + 0.65 * (0.5 + 0.5 * np.sin(ph + 2 * math.pi * tours * t / duree))
        for k in range(n):
            x0, y0, s = int(px[k]), int(yy[k]), int(tai[k])
            zone = cadre[y0:y0 + s + 1, x0:x0 + s + 1]
            zone += (coul - zone) * (ecl[k] * 0.85)
        p.stdin.write(np.clip(cadre, 0, 255).astype(np.uint8).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg a échoué")
    return sortie, duree


def legende(texte, ref):
    """Texte a coller dans TikTok : le verset, sa reference, quelques hashtags."""
    tags = "#Bible #VersetDuJour #ParoleDeDieu #Foi #Jésus"
    return f"« {texte.rstrip()} »\n{ref} (LSG 1910)\n\n{tags}"


def envoyer_fichier(chemin, legende_):
    """Video et legende vers le canal prive TELEGRAM_SAUVEGARDE (jamais le canal public)."""
    import requests
    from youtube_garde import canal_archive
    canal = canal_archive()
    jeton = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not (canal and jeton):
        print("⏭️  TikTok : pas de canal de sauvegarde")
        return False
    import time
    for essai in range(1, 4):                    # l'envoi coupe parfois en route (25 dec. 2026)
        try:
            with open(chemin, "rb") as f:
                r = requests.post(f"https://api.telegram.org/bot{jeton}/sendVideo",
                                  data={"chat_id": canal, "caption": ("tk\n\n" + legende_)[:1024],   # « tk » : reperer les envois TikTok (BC, 18 dec.)
                                        "supports_streaming": True},
                                  files={"video": f}, timeout=300)
            break
        except requests.RequestException as e:
            print(f"⚠️  TikTok, essai {essai} : {type(e).__name__}")
            if essai == 3:
                raise
            time.sleep(20 * essai)
    if r.status_code == 200:
        print(f"✅ Version TikTok envoyee au canal prive : {chemin}")
        return True
    print(f"::warning::Version TikTok : HTTP {r.status_code} {r.text[:150]}")
    return False


def envoyer(texte, ref, cat_name):
    try:
        from youtube_garde import canal_archive
        if not (canal_archive() and os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()):
            print("⏭️  TikTok court : pas de canal de sauvegarde")
            return
        chemin, duree = faire(texte, ref, cat_name)
        envoyer_fichier(chemin, legende(texte, ref))   # legende prete a coller (BC, 15 dec.)
    except Exception as e:
        print(f"::warning::TikTok court en panne ({type(e).__name__} : {e})")

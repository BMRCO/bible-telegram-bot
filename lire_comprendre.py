#!/usr/bin/env python3
"""
LaBible.app : serie « Lire et comprendre la Bible » (idee de BC, 27 nov. 2026).

Un episode de 40 a 90 s explique un detail concret du texte et montre ou il
se trouve, pour que la personne ouvre sa Bible et suive.

Format (BC, 1er dec. 2026, d'apres sa propre version de l'episode 1) :
- un titre court par partie, en haut, sur l'image (« David parle de Dieu »...) ;
- une grande image filmee (Pixabay) choisie pour chaque verset ;
- le passage commente en grand, aligne a gauche, la partie expliquee en dore ;
- la phrase dite par la voix, en sous-titre lisible ;
- une question « Pour reflechir » a la fin ;
- « Lire le passage » et le logo LaBible.app pour finir.

Le texte biblique vient toujours de bible/lsg1910.json (clean_text, « Éternel »
accentue) ; un « extrait » doit s'y trouver tel quel, et chaque passage
surligne aussi : sinon l'episode s'arrete avant toute video.

Voix : « LaBible.app Lecteur grave » (HeyGen) si HEYGEN_API_KEY est presente,
sinon la voix habituelle. Jamais deux voix dans un meme episode.

Usage : python lire_comprendre.py <id episode>   (ESSAI : rien n'est publie)
"""
import json
import os
import re
import subprocess
import sys
import unicodedata

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from bot import clean_text, strip_rubric, BOOK_NAME_MAP
import psaume_meditation as pm

W, H, FPS = 1080, 1920, 30
HAUT_IMAGE = 1000                     # hauteur de la zone filmee
MARGE = 80
# Zones couvertes par l'interface de TikTok, des Reels et des Shorts (nom,
# legende, boutons) : rien d'important dans les 380 px du bas ni a droite.
ZONE_BAS = 380
LARG = W - MARGE - 150
FOND = (11, 17, 15)
OR = (235, 196, 96)
BLANC = (242, 238, 228)
GRIS = (170, 174, 168)
SERIF = "fonts/EBGaramond-Regular.ttf"
SERIF_IT = "fonts/EBGaramond-Italic.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SANS_GRAS = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
LOGO = "assets/logo-labible.png"
EPISODES = "lire_comprendre.json"
SORTIE = "echantillons"
TEST_LOCAL = os.environ.get("TEST_LOCAL") == "1"   # sans voix ni reseau


def norm(s):
    s = s.replace("’", "'").replace(" ", " ").replace(" ", " ")
    return unicodedata.normalize("NFC", s).lower()


# ─── Texte biblique ──────────────────────────────────────────────────────────
_BIBLE = None


def verset(ref):
    """« Psaumes 23:4 » ou « Hébreux 1:1-2 » -> texte LSG 1910 mis en forme par
    clean_text. Plusieurs versets : textes bruts mis bout a bout, puis une seule
    mise en forme (comme FORCE_REF dans bot.py), pour que la phrase reste entiere."""
    global _BIBLE
    if _BIBLE is None:
        _BIBLE = json.load(open("bible/lsg1910.json", encoding="utf-8"))["verses"]
    m = re.match(r"^(.+?) (\d+):(\d+)(?:-(\d+))?$", ref)
    if not m:
        raise ValueError(f"reference illisible : {ref}")
    livre, ch, v1 = m.group(1), int(m.group(2)), int(m.group(3))
    v2 = int(m.group(4)) if m.group(4) else v1
    livre = BOOK_NAME_MAP.get(livre, livre)
    morceaux = []
    for v in range(v1, v2 + 1):
        x = next((x for x in _BIBLE if x["book_name"] == livre and x["chapter"] == ch
                  and x["verse"] == v), None)
        if x is None:
            raise ValueError(f"verset introuvable : {livre} {ch}:{v}")
        morceaux.append(x["text"])
    return clean_text(strip_rubric(" ".join(morceaux)))


def extrait_exact(texte, extrait):
    """Le passage tel qu'il est ecrit dans le verset ; erreur s'il n'y est pas."""
    i = norm(texte).find(norm(extrait))
    if i < 0:
        raise ValueError(f"« {extrait} » n'est pas dans : {texte}")
    return texte[i:i + len(extrait)]


def spans(texte, passages):
    """Positions des passages a surligner ; erreur si l'un manque."""
    t = norm(texte)
    out = []
    for p in passages:
        i = t.find(norm(p))
        if i < 0:
            raise ValueError(f"« {p} » n'est pas dans : {texte}")
        out.append((i, i + len(p)))
    return out


def texte_du_segment(seg):
    """(reference, texte affiche, zones dorees) ou None pour une partie sans verset."""
    if not seg.get("verset"):
        return None
    texte = verset(seg["verset"])
    if seg.get("extrait"):
        texte = extrait_exact(texte, seg["extrait"])
    return seg["verset"], texte, spans(texte, seg.get("surligne", []))


# ─── Calques ─────────────────────────────────────────────────────────────────
def police(chemin, taille):
    return ImageFont.truetype(chemin, taille)


def mots_avec_or(texte, zones):
    """[(mot, en_or)] : un mot est dore s'il touche une zone surlignee."""
    out = []
    for m in re.finditer(r"\S+", texte):
        mot = m.group()
        dore = any(a < m.end() and m.start() < b for a, b in zones)
        # ponctuation francaise jamais seule en debut de ligne, guillemet
        # ouvrant jamais seul en fin de ligne : espace insecable
        if out and re.fullmatch(r"[;:!?»]+", mot):
            out[-1] = (out[-1][0] + " " + mot, out[-1][1])
            continue
        if out and out[-1][0] == "«":
            out[-1] = ("« " + mot, dore or out[-1][1])
            continue
        out.append((mot, dore))
    return out


def composer_lignes(d, mots, f, largeur):
    lignes, cur, lc = [], [], 0
    esp = d.textlength(" ", font=f)
    for mot, dore in mots:
        lm = d.textlength(mot, font=f)
        if cur and lc + esp + lm > largeur:
            lignes.append(cur)
            cur, lc = [], 0
        cur.append((mot, dore, lm))
        lc += (esp if len(cur) > 1 else 0) + lm
    if cur:
        lignes.append(cur)
    return lignes, esp


def lignes_simples(d, texte, f, largeur):
    return [" ".join(m for m, _, _ in l) for l in composer_lignes(d, [(m, False) for m in texte.split()], f, largeur)[0]]


def ombre(d, xy, texte, f, coul, decal=3):
    d.text((xy[0] + decal, xy[1] + decal), texte, font=f, fill=(0, 0, 0, 190))
    d.text(xy, texte, font=f, fill=coul)


def calque(seg, ep):
    """Image RGBA plein cadre : titre de la partie sur l'image, passage, sous-titre."""
    px = np.zeros((H, W, 4), dtype=np.uint8)
    px[..., :3] = FOND
    alpha = np.zeros(H, dtype=np.float32)
    y0 = HAUT_IMAGE - 320
    alpha[y0:HAUT_IMAGE] = np.linspace(0, 1, HAUT_IMAGE - y0) ** 1.5
    alpha[HAUT_IMAGE:] = 1
    alpha[:420] = np.maximum(alpha[:420], 0.82 * (1 - np.linspace(0, 1, 420)) ** 0.9)
    px[..., 3] = (alpha[:, None] * 255).astype(np.uint8)
    im = Image.fromarray(px, "RGBA")
    d = ImageDraw.Draw(im)

    # en haut : la serie, puis le titre de la partie, en grand
    ombre(d, (MARGE, 96), ep.get("serie", "LIRE ET COMPRENDRE LA BIBLE"), police(SANS_GRAS, 30), OR + (255,), 2)
    titre = seg.get("titre") or ep.get("titre_court", "")
    ft = police(SERIF, 76)
    y = 150
    for l in lignes_simples(d, titre, ft, LARG)[:2]:
        ombre(d, (MARGE, y), l, ft, BLANC + (255,))
        y += 90

    # sous l'image : le passage, ou la question, ou la formule en grand
    y = HAUT_IMAGE - 70
    st = seg["legende"] if "legende" in seg else seg["voix"]
    fs = police(SANS, 40)
    ls = lignes_simples(d, st, fs, LARG)[:3]
    bas_texte = H - ZONE_BAS - 54 * len(ls) - 40   # le sous-titre est juste dessous
    if seg.get("grand"):
        for taille in range(140, 60, -4):     # la formule tient toujours en largeur
            f = police(SERIF, taille)
            if d.textlength(seg["grand"], font=f) <= LARG:
                break
        d.text((MARGE, y + 40), seg["grand"], font=f, fill=OR + (255,))
        if seg.get("sous_grand"):
            d.text((MARGE, y + 230), seg["sous_grand"], font=police(SERIF_IT, 56), fill=BLANC + (255,))
    else:
        tds = texte_du_segment(seg)
        if seg.get("question"):
            d.text((MARGE, y), "POUR RÉFLÉCHIR", font=police(SANS_GRAS, 32), fill=OR + (255,))
            fq = police(SERIF, 62)
            yy = y + 70
            for l in lignes_simples(d, seg["question"], fq, LARG)[:3]:
                d.text((MARGE, yy), l, font=fq, fill=BLANC + (255,))
                yy += 78
            y = yy + 24
        if tds:
            ref, texte, zones = tds
            d.text((MARGE, y), ref.upper(), font=police(SANS_GRAS, 32), fill=OR + (255,))
            d.line([MARGE, y + 52, MARGE + 90, y + 52], fill=OR + (200,), width=3)
            mots = mots_avec_or(f"« {texte} »", [(a + 2, b + 2) for a, b in zones])
            haut_dispo = bas_texte - (y + 80)
            for taille in range(90, 40, -2):
                f = police(SERIF, taille)
                lignes, esp = composer_lignes(d, mots, f, LARG)
                pas = int(taille * 1.25)
                if len(lignes) * pas <= haut_dispo:
                    break
            yy = y + 80
            for ligne in lignes:
                x = MARGE
                for k, (mot, dore, lm) in enumerate(ligne):
                    d.text((x, yy), mot, font=f, fill=(OR if dore else BLANC) + (255,))
                    if dore and any(z[1] - z[0] < len(texte) for z in zones):
                        suite = k + 1 < len(ligne) and ligne[k + 1][1]
                        fin_trait = x + lm + (esp if suite else 0)
                        d.line([x, yy + int(taille * 1.08), fin_trait, yy + int(taille * 1.08)],
                               fill=OR + (150,), width=3)
                    x += lm + esp
                yy += pas

    # sous-titre : la phrase de la voix, lisible sur telephone
    ys = H - ZONE_BAS - 54 * len(ls)
    for l in ls:
        d.text((MARGE, ys), l, font=fs, fill=GRIS + (255,))
        ys += 54
    d.text((MARGE, H - 110), "LaBible.app", font=police(SANS_GRAS, 30), fill=OR + (230,))
    d.text((MARGE + 205, H - 108), "· Louis Segond 1910", font=police(SANS, 28), fill=GRIS + (220,))
    return im


def carte_finale(ep):
    """« Lire le passage », la reference, et le logo LaBible.app (BC, 1er dec. 2026)."""
    im = Image.new("RGB", (W, H), FOND)
    d = ImageDraw.Draw(im)

    def centre(y, texte, f, coul):
        d.text(((W - d.textlength(texte, font=f)) // 2, y), texte, font=f, fill=coul)

    centre(520, "Lire le passage", police(SERIF, 92), BLANC)
    centre(650, ep["reference_finale"], police(SERIF, 84), OR)
    centre(770, "Louis Segond 1910", police(SERIF_IT, 50), GRIS)
    if os.path.exists(LOGO):
        logo = Image.open(LOGO).convert("RGBA").resize((420, 420), Image.LANCZOS)
        im.paste(logo, ((W - 420) // 2, 880), logo)
    centre(1320, "LaBible.app", police(SERIF, 104), OR)
    centre(1460, "La Bible gratuite, sans publicité", police(SANS, 36), GRIS)
    return im


# ─── Son ─────────────────────────────────────────────────────────────────────
HEYGEN = False


def choisir_voix(dossier):
    """HeyGen « Lecteur grave » si la cle est la et qu'un essai passe ; sinon voix habituelle."""
    global HEYGEN
    if TEST_LOCAL or not os.environ.get("HEYGEN_API_KEY") or os.environ.get("SANS_HEYGEN") == "1":
        pm.MOTEUR = "edge"
        print("🎙️  Voix habituelle (aucun credit HeyGen depense)")
        return
    import compilation_audio as ca
    ca.HEYGEN_VITESSE = 0.95
    try:
        ca.synthese_heygen("L'Éternel est mon berger.", os.path.join(dossier, "essai_voix"))
        HEYGEN = True
        print("🎙️  Voix : LaBible.app Lecteur grave (HeyGen)")
    except Exception as e:
        pm.MOTEUR = "edge"
        print(f"⚠️  HeyGen indisponible ({e}) : voix habituelle")


def references_dites(texte):
    """« Jean 3:16 » est lu « Jean 3 heures 16 » par les voix (signale par BC,
    3 dec. 2026). Pour la voix seulement, une reference se dit avec ses mots :
    « 3:16-17 » -> « chapitre 3, versets 16 a 17 », « 3:16 » -> « chapitre 3,
    verset 16 ». Le texte affiche ne change pas."""
    import re
    texte = re.sub(r"\b(\d+):(\d+)-(\d+)\b", r"chapitre \1, versets \2 à \3", texte)
    return re.sub(r"\b(\d+):(\d+)\b", r"chapitre \1, verset \2", texte)


def voix(texte, base):
    texte = references_dites(texte)
    if TEST_LOCAL:
        return np.zeros(int(pm.SR * max(1.5, len(texte.split()) * 0.36)), dtype=np.float32)
    if HEYGEN:
        import compilation_audio as ca
        return ca.synthese_heygen(texte, base)
    return pm.synthese(pm.texte_a_lire(texte), base)


def ecrire_wav(sig, chemin):
    import wave
    with wave.open(chemin, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(pm.SR)
        w.writeframes((np.clip(sig, -1, 1) * 32767).astype(np.int16).tobytes())


# ─── Video ───────────────────────────────────────────────────────────────────
def est_image(url):
    """Tableau ou photo fixe (Wikimedia Commons...) plutot qu'une video."""
    base = url.split("?")[0].lower()
    return base.endswith((".jpg", ".jpeg", ".png", ".webp"))


def telecharger(url, dossier):
    nom = os.path.join(dossier, "src_" + re.sub(r"[^0-9a-zA-Z_.]", "_", url.split("?")[0].split("/")[-1]))
    if not url.startswith("http"):        # image deja dans le depot (assets/...)
        return url
    if TEST_LOCAL:
        if not os.path.exists(nom):
            teinte = abs(hash(url)) % 360
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                            f"testsrc2=s=1920x1080:r=30:d=12,hue=h={teinte}", nom], check=True)
        return nom
    if not os.path.exists(nom):
        import requests
        # Wikimedia demande un User-Agent qui dit qui telecharge
        ua = ("LaBibleApp/1.0 (https://labible.app; bot de publication)"
              if "wikimedia.org" in url else "Mozilla/5.0")
        r = requests.get(url, timeout=120, headers={"User-Agent": ua})
        r.raise_for_status()
        open(nom, "wb").write(r.content)
    return nom


def segment(i, seg, ep, dossier, duree, noir=True):
    """Un fichier par segment : video recadree en haut, calque, fondu d'entree
    (depuis le noir si `noir`, sinon le fondu enchaine se fait au montage)."""
    src = telecharger(seg["video"], dossier)
    cal = os.path.join(dossier, f"cal{i:02d}.png")
    calque(seg, ep).save(cal)
    tmp, out = os.path.join(dossier, f"seg{i:02d}.tmp.mp4"), os.path.join(dossier, f"seg{i:02d}.mp4")
    debut = float(seg.get("debut", 0))
    fond = f"0x{FOND[0]:02x}{FOND[1]:02x}{FOND[2]:02x}"
    image = est_image(seg["video"])
    if image:
        # Tableau : lent travelling horizontal, sens alterne d'un plan a l'autre ;
        # « cadre » (0 a 1) choisit la zone du tableau, 0.5 = centre
        c = float(seg.get("cadre", 0.5))
        a, b = (c - 0.12, c + 0.12) if i % 2 == 0 else (c + 0.12, c - 0.12)
        a, b = max(0.0, min(1.0, a)), max(0.0, min(1.0, b))
        zoom = float(seg.get("zoom", 1.25))
        fc0 = (f"[0:v]scale={int(W * zoom)}:{int(HAUT_IMAGE * zoom)}:force_original_aspect_ratio=increase,"
               f"crop={W}:{HAUT_IMAGE}:x='(iw-ow)*({a}+({b - a})*t/{duree:.3f})':y='(ih-oh)/2',"
               f"fps={FPS},setsar=1,pad={W}:{H}:0:0:color={fond}[v];")
    else:
        # Un plan anime ne recommence jamais (BC, 4 dec. 2026 : « não acaba bem,
        # recomeça ») : s'il est plus court que la voix, il ralentit un peu (au plus
        # 1,4 fois), puis s'arrete sur sa derniere image.
        try:
            lg = float(subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src],
                capture_output=True, text=True, check=True).stdout.strip()) - debut
        except Exception:
            lg = duree
        lent = min(max(duree / lg, 1.0), 1.4) if lg > 0 else 1.0
        reste = max(0.0, duree - lg * lent) + 0.5
        fc0 = (f"[0:v]setpts=PTS*{lent:.4f},tpad=stop_mode=clone:stop_duration={reste:.3f},"
               f"scale={W}:{HAUT_IMAGE}:force_original_aspect_ratio=increase,"
               f"crop={W}:{HAUT_IMAGE},fps={FPS},setsar=1,pad={W}:{H}:0:0:color={fond}[v];")
    fc = (fc0 +
          f"[1:v]format=rgba,fade=t=in:st=0:d=0.45:alpha=1[c];"
          f"[v][c]overlay=0:0" + (f",fade=t=in:st=0:d=0.35:color={fond}" if noir else "")
          + ",format=yuv420p[o]")
    entree = (["-loop", "1", "-framerate", str(FPS), "-i", src] if image
              else ["-ss", str(debut), "-i", src])
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin",
                    *entree, "-loop", "1", "-i", cal,
                    "-filter_complex", fc, "-map", "[o]", "-t", f"{duree:.3f}", "-an",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS), tmp],
                   check=True)
    os.replace(tmp, out)
    return out


def fin_video(ep, dossier, duree=4.0, noir=True):
    png = os.path.join(dossier, "fin.png")
    carte_finale(ep).save(png)
    out = os.path.join(dossier, "seg99.mp4")
    fondu = ",fade=t=in:d=0.6" if noir else ""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-framerate", str(FPS),
                    "-i", png, "-vf", f"format=yuv420p,loop=-1:1,trim=duration={duree}{fondu}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS),
                    "-pix_fmt", "yuv420p", out], check=True)
    return out


def musique(ep, dossier, duree):
    """Fond musical libre de Content ID (CC0, OpenGameArt), tres bas sous la
    voix, avec fondus d'entree et de sortie. None si indisponible."""
    nom = ep.get("musique")
    if not nom or TEST_LOCAL:
        return None
    try:
        import requests
        import compilation_audio as ca
        src = os.path.join(dossier, "musique_" + nom)
        r = requests.get(ca.OGA + nom, timeout=120, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        open(src, "wb").write(r.content)
        out = os.path.join(dossier, "musique.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-stream_loop", "-1",
                        "-i", src, "-t", f"{duree:.3f}", "-af",
                        f"{ca.MUSIQUE_FILTRE},volume={ep.get('volume_musique', 0.22)},"
                        f"afade=t=in:d=2,afade=t=out:st={max(0, duree - 3):.3f}:d=3,"
                        f"aformat=sample_rates=48000:channel_layouts=stereo", out], check=True)
        return out
    except Exception as e:
        print(f"⚠️  Musique indisponible ({e}) : voix seule")
        return None


def produire(ep):
    dossier = os.path.join("travail_lc", ep["id"])
    os.makedirs(dossier, exist_ok=True)
    for s in ep["segments"]:          # verifier tout le texte avant la moindre video
        texte_du_segment(s)
    choisir_voix(dossier)
    pm.DEBIT_VOIX = ep.get("debit", "+0%")
    # fondu enchaine entre les plans : chaque plan dure T de plus, et le plan
    # suivant commence pendant ce supplement ; la voix garde son calage
    T = float(ep.get("transition", 0))
    pistes, fichiers, durees = [], [], []
    blanc_avant, blanc_apres = 0.2, 0.5
    for i, s in enumerate(ep["segments"]):
        v = voix(s["voix"], os.path.join(dossier, f"v{i:02d}"))
        sig = np.concatenate([np.zeros(int(pm.SR * blanc_avant), np.float32), v,
                              np.zeros(int(pm.SR * blanc_apres), np.float32)])
        n = int(round(len(sig) / pm.SR * FPS))           # duree calee sur une image entiere
        sig = np.pad(sig, (0, max(0, int(n / FPS * pm.SR) - len(sig))))[: int(n / FPS * pm.SR)]
        pistes.append(sig)
        durees.append(n / FPS)
        fichiers.append(segment(i, s, ep, dossier, n / FPS + T, noir=(T == 0 or i == 0)))
        print(f"  segment {i + 1}/{len(ep['segments'])} : {n / FPS:.1f} s")
    fichiers.append(fin_video(ep, dossier, noir=(T == 0)))
    durees.append(4.0)
    pistes.append(np.zeros(int(pm.SR * 4.0), np.float32))
    wav = os.path.join(dossier, "voix.wav")
    ecrire_wav(np.concatenate(pistes), wav)
    muet = os.path.join(dossier, "muet.mp4")
    if T > 0:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-nostdin"]
        for f in fichiers:
            cmd += ["-i", f]
        fc, prec, t = "", "[0:v]", 0.0
        for k in range(1, len(fichiers)):
            t += durees[k - 1]
            fc += (f"{prec}[{k}:v]xfade=transition={ep.get('style_transition', 'fade')}:"
                   f"duration={T}:offset={t:.3f}[x{k}];")
            prec = f"[x{k}]"
        subprocess.run(cmd + ["-filter_complex", fc.rstrip(";"), "-map", prec, "-an",
                              "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                              "-r", str(FPS), "-pix_fmt", "yuv420p", muet], check=True)
    else:
        liste = os.path.join(dossier, "liste.txt")
        open(liste, "w").write("".join(f"file '{os.path.abspath(f)}'\n" for f in fichiers))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                        "-i", liste, "-c", "copy", muet], check=True)
    os.makedirs(SORTIE, exist_ok=True)
    final = os.path.join(SORTIE, f"{ep.get('prefixe', 'lire')}_{ep['id']}.mp4")
    dur = len(np.concatenate(pistes)) / pm.SR
    fond = musique(ep, dossier, dur)
    if fond:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", muet, "-i", wav, "-i", fond,
                        "-filter_complex",
                        "[1:a]aformat=sample_rates=48000:channel_layouts=stereo[v];"
                        "[v][2:a]amix=inputs=2:duration=first:normalize=0[a]",
                        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                        "-shortest", "-movflags", "+faststart", final], check=True)
    else:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", muet, "-i", wav,
                        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                        "-shortest", "-movflags", "+faststart", final], check=True)
    print(f"✅ Episode {ep['id']} : {final} ({dur:.0f} s)")
    return final


# ─── Publication (seulement une video approuvee par BC) ───────────────────────
def lien_passage(ep):
    import bot
    return bot.parse_ref_to_chapter_url(ep["reference_finale"].split("-")[0])


def legende(ep, reseau):
    pub, url = ep["publication"], lien_passage(ep)
    texte, tags = pub["texte"].strip(), pub["hashtags"]
    if reseau == "ig":
        return f"{texte}\n\n📖 Lire le passage sur LaBible.app : lien en bio\n\n{tags}"
    if reseau == "threads":
        # Threads : 500 caracteres. Un passage long est coupe a un mot avec « … »,
        # la reference et le lien restent entiers (10 dec. 2026 : le lien etait coupe)
        s = f"{texte}\n\n📖 {url}"
        if len(s) > 490:
            corps, sep, fin = texte.rpartition("\n\n")
            if not sep:
                corps, fin = texte, ""
            queue = (f"\n\n{fin}" if fin else "") + f"\n\n📖 {url}"
            place = 490 - len(queue) - 3
            corps = corps[:place].rsplit(" ", 1)[0].rstrip(" ,;:") + "… »"
            s = corps + queue
        return s
    if reseau == "telegram":
        import html
        return (f"<b>{ep.get('nom_serie', 'Lire et comprendre la Bible')}</b>\n\n{html.escape(texte)}\n\n"
                f"📖 {url}\n\n{tags}")[:1000]
    if reseau == "youtube":
        return (f"{texte}\n\n📖 Lire le passage : {url}\n"
                f"📱 La Bible complète, gratuite et sans publicité : https://labible.app\n\n"
                f"{ep.get('nom_serie', 'Lire et comprendre la Bible')} · Louis Segond 1910\n"
                f"{'' if ep.get('longue') else '#Shorts '}{tags}")
    return (f"{texte}\n\n📖 Lire le passage : {url}\n"
            f"📱 La Bible gratuite, sans publicité : https://labible.app\n\n{tags}")


def publier_episode(ep, video):
    import bot
    from bot import publier
    pub = ep["publication"]
    ref = ep["reference_finale"]

    def youtube():
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        from youtube_garde import verifier_chaine
        creds = Credentials(token=None, refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
                            client_id=os.environ["YOUTUBE_CLIENT_ID"],
                            client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
                            token_uri="https://oauth2.googleapis.com/token", scopes=None)
        creds.refresh(Request())
        yt = build("youtube", "v3", credentials=creds)
        verifier_chaine(yt)
        body = {"snippet": {"title": pub["titre_youtube"][:100], "description": legende(ep, "youtube"),
                            "tags": pub.get("tags", []) + ["Bible", "Louis Segond", "LSG1910"] + ([] if ep.get("longue") else ["Shorts"]),
                            "categoryId": "22", "defaultLanguage": "fr"},
                "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
        vid = yt.videos().insert(part="snippet,status", body=__import__("youtube_garde").hashtags_youtube(body), media_body=MediaFileUpload(
            ep.get("video_youtube", video), mimetype="video/mp4", resumable=True)).execute()["id"]
        print(f"✅ YouTube : https://youtube.com/shorts/{vid}")
        import yt_playlists
        yt_playlists.ranger(yt, vid, ep.get("playlist", "lire_comprendre"))
        return vid

    if os.environ.get("SEULEMENT_DAILYMOTION") == "1":
        # reprise sur Dailymotion seul (essai ou envoi rate)
        return envoyer_dailymotion(ep, video)
    if os.environ.get("SEULEMENT_TELEGRAM") == "1":
        # envoi Telegram seul (BC, 11 dec. 2026 : priere deja publiee ailleurs)
        publier("Telegram", bot.send_video, video, legende(ep, "telegram"), ref)
        return None
    vid = publier(f"YouTube {ep.get('nom_serie', 'Lire et comprendre')}", youtube)
    if os.environ.get("SEULEMENT_YOUTUBE") == "1":
        # reprise d'un envoi YouTube rate (quota) : les autres reseaux ont deja publie
        registre = ep.get("registre", "lire_publies.json")
        publies = json.load(open(registre)) if os.path.exists(registre) else {}
        publies[ep["id"]] = {"youtube": vid}
        json.dump(publies, open(registre, "w"), ensure_ascii=False, indent=1)
        return vid
    if vid:
        # Note tout de suite : si un reseau suivant bloque le run, la video n'est
        # pas republiee le lendemain (27 dec. 2026, Telegram fige).
        registre = ep.get("registre", "lire_publies.json")
        publies = json.load(open(registre)) if os.path.exists(registre) else {}
        publies[ep["id"]] = {"youtube": vid}
        json.dump(publies, open(registre, "w"), ensure_ascii=False, indent=1)
    # les fonctions Reel de bot.py prennent leur legende dans social_caption
    bot.social_caption = lambda r, t, c, cn, url=None, reseau="fb": legende(ep, reseau)
    cat = {"emoji": "📖", "tag": "#Bible"}
    lien = lien_passage(ep)
    # Reel Facebook : 90 s au plus (API Reels). Plus long (Zacharie, Anne...) :
    # pas de Facebook, sans echec (BC, 21 dec. 2026).
    import dailymotion
    yt_url = f"https://youtu.be/{vid}" if vid else None
    if dailymotion.duree(video) > 90:
        # Reel Facebook : 90 s au plus. Plus long : publication avec le lien
        # YouTube (BC, 25 dec. 2026 : « manda sempre para todas »).
        if yt_url:
            publier("Facebook lien", bot.post_lien_facebook, legende(ep, "fb"), yt_url)
        else:
            print("ℹ️  Facebook saute : video de plus de 90 s et pas de lien YouTube")
    else:
        publier("Facebook reel", bot.post_reel_to_facebook, video, ref, "", cat, "lire", lien)
    # Video longue : copie allegee pour Instagram (hebergement limite a 100 Mo)
    # et TikTok (50 Mo par l'API Telegram) ; Threads refuse plus de 5 minutes.
    leger = version_legere(video) if os.path.getsize(video) > 90 * 1024 * 1024 else video
    couverture = None                  # video 16:9 : couverture verticale (BC, 25 dec. 2026)
    try:
        import couverture_ig
        couverture = couverture_ig.pour_episode(ep, video)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Couverture Instagram : {type(e).__name__} : {e}")
    publier("Instagram reel", bot.post_reel_to_instagram, leger, ref, "", cat, "lire", lien,
            couverture=couverture)
    if dailymotion.duree(video) > 295:
        if yt_url:
            publier("Threads lien", bot.post_lien_threads, legende(ep, "threads"), yt_url)
    else:
        publier("Threads reel", bot.post_reel_to_threads, video, ref, "", cat, "lire", lien)
    envoyer_autres(ep, leger, vid)
    envoyer_dailymotion(ep, ep.get("video_youtube", video))
    registre = ep.get("registre", "lire_publies.json")
    publies = json.load(open(registre)) if os.path.exists(registre) else {}
    publies[ep["id"]] = {"youtube": vid}
    json.dump(publies, open(registre, "w"), ensure_ascii=False, indent=1)
    return vid


def version_legere(video):
    """Copie 720p de moins de 48 Mo ; l'original si ffmpeg echoue."""
    import subprocess
    import dailymotion
    sortie = "/tmp/version_legere.mp4"
    debit = int(45 * 8 * 1024 * 1024 / dailymotion.duree(video) / 1000) - 96
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", video,
                        "-vf", "scale=-2:720", "-c:v", "libx264", "-preset", "fast",
                        "-b:v", f"{debit}k", "-maxrate", f"{debit}k", "-bufsize", f"{debit * 2}k",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k",
                        "-movflags", "+faststart", sortie])
    return sortie if r.returncode == 0 else video


def envoyer_autres(ep, video, vid):
    """Pinterest et TikTok : chaque video va sur toutes les plateformes (BC,
    25 dec. 2026 : « manda sempre para todas ») ; Telegram seulement si la serie
    y est prevue (ep["telegram"]).

    Telegram : l'API des bots refuse les fichiers de plus de 50 Mo ; au-dela,
    le message porte le lien YouTube. TikTok : version deposee sur le canal
    prive d'archives (« tk »), BC la publie a la main.
    """
    import bot
    from bot import publier
    ref = ep["reference_finale"]
    yt_url = f"https://youtu.be/{vid}" if vid else None
    if not ep.get("telegram", False):      # BC, 31 dec. 2026 : le canal ne garde que le verset du matin et une information par semaine
        # Telegram allege (4 envois par jour) : BC l'a rappele le 25 dec. 2026,
        # « toutes les plateformes » ne vaut pas pour Telegram.
        print("ℹ️  Telegram : pas pour cette serie")
    elif os.path.getsize(video) < 49 * 1024 * 1024:
        publier("Telegram", bot.send_video, video, legende(ep, "telegram"), ref)
    elif yt_url:
        publier("Telegram", bot.send_message, legende(ep, "telegram") + f"\n\n▶️ {yt_url}")
    publier("Pinterest vidéo", bot.post_video_to_pinterest, video,
            ep["publication"]["titre_youtube"], legende(ep, "pinterest"), lien_passage(ep))
    if ep.get("tiktok") is False:     # la serie depose sa propre version TikTok
        return
    try:
        import tiktok_court
        tiktok_court.envoyer_fichier(video, legende(ep, "ig").replace(
            "📖 Lire le passage sur LaBible.app : lien en bio\n\n", ""))
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  TikTok : {e}")


def envoyer_dailymotion(ep, video):
    """Copie du Short sur Dailymotion (BC, 21 dec. 2026 : prieres, Comment prier,
    series). Sautee sans cle ; un echec n'empeche rien d'autre."""
    import dailymotion
    from bot import publier
    if not dailymotion.actif():
        return None
    pub = ep["publication"]
    import yt_playlists
    nom = yt_playlists.PLAYLISTS.get(ep.get("playlist", "lire_comprendre"))
    return publier(f"Dailymotion {ep.get('nom_serie', 'Lire et comprendre')}", dailymotion.envoyer,
                   video, pub["titre_youtube"], legende(ep, "dailymotion"),
                   pub.get("tags", []) + ["Bible", "Louis Segond", "LSG1910"], nom)


def main():
    eps = json.load(open(EPISODES, encoding="utf-8"))
    if len(sys.argv) > 2 and sys.argv[1] == "--suivant":
        # Creneau quotidien d'une serie (ex. apprendre.yml a 13:15) : premier
        # episode de la serie approuve par BC (« approuve »: true) et pas encore
        # publie. N'affiche rien s'il n'y en a pas : le creneau passe son tour.
        for e in eps:
            if e.get("prefixe", "lire") != sys.argv[2] or not e.get("approuve"):
                continue
            registre = e.get("registre", "lire_publies.json")
            publies = json.load(open(registre)) if os.path.exists(registre) else {}
            if e["id"] not in publies:
                print(e["id"])
                return
        return
    if len(sys.argv) > 3 and sys.argv[1] == "--publier":
        ep = next(e for e in eps if e["id"] == sys.argv[2])
        publier_episode(ep, sys.argv[3])
        return
    cid = (sys.argv[1] if len(sys.argv) > 1 else "").strip() or eps[0]["id"]
    ep = next(e for e in eps if e["id"] == cid)
    final = produire(ep)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", final, "-vf",
                    "fps=1/5,scale=270:-1,tile=6x2", "-frames:v", "1",
                    os.path.join(SORTIE, f"{ep.get('prefixe', 'lire')}_{ep['id']}_planche.jpg")], check=True)


if __name__ == "__main__":
    main()

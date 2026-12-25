"""
genealogie.py : « La généalogie de Jésus-Christ » (Matthieu 1:1-17).

Demande de BC (6 dec. 2026) : un enseignement par le texte seul. Matthieu 1:1-17
lu tel qu'il est ecrit (LSG 1910), avec une echelle des generations : chaque nom
s'allume au moment ou il est lu, en trois periodes, comme le verset 17 les
nomme. Aucune explication ajoutee.

Usage :
  python genealogie.py --essai                 -> rendu seul dans echantillons/
  python genealogie.py --publier video.mp4     -> publie la video approuvee

BC a approuve l'essai du 6 dec. 2026 (« pode aparecer véspera de Natal ») :
publiee le 24 decembre 2026. Jamais le mot « Noël » (regle de BC).
Facebook refuse les reels de plus de 90 s : YouTube, Instagram et Threads
seulement (ONLY_PLATFORM dans le workflow) ; pas sur Telegram (4 par jour).
"""
import os
import re
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

import lire_comprendre as lc
import compilation_audio as ca

W, H = 1080, 1920
SORTIE = "echantillons"
DOSSIER = "travail_genealogie"

# Les trois periodes, avec les mots du verset 17 ; les noms dans l'ordre du texte.
PERIODES = [
    ("DEPUIS ABRAHAM JUSQU'À DAVID",
     ["Abraham", "Isaac", "Jacob", "Juda", "Pharès", "Esrom", "Aram", "Aminadab",
      "Naasson", "Salmon", "Boaz", "Obed", "Isaï", "David"]),
    ("DEPUIS DAVID JUSQU'À LA DÉPORTATION",
     ["Salomon", "Roboam", "Abia", "Asa", "Josaphat", "Joram", "Ozias", "Joatham",
      "Achaz", "Ezéchias", "Manassé", "Amon", "Josias", "Jéchonias"]),
    ("DEPUIS LA DÉPORTATION JUSQU'AU CHRIST",
     ["Jéchonias", "Salathiel", "Zorobabel", "Abiud", "Eliakim", "Azor", "Sadok",
      "Achim", "Eliud", "Eléazar", "Matthan", "Jacob", "Joseph", "Jésus"]),
]
AVANT, ENTRE, APRES = 1.2, 0.55, 3.5
TOP_NOMS, PAS = 450, 60          # 14 noms : de 450 a 1290 px
GRIS = (150, 146, 138)


def evenements(versets, debuts, durees):
    """(instant, periode, rang) pour chaque nom : le moment ou il est lu, estime
    par sa place dans le texte du verset (la voix lit a debit regulier)."""
    out, v = [], 1                       # v : verset ou chercher ; pos : apres le dernier nom
    pos = 0
    for p, (_, noms) in enumerate(PERIODES):
        for r, nom in enumerate(noms):
            if p == 2 and r == 0:        # Jéchonias ouvre la 3e periode au verset 12
                v, pos = 11, 0
            while True:
                m = re.compile(rf"\b{re.escape(nom)}\b").search(versets[v], pos)
                if m:
                    break
                v, pos = v + 1, 0
            frac = m.start() / max(1, len(versets[v]))
            out.append((debuts[v] + durees[v] * frac, p, r))
            pos = m.end()
    return out


def image(titre_verset, periode, allumes, courant, texte):
    """Voile, titre, la periode et ses 14 noms (lus en blanc, le nom lu en or,
    les suivants en gris), le verset en cours dessous."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 150))
    d = ImageDraw.Draw(im)
    c = W // 2
    f = lc.police(lc.SANS_GRAS, 36)
    t = "LA GÉNÉALOGIE DE JÉSUS-CHRIST"
    lc.ombre(d, (c - d.textlength(t, font=f) / 2, 210), t, f, lc.OR)
    f = lc.police(lc.SERIF_IT, 40)
    lc.ombre(d, (c - d.textlength(titre_verset, font=f) / 2, 262), titre_verset, f, lc.BLANC)
    d.line([(c - 60, 330), (c + 60, 330)], fill=lc.OR, width=3)
    if periode is None:                  # versets 1 et 17 : le texte seul, en grand
        lignes_texte(d, texte, 62, 640, 760)
        return im
    titre_p, noms = PERIODES[periode]
    f = lc.police(lc.SANS, 28)
    lc.ombre(d, (c - d.textlength(titre_p, font=f) / 2, 375), titre_p, f, lc.OR, 2)
    for r, nom in enumerate(noms):
        y = TOP_NOMS + r * PAS
        if r == courant:
            fn, coul = lc.police(lc.SERIF, 50), lc.OR
        elif r in allumes:
            fn, coul = lc.police(lc.SERIF, 42), lc.BLANC
        else:
            fn, coul = lc.police(lc.SERIF, 42), GRIS + (150,)
        lc.ombre(d, (c - d.textlength(nom, font=fn) / 2, y - (4 if r == courant else 0)),
                 nom, fn, coul, 2)
    lignes_texte(d, texte, 36, 1320, 220)
    return im


def lignes_texte(d, texte, taille, haut, hauteur):
    """Le verset centre dans sa zone ; la taille baisse s'il ne tient pas."""
    for t in range(taille, 26, -2):
        f = lc.police(lc.SERIF, t)
        lignes = lc.lignes_simples(d, f"« {texte} »", f, W - 300)
        if len(lignes) * int(t * 1.3) <= hauteur:
            break
    y = haut + (hauteur - len(lignes) * int(t * 1.3)) // 2
    for l in lignes:
        lc.ombre(d, (W / 2 - d.textlength(l, font=f) / 2, y), l, f, lc.BLANC, 2)
        y += int(t * 1.3)


REGISTRE = "genealogie_publiee.json"
DATE = "2026-12-24"


def episode():
    v1, v17 = lc.verset("Matthieu 1:1"), lc.verset("Matthieu 1:17")
    return {
        "id": "genealogie-matthieu-1", "nom_serie": "Lire et comprendre la Bible",
        "reference_finale": "Matthieu 1:1-17", "playlist": "lire_comprendre",
        "registre": REGISTRE, "telegram": False,
        "publication": {
            "titre_youtube": "La généalogie de Jésus-Christ 📜 | Matthieu 1:1-17 | Bible LSG 1910",
            "texte": f"« {v1} » Matthieu 1:1\n\n« {v17} » Matthieu 1:17",
            "hashtags": "#Généalogie #Jésus #Matthieu #Bible #LouisSegond #ParoleDeDieu",
            "tags": ["généalogie de Jésus", "Matthieu 1", "Abraham", "David", "Jésus-Christ"],
        },
    }


def publier(video):
    import datetime
    import json
    from zoneinfo import ZoneInfo
    reg = json.load(open(REGISTRE)) if os.path.exists(REGISTRE) else {}
    deja = reg.get("genealogie-matthieu-1")
    if deja and os.environ.get("REPRISE_AUTRES") == "1" and deja.get("autres") and not deja.get("pinterest"):
        import bot                         # 25 dec. : Pinterest seul (premier essai refuse)
        ep = episode()
        pid = bot.publier("Pinterest vidéo", bot.post_video_to_pinterest, video,
                          ep["publication"]["titre_youtube"], lc.legende(ep, "pinterest"), lc.lien_passage(ep))
        if pid:
            deja["pinterest"] = pid
            json.dump(reg, open(REGISTRE, "w"), ensure_ascii=False, indent=1)
        bot.finaliser("genealogie")
        return
    if deja and os.environ.get("REPRISE_AUTRES") == "1" and not deja.get("autres"):
        # BC, 25 dec. 2026 : publiee le 24 sur YouTube, Instagram, Threads et
        # Dailymotion ; le reste (Facebook avec le lien, Telegram, Pinterest, TikTok).
        import bot
        ep, vid = episode(), deja["youtube"]
        bot.publier("Facebook lien", bot.post_lien_facebook, lc.legende(ep, "fb"),
                    f"https://youtu.be/{vid}")
        lc.envoyer_autres(ep, video, vid)
        deja["autres"] = True
        json.dump(reg, open(REGISTRE, "w"), ensure_ascii=False, indent=1)
        bot.finaliser("genealogie")
        return
    if deja:
        print("Déjà publiée : rien à faire")
        return
    jour = datetime.datetime.now(ZoneInfo("Europe/Paris")).date().isoformat()
    if jour != DATE and os.environ.get("FORCER") != "1":
        print(f"Pas aujourd'hui ({jour}) : publication prévue le {DATE}")
        return
    lc.publier_episode(episode(), video)
    from bot import finaliser
    finaliser("genealogie")


def main():
    if "--publier" in sys.argv:
        publier(sys.argv[sys.argv.index("--publier") + 1])
        return
    essai = "--essai" in sys.argv
    os.makedirs(DOSSIER, exist_ok=True)
    versets = [lc.verset(f"Matthieu 1:{v}") for v in range(1, 18)]   # LSG 1910
    lc.choisir_voix(DOSSIER)
    ca.HEYGEN_VITESSE = 0.88
    sons, debuts, durees, t = [], [], [], AVANT
    for k, v in enumerate(versets):
        sig = lc.voix(v, os.path.join(DOSSIER, f"voix_{k + 1}"))
        sons.append(sig)
        debuts.append(t)
        durees.append(len(sig) / lc.pm.SR)
        t += durees[-1] + (ENTRE * 2 if k in (0, 15) else ENTRE)
    total = t - ENTRE + APRES
    sr = lc.pm.SR
    voix = np.zeros(int(total * sr) + sr, dtype=np.float32)
    for sig, d0 in zip(sons, debuts):
        i = int(d0 * sr)
        voix[i:i + len(sig)] += sig
    wav = os.path.join(DOSSIER, "voix.wav")
    lc.ecrire_wav(voix[:int(total * sr)], wav)

    # etats de l'image : changement de verset ou nom lu
    ev = evenements(versets, debuts, durees)
    instants = sorted({0.0} | {d for d in debuts} | {e[0] for e in ev})
    plans = []
    for i, x in enumerate(instants):
        v = max(k for k, d0 in enumerate(debuts) if d0 <= x + 1e-6) if x >= debuts[0] else 0
        lus = [e for e in ev if e[0] <= x + 1e-6]
        if v == 0 or v == 16:
            png = image("Matthieu 1:1-17", None, [], None, versets[v])
        else:
            p = lus[-1][1] if lus else 0
            allumes = {e[2] for e in lus if e[1] == p}
            courant = lus[-1][2] if lus and lus[-1][1] == p else None
            png = image("Matthieu 1:1-17", p, allumes, courant, versets[v])
        chemin = os.path.join(DOSSIER, f"plan_{i:03d}.png")
        png.save(chemin)
        fin = instants[i + 1] if i + 1 < len(instants) else total
        plans.append((chemin, max(0.04, fin - x)))
    liste = os.path.join(DOSSIER, "plans.txt")
    with open(liste, "w") as f:
        for chemin, d in plans:
            f.write(f"file '{os.path.abspath(chemin)}'\nduration {d:.3f}\n")
        f.write(f"file '{os.path.abspath(plans[-1][0])}'\n")

    fond = os.path.join(DOSSIER, "fond.mp4")
    import requests
    r = requests.get(ca.NATURE_VIDEOS["soir-nuages"], timeout=180,
                     headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    open(fond, "wb").write(r.content)
    musique = lc.musique({"musique": "013_Another_August.mp3", "volume_musique": 0.08},
                         DOSSIER, total)

    os.makedirs(SORTIE, exist_ok=True)
    sortie = os.path.join(SORTIE, "genealogie_matthieu.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-nostdin",
           "-stream_loop", "-1", "-i", fond,
           "-f", "concat", "-safe", "0", "-i", liste, "-i", wav]
    fc = (f"[0:v]scale=-2:{H},crop={W}:{H},setsar=1,fps=30,trim=duration={total:.3f}[f];"
          f"[1:v]fps=30,format=rgba[c];[f][c]overlay=0:0:shortest=0,"
          f"fade=t=in:d=1,fade=t=out:st={total - 1.5:.3f}:d=1.5[v];"
          f"[2:a]aformat=sample_rates=48000:channel_layouts=stereo[voix]")
    mix = ["[voix]"]
    if musique:
        cmd += ["-i", musique]
        fc += ";[3:a]anull[mus]"
        mix.append("[mus]")
    fc += f";{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0[a]"
    cmd += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", sortie]
    subprocess.run(cmd, check=True)
    print(f"✅ {sortie} ({total:.1f} s, {len(plans)} plans)")
    if not essai:
        print("Publication : pas encore (approbation de BC d'abord)")


if __name__ == "__main__":
    main()

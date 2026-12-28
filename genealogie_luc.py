"""
genealogie_luc.py : « La généalogie de Jésus selon Luc » (Luc 3:23-38).

Demande de BC (28 dec. 2026) : une deuxieme genealogie, apres Matthieu 1
(genealogie.py, le meilleur reel Instagram : 3 085 vues). Luc 3:23-38 lu tel
qu'il est ecrit (LSG 1910), de Jesus jusqu'a « fils d'Adam, fils de Dieu ».
Meme forme que Matthieu 1 : chaque nom s'allume au moment ou il est lu
(en or), les noms deja lus en blanc, les suivants en gris ; le verset lu
dessous. 78 noms : quatre tableaux de deux colonnes. Aucune explication ajoutee.

Usage :
  python genealogie_luc.py --essai              -> rendu seul dans echantillons/
  python genealogie_luc.py --publier video.mp4  -> publie la video approuvee
Essai approuve par BC le 28 dec. 2026 ; publication le 30 dec. 2026 a 21:30
(horloge/plan.json, le mercredi ; le script ne publie que ce jour-la).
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
DOSSIER = "travail_genealogie_luc"
REF = "Luc 3:23-38"
PREMIER, DERNIER = 23, 38

# Quatre tableaux (indices dans la liste des 78 noms, bornes comprises) :
# le nom qui ferme un tableau ouvre le suivant, comme Jechonias chez Matthieu.
TABLEAUX = [
    ("DE JÉSUS À ZOROBABEL", "Zorobabel"),
    ("DE ZOROBABEL À DAVID", "David"),
    ("DE DAVID À ABRAHAM", "Abraham"),
    ("D’ABRAHAM À ADAM, FILS DE DIEU", "Dieu"),
]
AVANT, ENTRE, APRES = 1.2, 0.5, 3.5
TOP_NOMS, PAS, LIGNES = 450, 70, 12      # 12 lignes par colonne : de 450 a 1220 px
COLONNES = (W * 0.30, W * 0.70)
GRIS = (150, 146, 138)


def noms_du_texte(versets):
    """Les noms dans l'ordre du texte, avec (verset, position) : Jesus, puis
    chaque « fils de X » / « fils d'X » (« fils D'Er » au verset 28 ; apostrophe droite ou courbe)."""
    out = [("Jésus", 0, versets[0].index("Jésus"))]
    for v, t in enumerate(versets):
        for m in re.finditer(r"fils (?:de |[dD]['’])([^\s,.;]+)", t):
            out.append((m.group(1), v, m.start(1)))
    return out


def tableaux(noms):
    """[(titre, premier indice, dernier indice)] ; chaque fin cherchee apres le debut."""
    out, debut = [], 0
    for titre, fin in TABLEAUX:
        k = next(i for i in range(debut + 1, len(noms)) if noms[i][0] == fin)
        out.append((titre, debut, k))
        debut = k
    return out


def image(tab, lus, courant, texte, noms):
    """Voile, titre, le tableau et ses noms en deux colonnes, le verset dessous."""
    titre_t, a, b = tab
    im = Image.new("RGBA", (W, H), (0, 0, 0, 150))
    d = ImageDraw.Draw(im)
    c = W // 2
    f = lc.police(lc.SANS_GRAS, 36)
    t = "LA GÉNÉALOGIE DE JÉSUS"
    lc.ombre(d, (c - d.textlength(t, font=f) / 2, 210), t, f, lc.OR)
    f = lc.police(lc.SERIF_IT, 40)
    lc.ombre(d, (c - d.textlength(REF, font=f) / 2, 262), REF, f, lc.BLANC)
    d.line([(c - 60, 330), (c + 60, 330)], fill=lc.OR, width=3)
    f = lc.police(lc.SANS, 28)
    lc.ombre(d, (c - d.textlength(titre_t, font=f) / 2, 375), titre_t, f, lc.OR, 2)
    indices = list(range(a, b + 1))
    par_col = max(1, -(-len(indices) // 2))
    for r, i in enumerate(indices):
        col, ligne = divmod(r, par_col)
        x, y = COLONNES[col], TOP_NOMS + ligne * PAS
        nom = noms[i][0]
        if i == courant:
            fn, coul = lc.police(lc.SERIF, 50), lc.OR
        elif i <= lus:
            fn, coul = lc.police(lc.SERIF, 42), lc.BLANC
        else:
            fn, coul = lc.police(lc.SERIF, 42), GRIS + (150,)
        lc.ombre(d, (x - d.textlength(nom, font=fn) / 2, y - (4 if i == courant else 0)),
                 nom, fn, coul, 2)
    lignes_texte(d, texte, 36, 1300, 260)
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
CLE = "genealogie-luc-3"
DATE = "2026-12-30"        # BC, 28 dec. 2026 : video et titre approuves (« Ok »)


def episode():
    v23, v38 = lc.verset("Luc 3:23"), lc.verset("Luc 3:38")
    return {
        "id": CLE, "nom_serie": "Lire et comprendre la Bible",
        "reference_finale": REF, "playlist": "lire_comprendre",
        "registre": REGISTRE, "telegram": False,
        "publication": {
            "titre_youtube": "La généalogie de Jésus jusqu'à Adam 📜 | Luc 3:23-38 | Bible LSG 1910",
            "texte": f"« {v23} » Luc 3:23\n\n« {v38} » Luc 3:38",
            "hashtags": "#Généalogie #Jésus #Luc #Bible #LouisSegond #ParoleDeDieu",
            "tags": ["généalogie de Jésus", "Luc 3", "Adam", "David", "Abraham", "Jésus-Christ"],
        },
    }


def publier(video):
    """Publie la video approuvee le jour prevu (Facebook avec le lien YouTube :
    plus de 90 s ; pas de Telegram). Une seule fois : registre genealogie_publiee.json."""
    import datetime
    import json
    from zoneinfo import ZoneInfo
    reg = json.load(open(REGISTRE)) if os.path.exists(REGISTRE) else {}
    if reg.get(CLE):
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
    versets = [lc.verset(f"Luc 3:{v}") for v in range(PREMIER, DERNIER + 1)]   # LSG 1910
    noms = noms_du_texte(versets)
    tabs = tableaux(noms)
    print(f"{len(noms)} noms ; tableaux : " + ", ".join(f"{b - a + 1}" for _, a, b in tabs))

    lc.choisir_voix(DOSSIER)
    ca.HEYGEN_VITESSE = 0.88
    sons, debuts, durees, t = [], [], [], AVANT
    for k, v in enumerate(versets):
        sig = lc.voix(v, os.path.join(DOSSIER, f"voix_{k + PREMIER}"))
        sons.append(sig)
        debuts.append(t)
        durees.append(len(sig) / lc.pm.SR)
        t += durees[-1] + ENTRE
    total = t - ENTRE + APRES
    sr = lc.pm.SR
    voix = np.zeros(int(total * sr) + sr, dtype=np.float32)
    for sig, d0 in zip(sons, debuts):
        i = int(d0 * sr)
        voix[i:i + len(sig)] += sig
    wav = os.path.join(DOSSIER, "voix.wav")
    lc.ecrire_wav(voix[:int(total * sr)], wav)

    # instant ou chaque nom est lu : sa place dans le verset (debit regulier)
    lu_a = [debuts[v] + durees[v] * pos / max(1, len(versets[v])) for _, v, pos in noms]
    instants = sorted({0.0} | set(debuts) | set(lu_a))
    plans = []
    for i, x in enumerate(instants):
        v = max([k for k, d0 in enumerate(debuts) if d0 <= x + 1e-6] or [0])
        lus = max([k for k, tl in enumerate(lu_a) if tl <= x + 1e-6] or [-1])
        # le tableau du dernier nom lu ; le nom qui ferme un tableau y reste
        # jusqu'a ce que le nom suivant soit lu
        tab = next((tb for tb in tabs if tb[1] <= lus <= tb[2]), tabs[0]) if lus >= 0 else tabs[0]
        png = image(tab, lus, lus if lus >= 0 else None, versets[v], noms)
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
    sortie = os.path.join(SORTIE, "genealogie_luc.mp4")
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

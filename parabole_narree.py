#!/usr/bin/env python3
"""
LaBible.app : les paraboles de Jesus en Shorts narres (BC, 2 dec. 2026).

Une parabole par Short, a la place des astuces (creneau 13h15). La voix
« LaBible.app Lecteur grave » lit le texte LSG 1910 tel qu'il est dans
bible/lsg1910.json ; chaque verset a son image filmee (Pixabay, sans visage)
choisie pour ce qu'il raconte, et s'affiche en grand. A la fin :
« Lire le passage », la reference et le logo LaBible.app.

Le rendu passe par lire_comprendre.py (meme cadre, memes zones laissees
libres pour TikTok, Reels et Shorts, meme carte finale).

Episodes : paraboles_narrees.json ; une video par verset, dans l'ordre.
Usage : python parabole_narree.py <id>      (ESSAI : rien n'est publie)
"""
import json
import os
import subprocess
import sys

import lire_comprendre as lc

EPISODES = "paraboles_narrees.json"


def episode(p):
    """Transforme une parabole en episode lisible par lire_comprendre."""
    refs, videos = p["versets"], p["videos"]
    if len(refs) != len(videos):
        raise ValueError(f"{p['id']} : {len(refs)} versets pour {len(videos)} videos")
    segs = []
    for i, (ref, video) in enumerate(zip(refs, videos)):
        texte = lc.verset(ref)                 # erreur si le verset n'existe pas
        voix = texte if i else f"{p['annonce']} {texte}"
        seg = {"titre": p["titre"], "verset": ref, "voix": voix, "legende": ""}
        # une video (URL) ou un tableau {"video": url, "cadre": 0..1, "zoom": 1.25}
        seg.update(video if isinstance(video, dict) else {"video": video})
        segs.append(seg)
    return {"id": p["id"], "serie": "LES PARABOLES DE JÉSUS", "prefixe": "parabole",
            "nom_serie": "Les paraboles de Jésus", "registre": "paraboles_publiees.json",
            "playlist": "parabole_narree",
            # BC, 2 dec. 2026 : fond musical et transitions plus douces
            "musique": "013_Another_August.mp3", "transition": 0.8,
            "titre_court": p["titre"], "reference_finale": p["reference"],
            "segments": segs, "publication": publication(p)}


def publication(p):
    """Titre et legende, construits sur le meme modele pour chaque parabole.
    La citation est le dernier verset lu, tel qu'il est dans la LSG 1910."""
    nom = p["annonce"].split(". ")[0]                    # « La parabole du semeur »
    # « citation » : le verset a citer, s'il n'est pas le dernier lu (BC, 4 dec. :
    # pour le fils prodigue, l'etreinte du pere, Luc 15:20)
    dernier = p.get("citation") or p["versets"][-1]
    citation = lc.verset(dernier)
    texte = f"{nom}, lue dans la Bible Louis Segond 1910."
    if len(citation) <= 180:
        texte += f"\n\n« {citation} »\n{dernier}"
    titre = f"{p['titre']} | Parabole de Jésus | {p['reference']} | Bible LSG 1910"
    if len(titre) > 100:
        titre = f"{p['titre']} | {p['reference']} | Bible LSG 1910"
    return {"titre_youtube": titre, "texte": texte,
            "hashtags": "#Parabole #Jésus #Bible #ParoleDeDieu #LouisSegond",
            "tags": [p["titre"], "parabole", "paraboles de Jésus", p["reference"],
                     "Évangile", "lecture de la Bible"]}


PROGRES = "progress_paraboles_narrees.json"


def publier_suivante(paraboles):
    """Creneau quotidien : rend la parabole suivante et la publie. La
    progression n'avance qu'apres la publication YouTube."""
    prog = json.load(open(PROGRES)) if os.path.exists(PROGRES) else {"i": 0}
    i = prog.get("i", 0)
    if i >= len(paraboles):
        print("✅ Toutes les paraboles sont publiees.")
        return
    ep = episode(paraboles[i])
    print(f"📖 {i + 1}/{len(paraboles)} : {ep['titre_court']}")
    final = lc.produire(ep)
    vid = lc.publier_episode(ep, final)
    if vid:
        prog["i"] = i + 1
        json.dump(prog, open(PROGRES, "w"), indent=1)


def verifier_images(paraboles):
    """Planche de controle : deux images de chaque video, avec son numero
    Pixabay et ses paraboles, pour reperer un visage ou une image hors sujet
    sans rendre les episodes (ni depenser de voix)."""
    from PIL import Image, ImageDraw, ImageFont
    dossier = os.path.join("travail_lc", "verif")
    os.makedirs(dossier, exist_ok=True)
    usages = {}
    for p in paraboles:
        for v in p["videos"]:
            v = v["video"] if isinstance(v, dict) else v
            usages.setdefault(v, []).append(p["id"])
    vignettes = []
    f = ImageFont.truetype(lc.SANS_GRAS, 22)
    for url, ids in usages.items():
        src = lc.telecharger(url, dossier)
        num = url.split("/")[-1].split("-")[0].split("_")[0]
        for t in (1, 4):
            jpg = os.path.join(dossier, f"{num}_{t}.jpg")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(t), "-i", src,
                            "-frames:v", "1", "-vf", "scale=360:-2", jpg], check=False)
            if not os.path.exists(jpg):
                continue
            im = Image.open(jpg).convert("RGB").resize((360, 203))
            d = ImageDraw.Draw(im)
            d.rectangle([0, 0, 360, 30], fill=(0, 0, 0))
            d.text((6, 3), f"{num} · {', '.join(ids)[:26]}", font=f, fill=(255, 220, 120))
            vignettes.append(im)
    cols = 6
    rows = (len(vignettes) + cols - 1) // cols
    planche = Image.new("RGB", (cols * 360, rows * 203), (0, 0, 0))
    for i, im in enumerate(vignettes):
        planche.paste(im, ((i % cols) * 360, (i // cols) * 203))
    os.makedirs(lc.SORTIE, exist_ok=True)
    planche.save(os.path.join(lc.SORTIE, "paraboles_images.jpg"), quality=85)
    print(f"✅ {len(usages)} videos verifiees")


def main():
    paraboles = json.load(open(EPISODES, encoding="utf-8"))
    if len(sys.argv) == 2 and " " in sys.argv[1]:      # argument unique du workflow
        sys.argv = [sys.argv[0]] + sys.argv[1].split()
    if len(sys.argv) > 1 and sys.argv[1] == "--verifier":
        # --verifier [fichier] : un autre fichier sert a essayer des candidates
        if len(sys.argv) > 2:
            paraboles = json.load(open(sys.argv[2], encoding="utf-8"))
        verifier_images(paraboles)
        return
    if len(sys.argv) > 3 and sys.argv[1] == "--publier":
        # --publier <id> <video> : publie la video approuvee par BC (rendue avant,
        # branche echantillons-paraboles) ; si c'etait la suivante, le creneau
        # quotidien passera a celle d'apres
        i = next(k for k, p in enumerate(paraboles) if p["id"] == sys.argv[2])
        vid = lc.publier_episode(episode(paraboles[i]), sys.argv[3])
        prog = json.load(open(PROGRES)) if os.path.exists(PROGRES) else {"i": 0}
        if vid and prog.get("i", 0) == i:
            prog["i"] = i + 1
            json.dump(prog, open(PROGRES, "w"), indent=1)
        return
    if len(sys.argv) > 1 and sys.argv[1] == "--publier-suivante":
        publier_suivante(paraboles)
        return
    cid = (sys.argv[1] if len(sys.argv) > 1 else "").strip() or paraboles[0]["id"]
    ep = episode(next(p for p in paraboles if p["id"] == cid))
    final = lc.produire(ep)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", final, "-vf",
                    "fps=1/5,scale=270:-1,tile=6x2", "-frames:v", "1",
                    os.path.join(lc.SORTIE, f"parabole_{ep['id']}_planche.jpg")], check=True)


if __name__ == "__main__":
    main()

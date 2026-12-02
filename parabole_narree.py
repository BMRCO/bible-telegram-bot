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
        segs.append({"titre": p["titre"], "verset": ref, "voix": voix,
                     "legende": "", "video": video})
    return {"id": p["id"], "serie": "LES PARABOLES DE JÉSUS", "prefixe": "parabole",
            "titre_court": p["titre"], "reference_finale": p["reference"],
            "segments": segs, "publication": p.get("publication")}


def main():
    paraboles = json.load(open(EPISODES, encoding="utf-8"))
    cid = (sys.argv[1] if len(sys.argv) > 1 else "").strip() or paraboles[0]["id"]
    ep = episode(next(p for p in paraboles if p["id"] == cid))
    final = lc.produire(ep)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", final, "-vf",
                    "fps=1/5,scale=270:-1,tile=6x2", "-frames:v", "1",
                    os.path.join(lc.SORTIE, f"parabole_{ep['id']}_planche.jpg")], check=True)


if __name__ == "__main__":
    main()

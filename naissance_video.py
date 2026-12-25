"""naissance_video.py : « La naissance de Jésus selon les Évangiles » (BC, 24 dec. 2026).

Uniquement le texte LSG 1910 lu en continu : Luc 1:26-38, Matthieu 1:18-25,
Luc 2:1-40 (sans rien d'autre), Matthieu 2:1-15 et 2:19-23. Matthieu 2:16-18
(le massacre des enfants) n'est pas lu (regle : rien d'un recit de violence).
Exception de BC a « une passage, une serie » (deja dans la lecture longue du 23 dec.).
Jamais « Noël ». Videos rendues et approuvees, deposees sur la branche videos-approuvees :
  naissance_jesus.mp4        video longue 16:9 (YouTube, Dailymotion)
  naissance_jesus_short.mp4  Short 9:16, Matthieu 1:18 a Luc 2:14 (toutes les plateformes)

  python naissance_video.py --longue video.mp4
  python naissance_video.py --short video.mp4
"""
import json
import os
import sys

import lire_comprendre as lc

REGISTRE = "naissance_video_publie.json"
CITATION = "Luc 2:10-11"
TAGS = "#Jésus #Bible #Évangile #LouisSegond #ParoleDeDieu"


def episode(cle):
    citation = lc.verset(CITATION)          # LSG tel quel ; erreur si absent
    longue = cle == "naissance-longue"
    return {
        "id": cle, "nom_serie": "Lire et comprendre la Bible", "longue": longue,
        "playlist": "lire_comprendre", "registre": REGISTRE, "telegram": False,
        "couverture_image": "assets/naissance/n28.jpg",
        "reference_finale": "Luc 2:1-20",
        "publication": {
            "titre_youtube": ("La naissance de Jésus selon les Évangiles | Matthieu 1 et 2, Luc 1 et 2 | Bible LSG 1910"
                              if longue else
                              "Comment Jésus est-il né ? | Matthieu 1 et Luc 2 | Bible LSG 1910"),
            "texte": f"« {citation} »\n{CITATION}, Bible Louis Segond 1910.",
            "hashtags": TAGS,
            "tags": ["naissance de Jésus", "Luc 2", "Matthieu 1", "Bethléhem", "les bergers",
                     "les mages", "Siméon", "Évangile", "lecture de la Bible"],
        },
    }


def deja(cle):
    return os.path.exists(REGISTRE) and json.load(open(REGISTRE)).get(cle)


def reprise(video):
    """25 dec. 2026 : la video longue refusee par Pinterest et Dailymotion a 10:15."""
    import bot
    reg = json.load(open(REGISTRE))
    fait = reg["naissance-longue"]
    ep = episode("naissance-longue")
    if not fait.get("pinterest"):
        fait["pinterest"] = bot.publier("Pinterest vidéo", bot.post_video_to_pinterest, video,
                                        ep["publication"]["titre_youtube"],
                                        lc.legende(ep, "pinterest"), lc.lien_passage(ep))
    if not fait.get("dailymotion"):
        n = len(bot.ECHECS)
        lc.envoyer_dailymotion(ep, video)
        fait["dailymotion"] = len(bot.ECHECS) == n
    json.dump(reg, open(REGISTRE, "w"), ensure_ascii=False, indent=1)


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--reprise":
        return reprise(sys.argv[2])
    if len(sys.argv) < 3 or sys.argv[1] not in ("--longue", "--short"):
        sys.exit("usage : python naissance_video.py --longue|--short video.mp4")
    cle = "naissance-longue" if sys.argv[1] == "--longue" else "naissance-short"
    if deja(cle):
        print("✅ Deja publie")
        return
    ep = episode(cle)
    lc.publier_episode(ep, sys.argv[2])


if __name__ == "__main__":
    main()

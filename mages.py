"""
mages.py : Short « Les mages étaient-ils vraiment trois ? » (BC, 19-20 dec. 2026).

Uniquement des textes bibliques (LSG 1910) : Matthieu 2:1-2 et 2:9-11, puis
Jean 5:22-23. Video rendue et approuvee par BC le 20 dec. 2026 (version 7),
deposee sur la branche videos-approuvees (mages_matthieu2.mp4). Exception de BC
a « une passage, une serie » (Matthieu 2:1-12 est aussi dans la Naissance de
Jesus du 23 dec.). Jamais « Noël ». Pas sur Telegram (4 envois par jour).

  python mages.py --publier video.mp4
"""
import json
import os
import sys

import lire_comprendre as lc

REGISTRE = "mages_publie.json"
CITATION = "Matthieu 2:11"


def episode():
    citation = lc.verset(CITATION)          # LSG tel quel ; erreur si absent
    return {
        "id": "mages-matthieu-2", "nom_serie": "Lire et comprendre la Bible",
        "playlist": "lire_comprendre", "registre": REGISTRE, "telegram": False,
        "reference_finale": "Matthieu 2:1-12",
        "publication": {
            "titre_youtube": "Les mages étaient-ils vraiment trois ? | Matthieu 2:1-12 | Bible LSG 1910",
            "texte": f"« {citation} »\n{CITATION}, Bible Louis Segond 1910.",
            "hashtags": "#Mages #Matthieu #Jésus #Bible #LouisSegond",
            "tags": ["les mages", "les rois mages", "Matthieu 2", "l'étoile", "or encens myrrhe",
                     "Jean 5:23", "lecture de la Bible"],
        },
    }


def main():
    if len(sys.argv) < 3 or sys.argv[1] != "--publier":
        sys.exit("usage : python mages.py --publier video.mp4")
    if os.path.exists(REGISTRE) and json.load(open(REGISTRE)).get("mages-matthieu-2"):
        print("✅ Deja publie")
        return
    ep = episode()
    lc.publier_episode(ep, sys.argv[2])
    try:                                    # version TikTok : canal d'archives, « tk »
        import tiktok_court
        tiktok_court.envoyer_fichier(sys.argv[2], lc.legende(ep, "ig").replace(
            "📖 Lire le passage sur LaBible.app : lien en bio\n\n", ""))
    except Exception as e:
        print(f"⚠️  TikTok : {e}")


if __name__ == "__main__":
    main()

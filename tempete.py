"""
tempete.py : Short « Pourquoi Jésus dormait-il pendant la tempête ? » (BC, 20 dec. 2026).

Uniquement des textes bibliques (LSG 1910) : Marc 4:35-41, puis Jean 14:27.
Video approuvee par BC le 20 dec. 2026 (version 3), deposee sur la branche
videos-approuvees (tempete_marc4.mp4). Pas sur Telegram (4 envois par jour).

  python tempete.py --publier video.mp4
"""
import json
import os
import sys

import lire_comprendre as lc

REGISTRE = "tempete_publie.json"
CITATION = "Marc 4:39"


def episode():
    citation = lc.verset(CITATION)          # LSG tel quel ; erreur si absent
    return {
        "id": "tempete-marc-4", "nom_serie": "Lire et comprendre la Bible",
        "playlist": "lire_comprendre", "registre": REGISTRE, "telegram": False,
        "reference_finale": "Marc 4:35-41",
        "publication": {
            "titre_youtube": "Pourquoi Jésus dormait-il pendant la tempête ? | Marc 4:35-41 | Bible LSG 1910",
            "texte": f"« {citation} »\n{CITATION}, Bible Louis Segond 1910.",
            "hashtags": "#Jésus #Tempête #Marc #Bible #LouisSegond",
            "tags": ["Jésus calme la tempête", "Marc 4", "Silence tais-toi", "la peur",
                     "Jean 14:27", "lecture de la Bible"],
        },
    }


def main():
    if len(sys.argv) < 3 or sys.argv[1] != "--publier":
        sys.exit("usage : python tempete.py --publier video.mp4")
    if os.path.exists(REGISTRE) and json.load(open(REGISTRE)).get("tempete-marc-4"):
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

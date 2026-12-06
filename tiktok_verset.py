"""
tiktok_verset.py : le verset court du jour pour TikTok (publication manuelle).

Decision de BC (6 dec. 2026) : un verset de promesse, de protection,
d'esperance, de paix ou de confiance, lu a voix haute, 10 a 15 s, avec
musique libre et fond de nature. Rien n'est publie : la video et sa legende
vont dans la release « tiktok » (tiktok.py), BC publie a la main le soir.

Les themes tournent ; un verset ne sort jamais deux fois dans la serie
« tiktok » (versets_publies.json). Seuls les versets assez courts pour
tenir en 15 s sont pris.

Usage :
  python tiktok_verset.py           -> rendu et depot dans la release
  python tiktok_verset.py --essai   -> rendu seul (echantillons/)
"""
import json
import os
import sys

import lire_comprendre as lc
import priere_short as ps
import tiktok
from deja_publie import deja, noter

PROGRES = "progress_tiktok.json"
SERIE = "tiktok"
MAX_CARACTERES = 170          # au-dela, la lecture lente depasse 15 s

THEMES = [
    # (liste, titre a l'ecran, nom, mot-diese)
    ("promesses", "PROMESSE DE DIEU", "Promesse de Dieu", "#Promesse"),
    ("protection", "PROTECTION", "Protection", "#Protection"),
    ("esperance", "ESPÉRANCE", "Espérance", "#Espérance"),
    ("paix", "PAIX", "Paix", "#Paix"),
    ("confiance", "CONFIANCE", "Confiance", "#Confiance"),
]


def reference(entree):
    livre, ch, v1 = entree[0], entree[1], entree[2]
    v2 = entree[3] if len(entree) > 3 else None
    return f"{livre} {ch}:{v1}" + (f"-{v2}" if v2 and v2 != v1 else "")


def choisir(rang):
    """Le theme du jour (rotation), puis le premier verset court pas encore sorti.
    Un theme epuise laisse sa place au suivant."""
    for k in range(len(THEMES)):
        liste, titre, nom, tag = THEMES[(rang + k) % len(THEMES)]
        for entree in json.load(open(f"{liste}_curated.json", encoding="utf-8")):
            ref = reference(entree)
            if deja(SERIE, ref):
                continue
            try:
                texte = lc.verset(ref)
            except ValueError:
                continue
            if len(texte) <= MAX_CARACTERES:
                return ref, texte, titre, nom, tag
    return None


def main():
    essai = "--essai" in sys.argv
    progres = ps.charger(PROGRES, {"rang": 0})
    rang = progres.get("rang", 0)
    choix = choisir(rang)
    if not choix:
        from bot import signaler_echec, finaliser
        signaler_echec("TikTok verset", "plus aucun verset court disponible : "
                       "allonger les listes *_curated.json")
        finaliser("tiktok verset")
        return
    ref, texte, titre, nom_theme, tag = choix
    print(f"🎵 TikTok n.º {rang + 1} : {ref} ({titre})")
    m = {
        "titre": titre,
        "fonds": ["aube-brouillard", "aube-nuages", "aube-montagnes", "soir-reflet", "soir-nuages"],
        "ambiance": ["riviere"], "voile": 115,
    }
    video, texte = ps.produire("tiktok", rang, ref, m)
    if essai:
        return
    nom = "verset-" + "".join(c if c.isalnum() else "-" for c in ref.lower()).strip("-")
    hashtags = f"{tag} #Bible #VersetDuJour #LouisSegond #ParoleDeDieu"
    if not tiktok.deposer(video, nom, nom_theme,
                          tiktok.legende(None, texte, ref, hashtags)):
        sys.exit(1)                          # rien n'avance : le verset ressortira demain
    noter(SERIE, ref)                        # apres le depot seulement
    progres["rang"] = rang + 1
    json.dump(progres, open(PROGRES, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

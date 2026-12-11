"""
shorts_dormir.py : Shorts tires des videos « pour dormir ».

Decision de BC (6-7 dec. 2026, apres l'entree dans le Programme Partenaire) :
trois Shorts par video pour dormir, 20 a 60 s, un passage calme de cette video
(qui finit en paix : verifier la fin du passage),
lu tel qu'il est ecrit (LSG 1910), au son de la pluie, avec un carton de fin
« La suite pour dormir » ; la description donne le lien de la video complete.
La « vidéo associée » est posee a la main par BC dans YouTube Studio (l'API ne
le permet pas). Un passage, une serie : aucun passage deja pris ailleurs
(ni Psaumes 23, 91, 121, ni les prieres du soir).

Usage :
  python shorts_dormir.py            -> le Short suivant, publie
  python shorts_dormir.py --essai    -> rendu seul (echantillons/)
"""
import json
import os
import sys

from PIL import Image, ImageDraw

import lire_comprendre as lc
import priere_short as ps

PROGRES = "progress_shorts_dormir.json"
REGISTRE = "shorts_dormir_publies.json"

VIDEOS = {
    # cle : (titre a l'ecran, nom de la video longue, id YouTube)
    "psaumes-dormir": ("PSAUMES POUR DORMIR", "Psaumes pour dormir", "aliqkVV7oLA"),
    "psaumes-dormir-1": ("PSAUMES POUR DORMIR", "Psaumes pour dormir, Psaumes 1 à 75", "o7gtZRqNW0Y"),
    "psaumes-dormir-2": ("PSAUMES POUR DORMIR", "Psaumes pour dormir, Psaumes 76 à 150", "s1FFKm0mhVM"),
    "proverbes-dormir": ("PROVERBES POUR DORMIR", "Proverbes pour dormir", "NqF0Wl75-Ok"),
}

# Un passage par video, a tour de role ; la liste ne recommence pas.
LISTE = [
    ("Psaumes 3:3-5", "psaumes-dormir"),
    ("Psaumes 1:1-3", "psaumes-dormir-1"),
    ("Psaumes 84:2-5", "psaumes-dormir-2"),
    ("Proverbes 3:21-26", "proverbes-dormir"),
    ("Psaumes 36:6-10", "psaumes-dormir"),
    ("Psaumes 46:2-4", "psaumes-dormir-1"),
    ("Psaumes 103:8-14", "psaumes-dormir-2"),
    ("Proverbes 4:20-23", "proverbes-dormir"),
    ("Psaumes 34:5-9", "psaumes-dormir"),
    ("Psaumes 62:6-8", "psaumes-dormir-1"),
    ("Psaumes 147:1-5", "psaumes-dormir-2"),
    ("Proverbes 6:20-23", "proverbes-dormir"),
]

FONDS = ["pluie-feuilles", "foret-brume", "foret-rayons", "brume-matin"]


def carton_fin(nom_video):
    """Voile plus sombre, « LA SUITE POUR DORMIR », le nom de la video longue,
    « au son de la pluie », la marque. Rien dans les 380 px du bas."""
    def dessiner():
        W, H = ps.W, ps.H
        im = Image.new("RGBA", (W, H), (0, 0, 0, 175))
        d = ImageDraw.Draw(im)
        c = W // 2
        f = lc.police(lc.SANS_GRAS, 44)
        t = "LA SUITE POUR DORMIR"
        lc.ombre(d, (c - d.textlength(t, font=f) / 2, 700), t, f, lc.OR)
        d.line([(c - 60, 772), (c + 60, 772)], fill=lc.OR, width=3)
        y = 830
        for taille in range(70, 40, -2):
            f = lc.police(lc.SERIF, taille)
            lignes = lc.lignes_simples(d, nom_video, f, W - 300)
            if len(lignes) <= 2:
                break
        for l in lignes:
            lc.ombre(d, (c - d.textlength(l, font=f) / 2, y), l, f, lc.BLANC)
            y += int(taille * 1.3)
        f = lc.police(lc.SERIF_IT, 46)
        t = "au son de la pluie"
        lc.ombre(d, (c - d.textlength(t, font=f) / 2, y + 20), t, f, lc.OR)
        f = lc.police(lc.SANS, 34)
        t = "La vidéo complète est sur la chaîne"
        lc.ombre(d, (c - d.textlength(t, font=f) / 2, y + 120), t, f, lc.BLANC, 2)
        f = lc.police(lc.SANS, 30)
        t = "LaBible.app · Bible Louis Segond 1910"
        lc.ombre(d, (c - d.textlength(t, font=f) / 2, H - lc.ZONE_BAS - 70), t, f, lc.BLANC, 2)
        return im
    return dessiner


def episode(rang, ref, texte, cle):
    titre, nom, vid = VIDEOS[cle]
    lien = f"https://youtu.be/{vid}"
    return {
        "id": f"dormir-{rang:03d}-" + "".join(c if c.isalnum() else "-" for c in ref.lower()),
        "nom_serie": "La Bible pour dormir", "reference_finale": ref,
        "playlist": "dormir", "registre": REGISTRE, "telegram": False,
        "publication": {
            "titre_youtube": f"{ref} 🌧️ | {nom} | Bible LSG 1910",
            "texte": (f"« {texte} »\n\n{ref}, Bible Louis Segond 1910.\n\n"
                      f"🌙 La suite pour dormir : {nom}, au son de la pluie : {lien}"),
            "hashtags": "#Dormir #Psaumes #Bible #LouisSegond #ParoleDeDieu"
                        if cle.startswith("psaumes") else
                        "#Dormir #Proverbes #Bible #LouisSegond #ParoleDeDieu",
            "tags": ["Bible pour dormir", "dormir avec la Bible", "pluie", "lecture biblique",
                     "Psaumes" if cle.startswith("psaumes") else "Proverbes"],
        },
    }


def main():
    essai = "--essai" in sys.argv
    progres = ps.charger(PROGRES, {"rang": 0})
    rang = progres.get("rang", 0)
    reprise = os.environ.get("REPRISE_RANG", "").strip()
    if reprise:                                  # YouTube seul, progression inchangee
        rang = int(reprise)
        os.environ["SEULEMENT_YOUTUBE"] = "1"
    if rang >= len(LISTE):
        from bot import signaler_echec, finaliser
        signaler_echec("Shorts pour dormir", "liste terminée, rien publié : "
                       "ajouter des passages dans shorts_dormir.py")
        finaliser("shorts dormir")
        return
    ref, cle = LISTE[rang]
    titre, nom, _ = VIDEOS[cle]
    print(f"🌙 Short pour dormir n.º {rang + 1} : {ref} ({nom})")
    m = {"titre": titre, "fonds": FONDS, "ambiance": [], "voile": 125,
         "pluie": True, "apres": 5.0, "fin": carton_fin(nom)}
    video, texte = ps.produire("dormir", rang, ref, m)
    if essai:
        return
    lc.publier_episode(episode(rang, ref, texte, cle), video)
    if reprise:
        from bot import finaliser
        finaliser("shorts dormir (reprise YouTube)")
        return
    progres["rang"] = rang + 1                   # apres la publication seulement
    json.dump(progres, open(PROGRES, "w"), ensure_ascii=False, indent=1)
    from bot import finaliser
    finaliser("shorts dormir")


if __name__ == "__main__":
    main()

"""
comment_prier.py : Shorts « Comment prier ? ».

Decision de BC (10 dec. 2026) : une serie de Shorts avec les versets de la Bible
qui enseignent a prier. Une question courte en haut de l'ecran, tiree du
passage, puis le passage lu tel qu'il est ecrit (LSG 1910), sans explication.
Exception a la regle « une passage, une serie » (BC : « nesses casos da para
repetir ») : des passages peuvent deja sortir dans le theme « Prière ».
Voix, fonds et sons des Shorts de priere (priere_short.py).

Usage :
  python comment_prier.py            -> le Short suivant, publie
  python comment_prier.py --essai    -> rendu seul (echantillons/)
"""
import json
import sys

import lire_comprendre as lc
import priere_short as ps

PROGRES = "progress_comment_prier.json"
REGISTRE = "comment_prier_publies.json"

# (question a l'ecran, passage) ; la liste ne recommence pas.
LISTE = [
    ("APPRENDRE À PRIER", "Luc 11:1-4"),
    ("OÙ PRIER ?", "Matthieu 6:5-6"),
    ("FAUT-IL BEAUCOUP DE MOTS ?", "Matthieu 6:7-8"),
    ("QUE DEMANDER ?", "Matthieu 7:7-8"),
    ("DE BONNES CHOSES", "Matthieu 7:9-11"),
    ("QUAND PRIER ?", "Psaumes 55:16-17"),
    ("PRIER CHAQUE JOUR", "Daniel 6:10"),
    ("PRIER AVEC FOI", "Marc 11:24-25"),
    ("PRIER ENSEMBLE", "Matthieu 18:19-20"),
    ("PRIER LONGTEMPS", "Luc 6:12"),
    ("AU NOM DE JÉSUS", "Jean 16:23-24"),
    ("SANS SE RELÂCHER", "Luc 18:1"),
    ("VEILLER ET PRIER", "Matthieu 26:41"),
    ("QUAND ON NE SAIT PAS PRIER", "Romains 8:26-27"),
    ("AU LIEU DE S'INQUIÉTER", "Philippiens 4:6-7"),
    ("PRIER SANS CESSE", "1 Thessaloniciens 5:16-18"),
    ("PRIER POUR QUI ?", "1 Timothée 2:1-2"),
    ("PRIER POUR SES ENNEMIS", "Matthieu 5:44"),
    ("LE CŒUR EN PAIX", "1 Timothée 2:8"),
    ("POURQUOI PAS DE RÉPONSE ?", "Jacques 4:2-3"),
    ("DEMANDER LA SAGESSE", "Jacques 1:5-6"),
    ("DANS LA SOUFFRANCE", "Jacques 5:13-16"),
    ("AVEC ASSURANCE", "Hébreux 4:16"),
    ("SELON SA VOLONTÉ", "1 Jean 5:14-15"),
    ("DIEU EST-IL PROCHE ?", "Psaumes 145:18"),
    ("DIEU RÉPOND-IL ?", "Jérémie 33:3"),
    ("DE TOUT SON CŒUR", "Jérémie 29:12-13"),
    ("AVANT MÊME DE DEMANDER", "Ésaïe 65:24"),
    ("QUI DIEU ÉCOUTE-T-IL ?", "Proverbes 15:29"),
    ("ÉLEVER SON CŒUR", "Lamentations 3:41"),
    ("S'HUMILIER", "2 Chroniques 7:13-14"),
    ("PERSÉVÉRER", "Colossiens 4:2"),
    ("EN TOUT TEMPS", "Éphésiens 6:18"),
]


def moment(question):
    m = dict(ps.moment_theme("confiance"))
    m.update({
        "titre": question, "nom": "Comment prier ?", "emoji": "🙏",
        "hashtags": "#CommentPrier #Prière #Bible #LouisSegond #ParoleDeDieu",
        "tags": ["comment prier", "prière", "apprendre à prier", "Bible", "Louis Segond"],
    })
    return m


def episode(rang, question, ref, texte):
    q = question[:1] + question[1:].lower()
    return {
        "id": f"comment-prier-{rang:03d}-" + "".join(c if c.isalnum() else "-" for c in ref.lower()),
        "nom_serie": "Comment prier ?", "reference_finale": ref,
        "playlist": "prieres", "registre": REGISTRE, "telegram": False,
        "publication": {
            "titre_youtube": f"Comment prier ? 🙏 | {q} | {ref} | Bible LSG 1910",
            "texte": f"« {texte} »\n\n{ref}, Bible Louis Segond 1910.",
            "hashtags": "#CommentPrier #Prière #Bible #LouisSegond #ParoleDeDieu",
            "tags": ["comment prier", "prière", "apprendre à prier", "Bible", "Louis Segond"],
        },
    }


def main():
    essai = "--essai" in sys.argv
    progres = ps.charger(PROGRES, {"rang": 0})
    rang = progres.get("rang", 0)
    if rang >= len(LISTE):
        from bot import signaler_echec, finaliser
        signaler_echec("Comment prier ?", "liste terminée, rien publié : "
                       "ajouter des passages dans comment_prier.py")
        finaliser("comment prier")
        return
    question, ref = LISTE[rang]
    print(f"🙏 Comment prier ? n.º {rang + 1} : {question} ({ref})")
    video, texte = ps.produire("comment-prier", rang, ref, moment(question))
    if essai:
        ps.envoyer_tiktok("comment-prier", rang, ref, moment(question), envoyer=False)
        return
    lc.publier_episode(episode(rang, question, ref, texte), video)
    ps.envoyer_tiktok("comment-prier", rang, ref, moment(question))   # test TikTok (BC, 15 dec. 2026)
    progres["rang"] = rang + 1                   # apres la publication seulement
    json.dump(progres, open(PROGRES, "w"), ensure_ascii=False, indent=1)
    from bot import finaliser
    finaliser("comment prier")


if __name__ == "__main__":
    main()

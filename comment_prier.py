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
    # A partir du n.o 9 : des questions concretes, auxquelles le passage
    # repond tel qu'il est ecrit (BC, 19 dec. 2026 : test).
    ("COMMENT PRIER QUAND LES MOTS MANQUENT ?", "Romains 8:26-27"),
    ("POURQUOI PRIER À PLUSIEURS ?", "Matthieu 18:19-20"),
    ("JÉSUS PRIAIT-IL LONGTEMPS ?", "Luc 6:12"),
    ("AU NOM DE QUI PRIER ?", "Jean 16:23-24"),
    ("QUE FAIRE QUAND ON SE LASSE DE PRIER ?", "Luc 18:1"),
    ("COMMENT PRIER FACE À LA TENTATION ?", "Matthieu 26:41"),
    ("COMMENT PRIER QUAND ON EST INQUIET ?", "Philippiens 4:6-7"),
    ("PEUT-ON PRIER SANS CESSE ?", "1 Thessaloniciens 5:16-18"),
    ("POUR QUI FAUT-IL PRIER ?", "1 Timothée 2:1-2"),
    ("FAUT-IL PRIER POUR SES ENNEMIS ?", "Matthieu 5:44"),
    ("PEUT-ON PRIER AVEC DE LA COLÈRE ?", "1 Timothée 2:8"),
    ("POURQUOI CERTAINES PRIÈRES RESTENT SANS RÉPONSE ?", "Jacques 4:2-3"),
    ("COMMENT PRIER QUAND ON NE SAIT PAS QUOI DÉCIDER ?", "Jacques 1:5-6"),
    ("COMMENT PRIER QUAND ON SOUFFRE ?", "Jacques 5:13-16"),
    ("PEUT-ON S'APPROCHER DE DIEU AVEC ASSURANCE ?", "Hébreux 4:16"),
    ("COMMENT SAVOIR QUE DIEU NOUS ÉCOUTE ?", "1 Jean 5:14-15"),
    ("DIEU EST-IL PROCHE QUAND ON PRIE ?", "Psaumes 145:18"),
    ("DIEU RÉPOND-IL QUAND ON L'INVOQUE ?", "Jérémie 33:3"),
    ("COMMENT CHERCHER DIEU DANS LA PRIÈRE ?", "Jérémie 29:12-13"),
    ("DIEU ENTEND-IL AVANT QU'ON PARLE ?", "Ésaïe 65:24"),
    ("DIEU ÉCOUTE-T-IL TOUTES LES PRIÈRES ?", "Proverbes 15:29"),
    ("VERS QUI ÉLEVER SON CŒUR ?", "Lamentations 3:41"),
    ("COMMENT PRIER POUR SON PAYS ?", "2 Chroniques 7:13-14"),
    ("COMMENT PERSÉVÉRER DANS LA PRIÈRE ?", "Colossiens 4:2"),
    ("FAUT-IL PRIER EN TOUT TEMPS ?", "Éphésiens 6:18"),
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
    for nom in ("Dieu", "Jésus", "Éternel"):      # noms propres apres .lower()
        q = q.replace(" " + nom.lower(), " " + nom)
    return {
        "id": f"comment-prier-{rang:03d}-" + "".join(c if c.isalnum() else "-" for c in ref.lower()),
        "nom_serie": "Comment prier ?", "reference_finale": ref,
        "playlist": "prieres", "registre": REGISTRE, "telegram": False,
        "publication": {
            # une question complete fait le titre seule ; sinon « Comment prier ? »
            "titre_youtube": (f"{q} 🙏 | {ref} | Bible LSG 1910" if q.endswith("?") and len(q) > 22
                              else f"Comment prier ? 🙏 | {q} | {ref} | Bible LSG 1910"),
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

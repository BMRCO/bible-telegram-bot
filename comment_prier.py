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
    # A partir du n.o 12 (BC, 22 dec. 2026) : questions de la vie, peu de mots
    # religieux ; le passage repond tel qu'il est ecrit, sans inventer de pratique.
    # Une priere vecue dans la Bible est montree comme un exemple (foi, confiance,
    # perseverance dans un moment difficile), pas comme une regle.
    ("AVANT UN CHOIX IMPORTANT, QUE FAIT JÉSUS ?", "Luc 6:12-13"),
    ("QUE FAIRE QUAND ON SE LASSE DE PRIER ?", "Luc 18:1"),
    ("QUE DIT DIEU À JÉRÉMIE EN PRISON ?", "Jérémie 33:1-3"),
    ("QUE FAIRE FACE À LA TENTATION ?", "Matthieu 26:41"),
    ("QUE FAIRE QUAND ON EST INQUIET ?", "Philippiens 4:6-7"),
    ("QUE DIT DIEU AUX EXILÉS DE BABYLONE ?", "Jérémie 29:10-13"),
    ("COMMENT GARDER LA JOIE ?", "1 Thessaloniciens 5:16-18"),
    ("POUR QUI PRIER ?", "1 Timothée 2:1-2"),
    ("QUE FAIRE DE SES ENNEMIS ?", "Matthieu 5:44"),
    ("QUE RÉPOND DIEU À LA PRIÈRE DE SALOMON ?", "2 Chroniques 7:11-14"),
    ("PEUT-ON PRIER EN COLÈRE ?", "1 Timothée 2:8"),
    ("DEMANDE-T-ON PARFOIS MAL ?", "Jacques 4:2-3"),
    ("QUE FAIRE QUAND ON MANQUE DE SAGESSE ?", "Jacques 1:5-6"),
    ("QUE FAIRE QUAND ON SOUFFRE ?", "Jacques 5:13-16"),
    ("QUE PROMET JÉSUS À CELUI QUI DEMANDE ?", "Jean 16:23-24"),
    ("QUAND DIEU NOUS ÉCOUTE-T-IL ?", "1 Jean 5:14-15"),
    ("DIEU EST-IL PROCHE QUAND ON PRIE ?", "Psaumes 145:18"),
    ("DIEU ÉCOUTE-T-IL TOUTES LES PRIÈRES ?", "Proverbes 15:29"),
    ("COMMENT PERSÉVÉRER ?", "Colossiens 4:2"),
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
    for nom in ("Dieu", "Jésus", "Éternel", "Jérémie", "Babylone", "Salomon"):  # noms propres apres .lower()
        q = q.replace(" " + nom.lower(), " " + nom)
    return {
        "id": f"comment-prier-{rang:03d}-" + "".join(c if c.isalnum() else "-" for c in ref.lower()),
        "nom_serie": "Comment prier ?", "reference_finale": ref,
        "playlist": "prieres", "registre": REGISTRE, "telegram": False, "tiktok": False,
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

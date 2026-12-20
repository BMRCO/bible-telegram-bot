"""
royaume.py : Shorts « Le royaume de Dieu » (BC, 21 dec. 2026 : « tudo o que
Jesus falou sobre o reino »).

Une question concrete en haut de l'ecran, a laquelle le passage repond, puis
les paroles de Jesus lues telles qu'elles sont ecrites (LSG 1910), sans
explication. Exception de BC a « une passage, une serie » (certaines paraboles
du royaume sortent aussi dans les paraboles narrees et les lectures pour dormir).
Une lecture longue reprend ensuite tous les passages (compilations_audio.json,
id « royaume-de-dieu »). Voix, fonds et sons des Shorts de priere (priere_short.py).

Usage :
  python royaume.py            -> le Short suivant, publie
  python royaume.py --essai    -> rendu seul (echantillons/)
"""
import json
import sys

import lire_comprendre as lc
import priere_short as ps

PROGRES = "progress_royaume.json"
REGISTRE = "royaume_publies.json"
PLAYLIST = "👑 Le royaume de Dieu | Paroles de Jésus | Louis Segond 1910"

# (question a l'ecran, passage) ; la liste ne recommence pas.
LISTE = [
    ("LE ROYAUME DE DIEU EST-IL PROCHE ?", "Marc 1:14-15"),
    ("POURQUOI JÉSUS A-T-IL ÉTÉ ENVOYÉ ?", "Luc 4:42-43"),
    ("OÙ EST LE ROYAUME DE DIEU ?", "Luc 17:20-21"),
    ("LE ROYAUME DE JÉSUS EST-IL DE CE MONDE ?", "Jean 18:36"),
    ("COMMENT VOIR LE ROYAUME DE DIEU ?", "Jean 3:3-5"),
    ("QUE FAUT-IL CHERCHER PREMIÈREMENT ?", "Matthieu 6:31-33"),
    ("À QUI EST LE ROYAUME DES CIEUX ?", "Matthieu 5:3-10"),
    ("QUI EST LE PLUS GRAND DANS LE ROYAUME ?", "Matthieu 18:1-4"),
    ("COMMENT RECEVOIR LE ROYAUME DE DIEU ?", "Marc 10:13-15"),
    ("EST-IL DIFFICILE AUX RICHES D'ENTRER ?", "Marc 10:23-25"),
    ("QUI ENTRERA DANS LE ROYAUME DES CIEUX ?", "Matthieu 7:21"),
    ("QUELLE JUSTICE POUR ENTRER DANS LE ROYAUME ?", "Matthieu 5:19-20"),
    ("PEUT-ON REGARDER EN ARRIÈRE ?", "Luc 9:59-62"),
    ("QUI N'EST PAS LOIN DU ROYAUME DE DIEU ?", "Marc 12:32-34"),
    ("COMMENT GRANDIT LE ROYAUME DES CIEUX ?", "Matthieu 13:31-33"),
    ("QUI FAIT POUSSER LA SEMENCE ?", "Marc 4:26-29"),
    ("QUE VAUT LE ROYAUME DES CIEUX ?", "Matthieu 13:44-46"),
    ("LE PÈRE VEUT-IL NOUS DONNER LE ROYAUME ?", "Luc 12:31-32"),
    ("QUI EST PLUS GRAND QUE JEAN-BAPTISTE ?", "Matthieu 11:11"),
    ("D'OÙ VIENDRONT CEUX DU ROYAUME ?", "Luc 13:29-30"),
    ("QUAND JÉSUS BOIRA-T-IL DE NOUVEAU ?", "Luc 22:15-18"),
    ("LA BONNE NOUVELLE DU ROYAUME SERA-T-ELLE PRÊCHÉE PARTOUT ?", "Matthieu 24:14"),
    ("QUI HÉRITERA DU ROYAUME ?", "Matthieu 25:34"),
    ("JÉSUS EST-IL ROI ?", "Jean 18:37"),
]


def moment(question):
    m = dict(ps.moment_theme("confiance"))
    m.update({
        "titre": question, "nom": "Le royaume de Dieu", "emoji": "👑",
        "hashtags": "#RoyaumeDeDieu #Jésus #Bible #LouisSegond #ParoleDeDieu",
        "tags": ["royaume de Dieu", "royaume des cieux", "paroles de Jésus", "Bible", "Louis Segond"],
    })
    return m


def episode(rang, question, ref, texte):
    q = question[:1] + question[1:].lower()
    for nom in ("Dieu", "Jésus", "Jean-Baptiste", "Père"):    # noms propres apres .lower()
        q = q.replace(" " + nom.lower(), " " + nom)
    return {
        "id": f"royaume-{rang:03d}-" + "".join(c if c.isalnum() else "-" for c in ref.lower()),
        "nom_serie": "Le royaume de Dieu", "reference_finale": ref,
        "playlist": "royaume", "registre": REGISTRE, "telegram": False,
        "publication": {
            "titre_youtube": f"{q} 👑 | {ref} | Bible LSG 1910",
            "texte": f"« {texte} »\n\n{ref}, Bible Louis Segond 1910.",
            "hashtags": "#RoyaumeDeDieu #Jésus #Bible #LouisSegond #ParoleDeDieu",
            "tags": ["royaume de Dieu", "royaume des cieux", "paroles de Jésus", "Bible", "Louis Segond"],
        },
    }


def creer_playlist():
    """Cree la playlist de la serie si elle n'existe pas encore."""
    try:
        import os
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        import yt_playlists as yp
        creds = Credentials(token=None, refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
                            client_id=os.environ["YOUTUBE_CLIENT_ID"],
                            client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
                            token_uri="https://oauth2.googleapis.com/token", scopes=None)
        creds.refresh(Request())
        yt = build("youtube", "v3", credentials=creds)
        if yp._norm(PLAYLIST) in yp._charger_index(yt):
            return
        yt.playlists().insert(part="snippet,status", body={
            "snippet": {"title": PLAYLIST, "defaultLanguage": "fr",
                        "description": "Tout ce que Jésus a dit sur le royaume de Dieu, lu dans le texte "
                                       "de la Bible Louis Segond 1910 (domaine public), sans commentaire "
                                       "ajouté. La Bible complète, gratuite et sans publicité : LaBible.app."},
            "status": {"privacyStatus": "public"}}).execute()
        yp._index = None                          # relire l'index au rangement
        print(f"➕ Playlist créée : {PLAYLIST}")
    except Exception as e:
        print(f"⚠️  Playlist non créée : {str(e)[:200]}")


def main():
    essai = "--essai" in sys.argv
    progres = ps.charger(PROGRES, {"rang": 0})
    rang = progres.get("rang", 0)
    if rang >= len(LISTE):
        print("🏁 Le royaume de Dieu : série terminée.")
        return
    question, ref = LISTE[rang]
    print(f"👑 Le royaume de Dieu n.º {rang + 1} : {question} ({ref})")
    video, texte = ps.produire("royaume", rang, ref, moment(question))
    if essai:
        return
    creer_playlist()
    lc.publier_episode(episode(rang, question, ref, texte), video)
    ps.envoyer_tiktok("royaume", rang, ref, moment(question))
    progres["rang"] = rang + 1                   # apres la publication seulement
    json.dump(progres, open(PROGRES, "w"), ensure_ascii=False, indent=1)
    from bot import finaliser
    finaliser("royaume")


if __name__ == "__main__":
    main()

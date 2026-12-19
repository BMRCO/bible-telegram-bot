"""
accueil_chaine.py : les sections de la page d'accueil de la chaine YouTube.

Decision de BC (19 dec. 2026) : les premieres sections visibles etaient surtout
la Bible audio par livre. Trois portes d'entree passent tout en haut, dans cet
ordre : La Bible pour dormir, Apprendre a lire la Bible, Prieres de la Bible.
Les autres sections restent, dans leur ordre, juste en dessous.

  python scripts/accueil_chaine.py              -> affiche les sections
  python scripts/accueil_chaine.py --appliquer  -> place les trois en tete

Les sections de RETIRER sortent d'abord (limite de 12).
Une section deja presente pour l'une de ces playlists est deplacee (update),
pas recreee. Cout : ~50 unites de quota par section ecrite.
"""
import os
import sys

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from youtube_garde import verifier_chaine  # noqa: E402
from yt_playlists import PLAYLISTS  # noqa: E402

EN_TETE = ["dormir", "apprendre_lire", "prieres"]
# Limite YouTube : 12 sections. BC (19 dec. 2026, option « A ») : ces trois
# sections sortent de l'accueil (les playlists restent sur la chaine).
RETIRER = ["semaine_sainte", "psaume_soir", "prophetie", "proverbe"]
# La limite est en fait de 10 : « Toutes les playlists » sort aussi (BC, 19 dec.),
# avec Sagesse Biblique (cle « proverbe »).
RETIRER_TYPES = ["allplaylists"]


def client():
    creds = Credentials(token=None, refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
                        client_id=os.environ["YOUTUBE_CLIENT_ID"],
                        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
                        token_uri="https://oauth2.googleapis.com/token", scopes=None)
    creds.refresh(Request())
    return build("youtube", "v3", credentials=creds)


def playlists_par_titre(yt):
    res, page = {}, None
    while True:
        r = yt.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=page).execute()
        for p in r.get("items", []):
            res[p["snippet"]["title"].strip()] = p["id"]
        page = r.get("nextPageToken")
        if not page:
            return res


def sections(yt):
    r = yt.channelSections().list(part="snippet,contentDetails", mine=True).execute()
    return sorted(r.get("items", []), key=lambda s: s["snippet"].get("position", 99))


def afficher(yt, titres):
    noms = {v: k for k, v in titres.items()}
    print("=====SECTIONS=====")
    for s in sections(yt):
        pl = s.get("contentDetails", {}).get("playlists", [])
        print(s["snippet"].get("position"), s["snippet"]["type"],
              s["snippet"].get("title", ""), [noms.get(p, p) for p in pl])
    print("=====FIN=====")


def main():
    yt = client()
    ch = verifier_chaine(yt)
    titres = playlists_par_titre(yt)
    afficher(yt, titres)
    if "--appliquer" not in sys.argv:
        return
    voulues = []
    for cle in EN_TETE:
        t = PLAYLISTS[cle].strip()
        if t not in titres:
            print(f"⚠️  Playlist introuvable sur la chaine : {t}")
            sys.exit(1)
        voulues.append(titres[t])
    for cle in RETIRER:
        pid = titres.get(PLAYLISTS[cle].strip())
        for s in sections(yt):
            if pid and s.get("contentDetails", {}).get("playlists") == [pid]:
                yt.channelSections().delete(id=s["id"]).execute()
                print(f"➖ Section retiree de l'accueil : {PLAYLISTS[cle]}")
    for s in sections(yt):
        if s["snippet"]["type"].lower() in RETIRER_TYPES:
            yt.channelSections().delete(id=s["id"]).execute()
            print(f"➖ Section retiree de l'accueil : {s['snippet']['type']}")
    # l'API renvoie les types en minuscules (« singleplaylist ») ; une section
    # en double pour la meme playlist est retiree (une seule par playlist)
    vues = set()
    for s in sections(yt):
        pl = tuple(s.get("contentDetails", {}).get("playlists", []))
        if s["snippet"]["type"].lower() == "singleplaylist" and pl in vues:
            yt.channelSections().delete(id=s["id"]).execute()
            print(f"➖ Section en double retiree : {pl}")
        vues.add(pl)
    existantes = sections(yt)
    for pos, pid in enumerate(voulues):
        deja = [s for s in existantes if s["snippet"]["type"].lower() == "singleplaylist"
                and s.get("contentDetails", {}).get("playlists") == [pid]]
        if deja:
            s = deja[0]
            body = {"id": s["id"], "snippet": dict(s["snippet"], position=pos),
                    "contentDetails": s["contentDetails"]}
            body["snippet"].pop("channelId", None)
            yt.channelSections().update(part="snippet,contentDetails", body=body).execute()
            print(f"↕️  Section deplacee en position {pos} : {pid}")
        else:
            yt.channelSections().insert(part="snippet,contentDetails", body={
                "snippet": {"type": "singlePlaylist", "position": pos},
                "contentDetails": {"playlists": [pid]},
            }).execute()
            print(f"➕ Section ajoutee en position {pos} : {pid}")
    afficher(yt, titres)
    tete = [s.get("contentDetails", {}).get("playlists") for s in sections(yt)[:3]]
    if tete != [[p] for p in voulues]:
        print("⚠️  Les trois premieres sections ne sont pas celles attendues")
        sys.exit(1)
    print("✅ Accueil : Dormir, Apprendre a lire, Prieres en tete")


if __name__ == "__main__":
    main()

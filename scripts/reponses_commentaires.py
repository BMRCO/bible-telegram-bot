"""reponses_commentaires.py : repondre aux commentaires des spectateurs.

Deux etapes, toujours avec l'accord de BC entre les deux :
  MODE=lister   : imprime (balises =====COMMENTAIRES=====) les commentaires
                  recents des spectateurs auxquels la chaine n'a pas encore
                  repondu. Lecture seule.
  MODE=repondre : publie les reponses approuvees par BC, lues dans
                  reponses_commentaires.json :
                  [{"parent": "<id du commentaire>", "texte": "..."}]
                  puis vide le fichier et note les ids dans reponses_faites.json.
Quota : 1 unite par page lue, 50 par reponse. N'affiche jamais de secret.
"""
import json
import os
import sys

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

RACINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RACINE)
from youtube_garde import verifier_chaine  # noqa: E402

MODE = os.environ.get("MODE", "lister")
PAGES = int(os.environ.get("PAGES") or 4)          # 100 fils par page
A_FAIRE = os.path.join(RACINE, "reponses_commentaires.json")
FAITES = os.path.join(RACINE, "reponses_faites.json")


def client():
    creds = Credentials(token=None, refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
                        client_id=os.environ["YOUTUBE_CLIENT_ID"],
                        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
                        token_uri="https://oauth2.googleapis.com/token", scopes=None)
    creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds)
    verifier_chaine(yt)
    return yt


def charger(p, defaut):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return defaut


def lister(yt):
    chaine = yt.channels().list(part="id", mine=True).execute()["items"][0]["id"]
    faites = set(charger(FAITES, []))
    titres, sortie = {}, []
    req = yt.commentThreads().list(part="snippet,replies", allThreadsRelatedToChannelId=chaine,
                                   order="time", maxResults=100, textFormat="plainText")
    for _ in range(PAGES):
        if req is None:
            break
        rep = req.execute()
        for th in rep.get("items", []):
            top = th["snippet"]["topLevelComment"]
            s = top["snippet"]
            if s.get("authorChannelId", {}).get("value") == chaine or top["id"] in faites:
                continue
            reponses = (th.get("replies") or {}).get("comments", [])
            if any(r["snippet"].get("authorChannelId", {}).get("value") == chaine for r in reponses):
                continue
            sortie.append({"id": top["id"], "video": s.get("videoId"), "auteur": s.get("authorDisplayName"),
                           "date": s.get("publishedAt", "")[:10], "texte": s.get("textDisplay", "")[:500],
                           "likes": s.get("likeCount", 0)})
        req = yt.commentThreads().list_next(req, rep)
    vids = list({c["video"] for c in sortie if c["video"]})
    for i in range(0, len(vids), 50):
        for v in yt.videos().list(part="snippet", id=",".join(vids[i:i + 50])).execute().get("items", []):
            titres[v["id"]] = v["snippet"]["title"]
    for c in sortie:
        c["titre"] = titres.get(c["video"], "")
    print("=====COMMENTAIRES=====")
    print(json.dumps(sortie, ensure_ascii=False))
    print("=====FIN=====")
    print(f"{len(sortie)} commentaire(s) sans reponse de la chaine")


def repondre(yt):
    a_faire = charger(A_FAIRE, [])
    faites = charger(FAITES, [])
    for r in a_faire:
        if r["parent"] in faites or not r.get("texte"):
            continue
        try:
            yt.comments().insert(part="snippet", body={"snippet": {
                "parentId": r["parent"], "textOriginal": r["texte"]}}).execute()
            faites.append(r["parent"])
            print(f"✅ reponse publiee ({r['parent'][:12]}…)")
        except Exception as e:
            print(f"::warning::reponse non publiee ({r['parent'][:12]}…) : {str(e)[:160]}")
    json.dump(faites, open(FAITES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump([], open(A_FAIRE, "w", encoding="utf-8"))


if __name__ == "__main__":
    yt = client()
    repondre(yt) if MODE == "repondre" else lister(yt)

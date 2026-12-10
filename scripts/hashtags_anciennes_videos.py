"""Hashtags des videos deja publiees (BC, 10 dec. 2026 : « sim, faz » pour les
200 videos les plus vues). Meme regle que pour les nouveaux envois
(youtube_garde.hashtags_youtube) ; seule la derniere ligne de hashtags de la
description change, le reste du texte est garde tel quel.

50 unites de quota par video modifiee : MAX par passage. Une video deja
traitee ne change plus (la regle donne le meme resultat) et n'est pas renvoyee.

  APPLIQUER=1 : modifie pour de bon ; sinon : essai (montre les changements)
  TOP=200     : nombre de videos, des plus vues aux moins vues
  MAX=90      : modifications maximum dans ce passage
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bible_audio as ba  # noqa: E402
from youtube_garde import hashtags_youtube, verifier_chaine  # noqa: E402

APPLIQUER = os.environ.get("APPLIQUER") == "1"
TOP = int(os.environ.get("TOP") or 200)
MAX = int(os.environ.get("MAX") or 90)
CHAMPS = ("title", "description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage")


def main():
    yt = ba.youtube_client()
    verifier_chaine(yt)
    ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, req = [], yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50)
    while req is not None:
        res = req.execute()
        ids += [it["contentDetails"]["videoId"] for it in res.get("items", [])]
        req = yt.playlistItems().list_next(req, res)
    videos = []
    for k in range(0, len(ids), 50):
        res = yt.videos().list(part="snippet,statistics", id=",".join(ids[k:k + 50])).execute()
        videos += res.get("items", [])
    videos.sort(key=lambda v: int(v.get("statistics", {}).get("viewCount", 0) or 0), reverse=True)
    print(f"{len(videos)} videos sur la chaine ; {TOP} plus vues examinees")

    faits = deja = sans = 0
    for v in videos[:TOP]:
        sn = v["snippet"]
        corps = {"snippet": {c: sn[c] for c in CHAMPS if c in sn}}
        avant = corps["snippet"].get("description", "")
        apres = hashtags_youtube(corps)["snippet"]["description"]
        if apres == avant:
            sans += 1 if "#" not in avant else 0
            deja += 1 if "#" in avant else 0
            continue
        if faits >= MAX:
            break
        vues = v.get("statistics", {}).get("viewCount", "0")
        print(f"- {v['id']} ({vues} vues) {sn['title'][:60]}")
        print(f"    avant : {avant.rstrip().split(chr(10))[-1][:160]}")
        print(f"    apres : {apres.split(chr(10))[-1]}")
        if APPLIQUER:
            yt.videos().update(part="snippet", body={"id": v["id"], **corps}).execute()
        faits += 1
    reste = sum(1 for v in videos[:TOP]
                if hashtags_youtube({"snippet": {"title": v["snippet"]["title"],
                                                 "description": v["snippet"].get("description", "")}})
                ["snippet"]["description"] != v["snippet"].get("description", "")) - (faits if APPLIQUER else 0)
    print(f"Modifiees : {faits} ({'pour de bon' if APPLIQUER else 'essai'}) ; deja en ordre : {deja} ; "
          f"sans hashtags : {sans} ; restent a modifier : {max(reste, 0)}")


if __name__ == "__main__":
    main()

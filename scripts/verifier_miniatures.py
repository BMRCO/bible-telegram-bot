"""Liste les videos de la chaine sans miniature personnalisee (BC, 26 dec. 2026 :
« Confère se todos têm capa »). Lecture seule : ne publie et ne modifie rien.
contentDetails.hasCustomThumbnail n'est lisible que par le proprietaire."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bible_audio as ba  # noqa: E402
from youtube_garde import verifier_chaine  # noqa: E402


def secondes(d):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    j, h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0, 0)
    return j * 86400 + h * 3600 + mi * 60 + s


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
        videos += yt.videos().list(part="snippet,contentDetails,status",
                                   id=",".join(ids[k:k + 50])).execute().get("items", [])
    connus = [v for v in videos if "hasCustomThumbnail" in v["contentDetails"]]
    print(f"BILAN videos={len(videos)} champ_lisible={len(connus)} "
          f"avec={sum(v['contentDetails'].get('hasCustomThumbnail') is True for v in videos)}")
    for v in sorted(videos, key=lambda v: v["snippet"]["publishedAt"]):
        if v["contentDetails"].get("hasCustomThumbnail") is True:
            continue
        maxi = v["snippet"].get("thumbnails", {}).get("standard", {})
        print("SANS|" + "|".join([v["id"], v["snippet"]["publishedAt"][:10],
                                  str(secondes(v["contentDetails"].get("duration"))),
                                  v["status"]["privacyStatus"],
                                  f"{maxi.get('width')}x{maxi.get('height')}",
                                  v["snippet"]["title"].replace("|", "/")]))


if __name__ == "__main__":
    main()

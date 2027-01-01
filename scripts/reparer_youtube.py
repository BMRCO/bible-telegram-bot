"""Termine sur YouTube ce qu'un envoi n'a pas pu faire faute de quota (BC, 11 dec.
2026 : « vai colocando tudo em ordem, mesmo que demore, com equilibrio com a
quota »). La video est deja publiee ; on ne renvoie rien d'autre.

  PSAUME="videoId:118"   vignette, playlist et commentaire d'une meditation de Psaume
  PLAYLIST="videoId:cle" range un Short dans sa playlist (cle de yt_playlists ou categorie de bot.py)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bible_audio as ba  # noqa: E402
import yt_playlists  # noqa: E402
from youtube_garde import verifier_chaine  # noqa: E402

yt = ba.youtube_client()
verifier_chaine(yt)

if os.environ.get("PSAUME"):
    from googleapiclient.http import MediaFileUpload
    import psaume_meditation as pm
    import yt_commentaire
    vid, num = os.environ["PSAUME"].split(":")
    num = int(num)
    thumb = pm.vignette_audio(num, None, out="thumb_psaume.png")
    yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(thumb, mimetype="image/png")).execute()
    print(f"✅ Vignette {vid}")
    pm._extras_youtube(yt, vid, num)
    yt_commentaire.commenter(yt, vid, f"{pm.APP_URL}/lsg/{pm.LIVRE['slug']}/{num}",
                             titre=pm._tete(num), audio=True)

if os.environ.get("PLAYLIST"):
    vid, cle = os.environ["PLAYLIST"].split(":")
    if cle not in yt_playlists.PLAYLISTS:
        cle = yt_playlists.cle_pour_categorie(cle, 7)
    yt_playlists.ranger(yt, vid, cle)
    print(f"✅ {vid} range dans « {cle} »")

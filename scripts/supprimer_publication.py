"""Supprime une publication deja faite, sur demande explicite de BC (10 dec. 2026 :
priere du soir d'Etienne, Actes 7:59-60). Les identifiants viennent du journal
du run de publication. Telegram n'est pas traite : le bot ne garde pas l'id du
message ; BC le supprime a la main.

Variables : YT, FB, IG, IG_STORY, THREADS (identifiants, vides = ignore).
"""
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bible_audio as ba  # noqa: E402
from youtube_garde import verifier_chaine  # noqa: E402

FB_TOKEN = os.environ.get("FB_PAGE_TOKEN", "")
TH_TOKEN = os.environ.get("THREADS_ACCESS_TOKEN", "")
ok = True


def rapport(nom, r):
    global ok
    bon = r.status_code == 200 or r.status_code == 204
    ok &= bon
    print(("✅ " if bon else "❌ ") + f"{nom} : HTTP {r.status_code} {r.text[:200] if not bon else ''}")


if os.environ.get("YT"):
    yt = ba.youtube_client()
    verifier_chaine(yt)
    try:
        yt.videos().delete(id=os.environ["YT"]).execute()
        print(f"✅ YouTube {os.environ['YT']} supprimee")
    except Exception as e:  # noqa: BLE001
        ok = False
        print(f"❌ YouTube : {e}")
for nom, cle in (("Facebook", "FB"), ("Instagram reel", "IG"), ("Instagram story", "IG_STORY")):
    if os.environ.get(cle):
        rapport(nom, requests.delete(f"https://graph.facebook.com/v25.0/{os.environ[cle]}",
                                     params={"access_token": FB_TOKEN}, timeout=60))
if os.environ.get("THREADS"):
    rapport("Threads", requests.delete(f"https://graph.threads.net/v1.0/{os.environ['THREADS']}",
                                       params={"access_token": TH_TOKEN}, timeout=60))
sys.exit(0 if ok else 1)

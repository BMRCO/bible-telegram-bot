"""Bilan du test de titres (retitrage_test.json, 30 nov. 2026) : vues actuelles
des 20 Shorts retitres et des 20 temoins. Lecture seule (1 unite de quota par
lot de 50). Ecrit bilan_retitrage.json, publie sur la branche bilan-retitrage."""
import json
import os
import sys

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
d = json.load(open(os.path.join(RACINE, "retitrage_test.json"), encoding="utf-8"))
cred = Credentials(None, refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
                   client_id=os.environ["YOUTUBE_CLIENT_ID"], client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
                   token_uri="https://oauth2.googleapis.com/token")
cred.refresh(Request())
yt = build("youtube", "v3", credentials=cred)
ids = [v["id"] for v in d["test"] + d["temoins"]]
vues = {}
for i in range(0, len(ids), 50):
    for it in yt.videos().list(part="statistics,snippet", id=",".join(ids[i:i + 50])).execute()["items"]:
        vues[it["id"]] = (int(it["statistics"].get("viewCount", 0)), it["snippet"]["title"])
out = {"date_test": d["date"], "test": [], "temoins": []}
for g in ("test", "temoins"):
    for v in d[g]:
        a, t = vues.get(v["id"], (None, None))
        base = v.get("vues_au_changement", v["vues_avant"])
        out[g].append({"id": v["id"], "ref": v["ref"], "titre_actuel": t, "base": base, "maintenant": a,
                       "gain": None if a is None else a - base, "retitre": "nouveau_titre" in v})
json.dump(out, open("bilan_retitrage.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False)[:500])

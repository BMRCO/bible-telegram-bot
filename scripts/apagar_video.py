#!/usr/bin/env python3
"""Supprime UNE video YouTube et le post Facebook qui la partage, sur demande
explicite de BC (30 nov. 2026 : « sim apaga », Psaumes 1 à 75 pour dormir, a
refaire avec une musique variee). VIDEO_ID est obligatoire ; si COMPILATION est
donnee, la lecture est retiree de videos_compilations.json et de
progress_compilations.json pour pouvoir etre refaite."""
import json
import os
import sys

import requests
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

sys.path.insert(0, ".")
from youtube_garde import verifier_chaine  # noqa: E402

VID = os.environ["VIDEO_ID"].strip()
COMP = os.environ.get("COMPILATION", "").strip()

creds = Credentials(token=None, refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
                    client_id=os.environ["YOUTUBE_CLIENT_ID"],
                    client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
                    token_uri="https://oauth2.googleapis.com/token", scopes=None)
creds.refresh(Request())
yt = build("youtube", "v3", credentials=creds)
verifier_chaine(yt)
items = yt.videos().list(part="snippet", id=VID).execute().get("items", [])
if items:
    print(f"🗑️  YouTube : {items[0]['snippet']['title']}")
    yt.videos().delete(id=VID).execute()
    print("✅ video supprimee")
else:
    print("= video deja absente")

page, jeton = os.environ.get("FB_PAGE_ID", ""), os.environ.get("FB_PAGE_TOKEN", "")
if page and jeton:
    r = requests.get(f"https://graph.facebook.com/v21.0/{page}/posts",
                     params={"fields": "id,message,attachments{url,target}", "limit": 40,
                             "access_token": jeton}, timeout=30)
    for p in r.json().get("data", []):
        if VID in json.dumps(p):
            d = requests.delete(f"https://graph.facebook.com/v21.0/{p['id']}",
                                params={"access_token": jeton}, timeout=30)
            print(f"{'✅' if d.ok else '⚠️ '} Facebook : post {p['id']} supprime ({d.status_code})")

if COMP:
    v = json.load(open("videos_compilations.json", encoding="utf-8"))
    v.pop(COMP, None)
    json.dump(v, open("videos_compilations.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    pr = json.load(open("progress_compilations.json", encoding="utf-8"))
    pr["faites"] = [x for x in pr.get("faites", []) if x != COMP]
    json.dump(pr, open("progress_compilations.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"↩️  {COMP} pourra etre refaite")

#!/usr/bin/env python3
"""Test de titres (BC, 30 nov. 2026 : « muda alguns títulos antigos, os que têm mais
vistas, para testar a evolução »). Les 20 Shorts du groupe « test » de
retitrage_test.json prennent le titre « passage exact du verset » | ref | Bible LSG 1910 ;
les 20 « temoins » ne bougent pas. L'ancien titre reste dans le fichier : on peut
revenir en arriere avec RESTAURER=1. Rien d'autre n'est modifie."""
import json
import os
import re
import sys

sys.path.insert(0, ".")
import bot  # noqa: E402
from bot import clean_text, strip_rubric, BOOK_NAME_MAP  # noqa: E402
from google.oauth2.credentials import Credentials  # noqa: E402
from google.auth.transport.requests import Request  # noqa: E402
from googleapiclient.discovery import build  # noqa: E402
from youtube_garde import verifier_chaine  # noqa: E402

F = "retitrage_test.json"
RESTAURER = os.environ.get("RESTAURER") == "1"


def texte_ref(ref):
    m = re.match(r"^(.+?) (\d+):(\d+)(?:-(\d+))?$", ref)
    livre = BOOK_NAME_MAP.get(m.group(1), m.group(1))
    ch, v1, v2 = int(m.group(2)), int(m.group(3)), int(m.group(4) or m.group(3))
    vs = [x["text"] for x in bot.load_json("bible/lsg1910.json")["verses"]
          if x["book_name"] == livre and x["chapter"] == ch and v1 <= x["verse"] <= v2]
    return " ".join(clean_text(strip_rubric(t)) for t in vs)


def main():
    data = json.load(open(F, encoding="utf-8"))
    creds = Credentials(token=None, refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
                        client_id=os.environ["YOUTUBE_CLIENT_ID"],
                        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
                        token_uri="https://oauth2.googleapis.com/token", scopes=None)
    creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds)
    verifier_chaine(yt)
    for e in data["test"]:
        item = yt.videos().list(part="snippet,statistics", id=e["id"]).execute()["items"][0]
        sn = item["snippet"]
        if RESTAURER:
            nouveau = e["ancien_titre"]
        elif e.get("nouveau_titre"):
            print(f"= {e['ref']} : deja retitre")
            continue
        else:
            nouveau = bot.titre_avec_phrase(e["ref"], texte_ref(e["ref"]), None)
            if not nouveau:
                print(f"= {e['ref']} : pas de passage verifie, titre inchange")
                continue
        e["vues_au_changement"] = int(item["statistics"].get("viewCount", 0))
        e["nouveau_titre"] = nouveau
        if sn["title"] == nouveau:
            print(f"= {e['ref']} : deja a jour")
            continue
        corps = {"id": e["id"], "snippet": {"title": nouveau, "description": sn.get("description", ""),
                                            "categoryId": sn["categoryId"], "tags": sn.get("tags", []),
                                            "defaultLanguage": sn.get("defaultLanguage", "fr")}}
        yt.videos().update(part="snippet", body=corps).execute()
        print(f"✅ {sn['title']}  ->  {nouveau}")
    json.dump(data, open(F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

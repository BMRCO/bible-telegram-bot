"""
description_chaine.py : lire ou remplacer la description de la chaine YouTube.

  python scripts/description_chaine.py              -> affiche la description actuelle
  python scripts/description_chaine.py --ecrire     -> remplace par description_chaine.txt

La nouvelle description est un texte public : elle n'est ecrite qu'apres
l'accord de BC (4 dec. 2026). Seule la description change : titre, mots-cles
et autres reglages de la chaine sont renvoyes tels quels.
"""
import os
import sys

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from youtube_garde import verifier_chaine  # noqa: E402

FICHIER = "description_chaine.txt"


def main():
    creds = Credentials(token=None, refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
                        client_id=os.environ["YOUTUBE_CLIENT_ID"],
                        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
                        token_uri="https://oauth2.googleapis.com/token", scopes=None)
    creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds)
    verifier_chaine(yt)
    ch = yt.channels().list(part="brandingSettings", mine=True).execute()["items"][0]
    bs = ch["brandingSettings"]
    print("=====DESCRIPTION-ACTUELLE=====")
    print(bs.get("channel", {}).get("description", ""))
    print("=====FIN=====")
    if "--ecrire" not in sys.argv:
        return
    nouvelle = open(FICHIER, encoding="utf-8").read().strip()
    bs.setdefault("channel", {})["description"] = nouvelle
    yt.channels().update(part="brandingSettings",
                         body={"id": ch["id"], "brandingSettings": bs}).execute()
    relu = yt.channels().list(part="brandingSettings", mine=True).execute()["items"][0]
    ok = relu["brandingSettings"]["channel"].get("description", "").strip() == nouvelle
    print("✅ Description remplacee" if ok else "⚠️  Relue differente apres ecriture")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()

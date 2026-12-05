"""importer_musique.py : telecharge les musiques libres (CC0) de
musiques_a_importer.json dans music_meditation/, en mp3, et note leur
provenance et leur licence dans music_meditation/LICENCES.md (utile pour
contester une revendication Content ID abusive).

Format de musiques_a_importer.json :
  [{"url": "...", "nom": "fichier.mp3", "titre": "...", "auteur": "...",
    "licence": "CC0", "page": "https://..."}]
Une piste introuvable est sautee (avertissement), les autres passent.
"""
import json
import os
import subprocess
import sys

import requests

LISTE = "musiques_a_importer.json"
DOSSIER = "music_meditation"
LICENCES = os.path.join(DOSSIER, "LICENCES.md")


def main():
    pistes = json.load(open(LISTE, encoding="utf-8"))
    os.makedirs(DOSSIER, exist_ok=True)
    ok = 0
    for p in pistes:
        dest = os.path.join(DOSSIER, p["nom"])
        if os.path.exists(dest):
            print(f"deja la : {p['nom']}")
            continue
        try:
            r = requests.get(p["url"], timeout=180, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            brut = "/tmp/brut_" + os.path.basename(p["url"]).replace("%20", "_")
            open(brut, "wb").write(r.content)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", brut,
                            "-ac", "2", "-ar", "44100", "-b:a", "192k", dest], check=True)
        except Exception as e:
            print(f"::warning::{p['nom']} non importee : {str(e)[:160]}")
            continue
        with open(LICENCES, "a", encoding="utf-8") as f:
            f.write(f"- `{p['nom']}` : « {p['titre']} », {p['auteur']}, {p['licence']}, {p['page']}\n")
        ok += 1
        print(f"importee : {p['nom']}")
    os.remove(LISTE)
    print(f"{ok} piste(s) importee(s)")
    if ok == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Importe dans le depot des images generees (liens HeyGen qui expirent en
7 jours). Lit images_a_importer.json { "chemin/dans/le/depot.png": "url" },
telecharge chaque image puis supprime le fichier de liste (les liens signes
ne restent pas dans le depot)."""
import json
import os

import requests

LISTE = "images_a_importer.json"
images = json.load(open(LISTE))
for chemin, url in images.items():
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    r = requests.get(url, timeout=120)
    r.raise_for_status()
    open(chemin, "wb").write(r.content)
    print(f"✅ {chemin} ({len(r.content) // 1024} Ko)")
os.remove(LISTE)

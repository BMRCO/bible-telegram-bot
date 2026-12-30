"""Renvoie un verset du matin sur Dailymotion seulement (30 dec. 2026 : refus
« video_duration_exceeded » d'une video de 15 s). La progression ne bouge pas.

  VERSET="Psaumes 126:3"  CATEGORIE="promise"  MUSIQUE="music/x.mp3" (facultatif)
"""
import os
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)
os.chdir(RACINE)
os.environ["CRENEAU"] = "matin"
import bot  # noqa: E402

texte, ref, cat, cat_name = bot.verset_force(os.environ["VERSET"].strip())
nom = os.environ.get("CATEGORIE", "").strip()
if nom in bot.CATEGORIES:
    cat, cat_name = bot.CATEGORIES[nom], nom
musique = os.environ.get("MUSIQUE", "").strip()
if musique.startswith("music/") and ".." not in musique and os.path.exists(musique):
    bot.pick_music = lambda progress=None: musique
if not os.path.exists("logo.png"):
    import requests
    r = requests.get("https://labible.app/icons/icon-512x512.png", timeout=10)
    if r.status_code == 200:
        open("logo.png", "wb").write(r.content)
video = bot.make_reel_video(texte, ref, None, cat_name)
bot.envoyer_dailymotion_verset(video, ref, texte, cat, cat_name, 7)
bot.finaliser("dailymotion")

"""
tiktok.py : livraison des videos TikTok (publication manuelle par BC).

Decision de BC (6 dec. 2026) : le TikTok reste manuel, mais le bot prepare
chaque jour les videos et leurs legendes :
  - un verset court (10 a 15 s, voix, musique libre) : tiktok_verset.py ;
  - la « Prière du soir · jour N » : copie du Short du soir (priere_short.py),
    avec « JOUR N » sous le titre.

Tout est depose dans la release « tiktok » de ce depot : les videos en pieces
jointes, les legendes dans le texte de la release (blocs a copier depuis le
telephone). Seuls les 14 derniers jours sont gardes.

Une erreur ici ne bloque jamais la publication des autres reseaux.
"""
import datetime
import json
import os
import re
import subprocess

from PIL import Image, ImageDraw

TAG = "tiktok"
GARDER_JOURS = 14
LIEN = "https://github.com/BMRCO/bible-telegram-bot/releases/tag/tiktok"


def aujourdhui():
    from zoneinfo import ZoneInfo
    return datetime.datetime.now(ZoneInfo("Europe/Paris")).date()


def legende(titre, texte, ref, hashtags):
    """Legende TikTok : le titre, le texte LSG tel quel, la reference, le site.
    Le lien n'est pas cliquable sur TikTok : « lien en bio »."""
    tete = f"{titre}\n\n" if titre else ""
    return (f"{tete}« {texte} »\n\n{ref}, Bible Louis Segond 1910.\n\n"
            f"La Bible gratuite : labible.app (lien en bio)\n\n{hashtags}")


def _gh(*args, check=True):
    return subprocess.run(["gh", *args], check=check, capture_output=True, text=True)


def _assurer_release():
    if _gh("release", "view", TAG, check=False).returncode != 0:
        _gh("release", "create", TAG, "--title", "TikTok : vidéos du jour",
            "--notes", "Vidéos prêtes à publier sur TikTok.")


def _corps(entrees):
    lignes = ["Vidéos prêtes à publier sur TikTok, les plus récentes en premier.",
              "Télécharger la vidéo dans « Assets », copier la légende du bloc.", ""]
    for e in entrees:
        lignes += [f"### {e['jour']} · {e['titre']}", f"Vidéo : `{e['fichier']}`", "",
                   "```", e["legende"], "```", ""]
    return "\n".join(lignes)


def deposer(video, nom, titre, texte_legende):
    """Envoie la video dans la release « tiktok » et ajoute sa legende en tete
    du texte. Retire les videos et legendes de plus de 14 jours."""
    try:
        _assurer_release()
        jour = aujourdhui()
        fichier = f"{jour.isoformat()}_{nom}.mp4"
        cible = os.path.join(os.path.dirname(video) or ".", fichier)
        if os.path.abspath(cible) != os.path.abspath(video):
            subprocess.run(["cp", video, cible], check=True)
        _gh("release", "upload", TAG, cible, "--clobber")

        # les legendes sont gardees dans le corps de la release, en JSON cache
        corps = _gh("release", "view", TAG, "--json", "body", "-q", ".body").stdout
        m = re.search(r"<!--DONNEES (.*?) -->", corps, re.S)
        entrees = json.loads(m.group(1)) if m else []
        entrees = [e for e in entrees if e["fichier"] != fichier]
        entrees.insert(0, {"jour": jour.isoformat(), "titre": titre,
                           "fichier": fichier, "legende": texte_legende})
        limite = (jour - datetime.timedelta(days=GARDER_JOURS)).isoformat()
        entrees = [e for e in entrees if e["jour"] > limite]
        donnees = json.dumps(entrees, ensure_ascii=False).replace("-->", "--\\u003e")
        nouveau = _corps(entrees) + f"\n<!--DONNEES {donnees} -->\n"
        _gh("release", "edit", TAG, "--notes", nouveau)

        # pieces jointes de plus de 14 jours : retirees (videos du bot uniquement)
        gardees = {e["fichier"] for e in entrees}
        noms = _gh("release", "view", TAG, "--json", "assets", "-q", ".assets[].name").stdout.split()
        for n in noms:
            if re.match(r"^\d{4}-\d{2}-\d{2}_.+\.mp4$", n) and n not in gardees:
                _gh("release", "delete-asset", TAG, n, "--yes", check=False)
        print(f"✅ TikTok : {fichier} déposé ({LIEN})")
        return True
    except Exception as e:
        err = getattr(e, "stderr", "") or e
        print(f"::warning::TikTok : dépôt échoué ({err})")
        return False


def etiquette_jour(video, n, sortie):
    """« JOUR N » en or sous le titre « PRIÈRE DU SOIR » (le trait est a 365 px,
    la priere commence au plus tot a 460 px). La video est reencodee, le son
    est copie tel quel."""
    import lire_comprendre as lc
    W, H = 1080, 1920
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = lc.police(lc.SANS_GRAS, 30)
    txt = f"JOUR {n}"
    tw = d.textlength(txt, font=f)
    lc.ombre(d, (W / 2 - tw / 2, 385), txt, f, lc.OR, 2)
    png = sortie + ".png"
    im.save(png)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", video, "-i", png,
                    "-filter_complex", "[0:v][1:v]overlay=0:0[v]", "-map", "[v]", "-map", "0:a",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                    "-c:a", "copy", "-movflags", "+faststart", sortie], check=True)
    return sortie


def priere_du_soir(video, rang, ref, texte):
    """Appele par priere_short.py apres la publication du soir."""
    try:
        n = rang + 1
        sortie = etiquette_jour(video, n, os.path.join(os.path.dirname(video) or ".",
                                                       f"tiktok_soir_{n}.mp4"))
        titre = f"Prière du soir · jour {n}"
        deposer(sortie, f"priere-du-soir-jour-{n}", titre,
                legende(titre, texte, ref,
                        "#PrièreDuSoir #Prière #Bible #LouisSegond #ParoleDeDieu"))
    except Exception as e:
        print(f"::warning::TikTok prière du soir : {e}")

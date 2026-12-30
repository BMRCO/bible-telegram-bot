"""Envoi des videos longues sur Dailymotion (chaine LaBible.App).

Choix de BC (21 dec. 2026) : seulement les videos longues (lectures pour
dormir et Bible audio), a l'essai pendant un mois.

Cle API privee (organisation Creator), lue dans l'environnement :
  DAILYMOTION_CLIENT_ID      la « API key »
  DAILYMOTION_CLIENT_SECRET  le « API secret »
Sans ces deux variables, l'envoi est simplement saute (rien n'echoue).

Limites d'un compte Creator Standard : 2 h et 4 Go par fichier. Une video
plus longue n'est pas envoyee (message dans le journal, pas d'echec).

Usage :
  python dailymotion.py --supprimer "x1 x2"   supprime ces videos
  python dailymotion.py --limites   limites du compte et derniers envois (lecture seule)
  python dailymotion.py --essai   envoie une video de 20 s en prive puis la supprime
"""
import os
import subprocess
import sys
import tempfile
import time

import requests

API = "https://partner.api.dailymotion.com"
TOKEN_URL = API + "/oauth/v1/token"
PUBLIC_API = "https://api.dailymotion.com"
PSEUDO = "LaBible.app"
CHAINE = "x6xt2x2"          # xid public de LaBible.App
# Categorie Dailymotion de la chaine.
CATEGORIE = "lifestyle"
DUREE_MAX = 2 * 3600 - 30
TAILLE_MAX = 4 * 1024 ** 3 - 50 * 1024 ** 2


def actif():
    return bool(os.environ.get("DAILYMOTION_CLIENT_ID") and os.environ.get("DAILYMOTION_CLIENT_SECRET"))


def jeton():
    r = requests.post(TOKEN_URL, data={
        "grant_type": "client_credentials",
        "client_id": os.environ["DAILYMOTION_CLIENT_ID"],
        "client_secret": os.environ["DAILYMOTION_CLIENT_SECRET"],
        "scope": "manage_videos manage_playlists",
    }, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"jeton Dailymotion : HTTP {r.status_code} {r.text[:200]}")
    return r.json()["access_token"]


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


def _ok(r, quoi):
    if r.status_code >= 400:
        raise RuntimeError(f"{quoi} : HTTP {r.status_code} {r.text[:400]}")
    return r.json() if r.content else {}


def chaine(tok=None):
    """Identifiant (xid) de la chaine LaBible.App.

    Pas « /rest/me » : avec une cle privee, il renvoie le compte technique de
    la cle (dm_...), et les videos y partaient (21 dec. 2026).
    """
    xid = os.environ.get("DAILYMOTION_CHANNEL_ID", "").strip()
    if xid:
        return xid
    try:
        r = requests.get(f"{PUBLIC_API}/user/{PSEUDO}", params={"fields": "id"}, timeout=30)
        return _ok(r, "chaine Dailymotion")["id"]
    except Exception:
        return CHAINE


def duree(chemin):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "default=nw=1:nk=1", chemin],
                             capture_output=True, text=True, timeout=60).stdout.strip()
        return float(out)
    except Exception:
        return 0.0


def televerser(tok, chemin, essais=3):
    """Envoie un fichier sur le serveur d'upload ; renvoie son url."""
    for n in range(1, essais + 1):
        try:
            up = _ok(requests.get(API + "/rest/file/upload", headers=_h(tok), timeout=30),
                     "url d'upload")["upload_url"]
            with open(chemin, "rb") as f:
                r = requests.post(up, files={"file": (os.path.basename(chemin), f)}, timeout=3600)
            j = _ok(r, "upload du fichier")
            if chemin.endswith(".mp4"):      # ce que Dailymotion lit dans le fichier (30 dec. 2026)
                print("ℹ️  Dailymotion, fichier lu : " + ", ".join(
                    f"{k}={j.get(k)}" for k in ("duration", "dimension", "vcodec", "acodec", "size")))
            return j["url"]
        except (requests.RequestException, RuntimeError) as e:
            if n == essais:
                raise
            print(f"⚠️  Dailymotion upload, essai {n} : {str(e)[:160]}")
            time.sleep(20 * n)


def playlist(tok, xid, nom):
    """Id de la playlist « nom » de la chaine, creee si elle manque."""
    page = 1
    while True:
        r = requests.get(f"{API}/rest/user/{xid}/playlists", headers=_h(tok),
                         params={"fields": "id,name", "limit": 100, "page": page}, timeout=30)
        d = _ok(r, "playlists")
        for p in d.get("list", []):
            if p.get("name") == nom:
                return p["id"]
        if not d.get("has_more"):
            break
        page += 1
    r = requests.post(f"{API}/rest/user/{xid}/playlists", headers=_h(tok),
                      data={"name": nom}, timeout=30)
    pid = _ok(r, "creation de la playlist")["id"]
    print(f"📂 Dailymotion : playlist creee « {nom} »")
    return pid


# 25 dec. 2026 : le compte (Creator Standard) accepte 15 envois sur 24 h glissantes ;
# au-dela l'API repond 403 upload_limit_exceeded et peut fermer l'envoi 24 h.
# On s'arrete donc a 14, et la Bible audio (6 par jour) laisse des places aux autres.
MAX_24H = 14
PAUSE_JUSQU_A = 1798276800      # 26 dec. 2026, 10:20 (Paris) : fin du blocage du 25


def places(tok, xid):
    """Nombre d'envois encore possibles ; MAX_24H si le compte ne repond pas."""
    try:
        j = _ok(requests.get(f"{API}/rest/user/{xid}/videos", headers=_h(tok), timeout=30,
                             params={"fields": "id,created_time", "limit": 50, "sort": "recent"}), "liste")
        limite = time.time() - 24 * 3600
        return MAX_24H - sum(1 for v in j.get("list", []) if v.get("created_time", 0) > limite)
    except Exception as e:
        print(f"⚠️  Dailymotion, comptage : {str(e)[:120]}")
        return MAX_24H


def reencoder(video):
    """Copie reencodee, pour un nouvel essai avec un fichier different ; l'original si ffmpeg echoue."""
    copie = os.path.splitext(video)[0] + "_dm.mp4"
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", video, "-map_metadata", "-1",
                        "-map_chapters", "-1", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
                        "-movflags", "+faststart", copie], check=True, timeout=600)
        return copie
    except Exception as e:
        print(f"⚠️  Dailymotion, reencodage : {str(e)[:120]}")
        return video


def envoyer(video, titre, description, tags=None, playlist_nom=None, vignette=None, prive=False, reserve=0):
    """Publie une video sur Dailymotion. Renvoie son id, ou None si l'envoi est saute."""
    if not actif():
        print("ℹ️  Dailymotion : cle absente, envoi saute.")
        return None
    d = duree(video)
    if d > DUREE_MAX or os.path.getsize(video) > TAILLE_MAX:
        print(f"ℹ️  Dailymotion : video trop longue ou trop lourde ({d / 60:.0f} min), envoi saute.")
        return None
    if time.time() < PAUSE_JUSQU_A:
        print("ℹ️  Dailymotion : limite du jour atteinte, envoi saute.")
        return None
    if duree(video) > 7190 or os.path.getsize(video) > 4 * 1024 ** 3:
        print("ℹ️  Dailymotion : video de plus de 2 h ou 4 Go (limite du compte), envoi saute.")
        return None
    tok = jeton()
    xid = chaine(tok)
    libres = places(tok, xid)
    if libres <= reserve:
        print(f"ℹ️  Dailymotion : {libres} place(s) sur 24 h, {reserve} reservee(s), envoi saute.")
        return None
    url = televerser(tok, video)
    champs = {
        "url": url,
        "title": titre[:255],
        "description": (description or "")[:3000],
        "channel": CATEGORIE,
        "language": "fr",
        "published": "true",
        "private": "true" if prive else "false",
        "is_created_for_kids": "false",
    }
    if tags:
        propres = []
        for t in tags:
            t = str(t).replace(",", " ").strip().lstrip("#")
            if t and t.lower() not in [p.lower() for p in propres]:
                propres.append(t[:50])
        champs["tags"] = ",".join(propres[:30])
    r = requests.post(f"{API}/rest/user/{xid}/videos", headers=_h(tok), data=champs, timeout=120)
    if r.status_code == 403 and "video_duration_exceeded" in r.text:
        # Refus errone (29 dec. 2026 : un verset de quelques secondes « trop long »),
        # l'envoi suivant est passe. Rien n'est cree lors d'un refus : on renvoie le fichier.
        print("ℹ️  Dailymotion : refus de duree errone, nouvel essai dans 90 s")
        time.sleep(90)
        champs["url"] = televerser(tok, reencoder(video))
        r = requests.post(f"{API}/rest/user/{xid}/videos", headers=_h(tok), data=champs, timeout=120)
    if r.status_code == 403 and "upload_limit_exceeded" in r.text:
        print("::warning::Dailymotion : limite d'envois atteinte, video non publiee.")
        return None
    vid = _ok(r, "creation de la video")["id"]
    print(f"✅ Dailymotion : https://www.dailymotion.com/video/{vid}")
    # Vignette et playlist : un echec ici ne remet pas la video en cause.
    if vignette and os.path.exists(vignette):
        try:
            img = televerser(tok, vignette)
            _ok(requests.post(f"{API}/rest/video/{vid}", headers=_h(tok),
                              data={"thumbnail_url": img}, timeout=60), "vignette")
            print("🖼️  Dailymotion : vignette posee")
        except Exception as e:
            print(f"⚠️  Dailymotion vignette : {str(e)[:160]}")
    if playlist_nom:
        try:
            pid = playlist(tok, xid, playlist_nom)
            _ok(requests.post(f"{API}/rest/playlist/{pid}/videos/{vid}", headers=_h(tok), timeout=30),
                "ajout a la playlist")
            print(f"📂 Dailymotion : ajoutee a « {playlist_nom} »")
        except Exception as e:
            print(f"⚠️  Dailymotion playlist : {str(e)[:160]}")
    return vid


def supprimer(vid):
    tok = jeton()
    _ok(requests.delete(f"{API}/rest/video/{vid}", headers=_h(tok), timeout=30), "suppression")
    print(f"🗑️  Dailymotion : video {vid} supprimee")


def corriger_repetition(vid):
    """Retire de la description la pluie dite deux fois (erreur du 26 dec. 2026).
    Ne touche a rien d'autre."""
    import html
    import re
    r = _ok(requests.get(f"{PUBLIC_API}/video/{vid}", params={"fields": "title,description"}, timeout=30),
            "lecture de la video")
    avant = html.unescape(re.sub(r"<br\s*/?>\n?", "\n", r["description"]))
    apres = avant.replace("., au son d'une pluie douce, sur des paysages de nature.", ".")
    if apres == avant:
        print(f"ℹ️  Dailymotion {vid} : pas de repetition, rien a corriger.")
        return
    _ok(requests.post(f"{API}/rest/video/{vid}", headers=_h(jeton()),
                      data={"description": apres[:3000]}, timeout=60), "description")
    print(f"✅ Dailymotion {vid} : description corrigee ({len(avant)} -> {len(apres)} caracteres)")
    print("\n".join(apres.splitlines()[:4]))


def limites():
    """Lecture seule : limites du compte et envois des 3 derniers jours."""
    tok = jeton()
    xid = chaine(tok)
    r = requests.get(f"{API}/rest/user/{xid}", headers=_h(tok), params={"fields": "limits"}, timeout=30)
    print("limites :", r.status_code, r.text[:1500])
    j = _ok(requests.get(f"{API}/rest/user/{xid}/videos", headers=_h(tok), timeout=30,
                         params={"fields": "id,created_time,duration,title", "limit": 60, "sort": "recent"}), "liste")
    for v in j.get("list", []):
        t = time.strftime("%d/%m %H:%M:%S", time.gmtime(v["created_time"]))
        print(f"{t} UTC | {v['duration']:>5} s | {v['id']} | {v['title'][:60]}")


def essai():
    """Video de 20 s en prive, puis suppression : verifie la cle et toute la chaine d'envoi."""
    if not actif():
        sys.exit("DAILYMOTION_CLIENT_ID / DAILYMOTION_CLIENT_SECRET absents")
    tok = jeton()
    print("🔑 Dailymotion : jeton obtenu")
    print(f"📺 Dailymotion : chaine {chaine(tok)}")
    with tempfile.TemporaryDirectory() as tmp:
        mp4 = os.path.join(tmp, "essai.mp4")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=1280x720:r=30:d=20", "-f", "lavfi", "-i",
                        "sine=frequency=440:sample_rate=48000:duration=20", "-c:v", "libx264",
                        "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                        "-movflags", "+faststart", "-shortest", mp4], check=True)
        vid = envoyer(mp4, "Essai technique LaBible.app", "Essai d'envoi, supprime aussitot.",
                      ["essai"], prive=True)
    if not vid:
        sys.exit("envoi saute")
    time.sleep(10)
    supprimer(vid)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--essai":
        essai()
    elif len(sys.argv) > 1 and sys.argv[1] == "--limites":
        limites()
    elif len(sys.argv) > 2 and sys.argv[1] == "--corriger":
        corriger_repetition(sys.argv[2].strip())
    elif len(sys.argv) > 2 and sys.argv[1] == "--supprimer":
        for v in sys.argv[2].replace(",", " ").split():
            supprimer(v)
    else:
        sys.exit("usage : python dailymotion.py --essai")

"""Remet la playlist « 🎧 Bible audio » dans l'ordre de la Bible.

8 dec. 2026 : la conversion en « émission » (series YouTube) a range les videos
par date de publication ; BC a choisi de revenir a une playlist simple. Ce
script remet l'ordre biblique en deplacant le moins de videos possible : la
plus longue suite deja dans le bon ordre reste en place, les autres sont
deplacees une a une (playlistItems.update, 50 unites de quota chacune).

MAX_DEPLACEMENTS limite les deplacements par passage (quota du jour) ;
relancer jusqu'a « deja dans l'ordre ». APPLIQUER=1 pour ecrire.
"""
import bisect
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bible_audio as ba  # noqa: E402
from youtube_garde import verifier_chaine  # noqa: E402

APPLIQUER = os.environ.get("APPLIQUER") == "1"
MAX = int(os.environ.get("MAX_DEPLACEMENTS", "70"))


def charger(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}


def plus_longue_suite(rangs):
    """Indices de la plus longue sous-suite croissante (au sens strict)."""
    fins, idx_fins, parent = [], [], [-1] * len(rangs)
    for i, r in enumerate(rangs):
        j = bisect.bisect_left(fins, r)
        if j == len(fins):
            fins.append(r)
            idx_fins.append(i)
        else:
            fins[j], idx_fins[j] = r, i
        parent[i] = idx_fins[j - 1] if j else -1
    garde, i = set(), idx_fins[-1] if idx_fins else -1
    while i != -1:
        garde.add(i)
        i = parent[i]
    return garde


def main():
    yt = ba.youtube_client()
    verifier_chaine(yt)
    toutes = dict(charger(ba.VIDEOS_FILE))
    for k, v in charger("videos_psaumes_audio.json").items():
        cle = f"{ba.slugify_book(ba.nom_affiche('Psaume'))}/{k.split('/')[-1]}"
        toutes.setdefault(cle, v if isinstance(v, str) else (v or {}).get("id"))
    cles = {v: k for k, v in toutes.items() if v}

    pid = None
    r = yt.playlists().list(part="snippet", mine=True, maxResults=50)
    while r is not None and not pid:
        res = r.execute()
        for it in res.get("items", []):
            if it["snippet"]["title"] == ba.PLAYLIST_COMPLETE:
                pid = it["id"]
        r = yt.playlists().list_next(r, res)
    if not pid:
        print(f"::error::playlist introuvable : {ba.PLAYLIST_COMPLETE}")
        sys.exit(1)

    elems = ba.elements_playlist(yt, pid)                 # [(id_element, id_video)]
    rang = lambda v: ba.rang_canonique(cles.get(v, "?/0"))  # noqa: E731
    inconnus = [v for _, v in elems if v not in cles]
    if inconnus:
        print(f"⚠️  {len(inconnus)} vidéo(s) sans clé (laissées à la fin) : {inconnus[:5]}")
    garde = plus_longue_suite([rang(v) for _, v in elems])
    a_deplacer = sorted((e for i, e in enumerate(elems) if i not in garde), key=lambda e: rang(e[1]))
    print(f"Bible audio : {len(elems)} vidéos, {len(garde)} déjà en ordre, {len(a_deplacer)} à déplacer")
    if not a_deplacer:
        print("✅ Déjà dans l'ordre de la Bible")
        return

    ordre = list(elems)
    faits = 0
    for id_el, vid in a_deplacer[:MAX]:
        ordre = [e for e in ordre if e[0] != id_el]
        pos = sum(1 for _, v in ordre if rang(v) < rang(vid))
        ordre.insert(pos, (id_el, vid))
        print(f"  → {cles.get(vid, vid)} en position {pos + 1}")
        if APPLIQUER:
            yt.playlistItems().update(part="snippet", body={"id": id_el, "snippet": {
                "playlistId": pid, "position": pos,
                "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
            faits += 1
            time.sleep(1.5)                  # laisser YouTube appliquer avant le suivant
    reste = len(a_deplacer) - min(len(a_deplacer), MAX)
    print(f"{'Déplacées' if APPLIQUER else 'À déplacer (essai)'} : {min(len(a_deplacer), MAX)} ; "
          f"restent {reste} pour un prochain passage")


if __name__ == "__main__":
    main()

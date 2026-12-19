"""bible_audio_playlists.py : met a jour les playlists de la Bible audio.

Pour chaque chapitre publie (videos_bible_audio.json, et les Psaumes lus de
videos_psaumes_audio.json) : la video doit etre dans « 🎧 Bible audio complète »,
a sa place dans l'ordre de la Bible, et (chapitres hors Psaumes) dans la
playlist de son livre « 📖 Livre | Bible audio LSG 1910 ». Les manquantes sont
ajoutees ; rien n'est retire.

    python scripts/bible_audio_playlists.py              # essai : n'ecrit rien
    APPLIQUER=1 python scripts/bible_audio_playlists.py
Quota : 50 unites par ajout. N'affiche jamais de secret.
"""
import json
import os
import sys

RACINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, RACINE)
os.chdir(RACINE)
import bible_audio as ba  # noqa: E402
from youtube_garde import verifier_chaine  # noqa: E402

APPLIQUER = os.environ.get("APPLIQUER") == "1"


def charger(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}


def main():
    yt = ba.youtube_client()
    verifier_chaine(yt)
    chap = charger(ba.VIDEOS_FILE)
    psa = charger("videos_psaumes_audio.json")
    toutes = dict(chap)
    for k, v in psa.items():                       # « 23 » ou « psaumes/23 »
        # meme cle que rang_canonique() : livre « Psaume » de CANON
        cle = f"{ba.slugify_book(ba.nom_affiche('Psaume'))}/{k.split('/')[-1]}"
        toutes.setdefault(cle, v if isinstance(v, str) else (v or {}).get("id"))
    toutes = {k: v for k, v in toutes.items() if v}

    mes_pl, r = {}, yt.playlists().list(part="snippet", mine=True, maxResults=50)
    while r is not None:
        res = r.execute()
        for it in res.get("items", []):
            mes_pl.setdefault(it["snippet"]["title"], it["id"])
        r = yt.playlists().list_next(r, res)

    # Renommage (BC, 5 dec. 2026) : « Bible audio complète » -> « Bible audio »
    if ba.PLAYLIST_COMPLETE not in mes_pl and ba.PLAYLIST_COMPLETE_ANCIEN in mes_pl:
        pid = mes_pl[ba.PLAYLIST_COMPLETE_ANCIEN]
        print(f"Renommage : « {ba.PLAYLIST_COMPLETE_ANCIEN} » -> « {ba.PLAYLIST_COMPLETE} »")
        if APPLIQUER:
            sn = yt.playlists().list(part="snippet", id=pid).execute()["items"][0]["snippet"]
            body = {"id": pid, "snippet": {"title": ba.PLAYLIST_COMPLETE,
                                           "description": sn.get("description", ""),
                                           "defaultLanguage": sn.get("defaultLanguage", "fr")}}
            yt.playlists().update(part="snippet", body=body).execute()
        mes_pl[ba.PLAYLIST_COMPLETE] = pid
    complete = mes_pl.get(ba.PLAYLIST_COMPLETE)
    # COUVERTURE=1 : couverture sans « complète » (BC, 5 dec. 2026)
    if complete and os.environ.get("COUVERTURE") == "1":
        import couvertures
        couvertures.poser(yt, complete, couvertures.dessiner(
            "couverture_bible_audio.jpg", "Bible audio", "casque", "marine", sous_titre="lue à voix haute"))
        print("🖼️  Couverture posée : Bible audio")
    if not complete:
        print(f"::error::playlist introuvable : {ba.PLAYLIST_COMPLETE}")
        sys.exit(1)

    dans = {}
    def contenu(pid):
        if pid not in dans:
            dans[pid] = [v for _, v in ba.elements_playlist(yt, pid)]
        return dans[pid]

    ajouts = 0
    # Bible complete, dans l'ordre de la Bible (les plus anciens rangs d'abord)
    manquent = sorted((k for k, v in toutes.items() if v not in set(contenu(complete))), key=ba.rang_canonique)
    print(f"Bible audio : {len(contenu(complete))} vidéos, {len(manquent)} manquante(s)")
    cles = {v: k for k, v in toutes.items()}
    for k in manquent:
        pos = sum(1 for v in contenu(complete) if ba.rang_canonique(cles.get(v, "?/0")) < ba.rang_canonique(k))
        print(f"  + {k} (position {pos + 1})")
        if APPLIQUER:
            snip = {"playlistId": complete, "position": pos,
                    "resourceId": {"kind": "youtube#video", "videoId": toutes[k]}}
            try:
                yt.playlistItems().insert(part="snippet", body={"snippet": snip}).execute()
            except Exception:
                snip.pop("position")
                yt.playlistItems().insert(part="snippet", body={"snippet": snip}).execute()
            contenu(complete).insert(pos, toutes[k])
            ajouts += 1

    # Playlist de chaque livre (hors Psaumes, qui ont leur propre serie)
    noms = {}
    for livre in ba.CANON:
        if livre == "Psaume":
            continue
        noms[ba.slugify_book(ba.nom_affiche(livre))] = f"📖 {ba.nom_affiche(livre)} | Bible audio LSG 1910"
    for k in sorted(chap, key=ba.rang_canonique):
        titre = noms.get(k.split("/")[0])
        pid = mes_pl.get(titre or "")
        if not pid:
            print(f"  ? {k} : playlist « {titre} » absente")
            continue
        if chap[k] in contenu(pid):
            continue
        print(f"  + {k} -> {titre}")
        if APPLIQUER:
            yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": chap[k]}}}).execute()
            contenu(pid).append(chap[k])
            ajouts += 1
    print(f"{ajouts} ajout(s) effectué(s)" if APPLIQUER else "Essai : rien n'a été écrit")


if __name__ == "__main__":
    main()

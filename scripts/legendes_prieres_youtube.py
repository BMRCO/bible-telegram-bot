"""Ajoute les deux lignes de contexte (qui prie, quand ; quand la prier) en tete de
la description YouTube des prieres deja publiees (BC, 15 dec. 2026 : « refaz as
legendas tambem das oracoes passadas para ficarem mais completas »).

Textes : prieres_contexte.json (approuves par BC). Le reste de la description ne
change pas. Une video qui a deja ses lignes est sautee : relancer ne double rien ;
si la 2e ligne a change (15 dec. : plus de « À prier » partout), elle est remplacee.
Seul YouTube : le bot n'a pas garde les identifiants Facebook, Instagram ne
permet pas de changer une legende par l'API, Threads ne permet pas d'editer.
Cout : 1 + 50 unites de quota par video.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bible_audio as ba  # noqa: E402
from youtube_garde import verifier_chaine  # noqa: E402

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTEXTE = json.load(open(os.path.join(RACINE, "prieres_contexte.json"), encoding="utf-8"))

# videoId -> reference (registre prieres_courtes_publies.json, 15 dec. 2026 ;
# Actes 7:59-60 exclu : supprime a la demande de BC)
VIDEOS = {
    "P6oT0iTFPQc": "Psaumes 91:1-8", "BBxiD8Mg0t4": "Psaumes 91:1-8",
    "omjrWs94ElM": "Luc 2:29-32", "u1lbj7CXhAk": "Psaumes 5:2-4",
    "2azeP2QIK8M": "Psaumes 141:2-4", "8FLjLlhsaJ4": "Psaumes 143:8-10",
    "gn2k7_jFa3U": "Psaumes 40:12-14", "MUDSkGySTqs": "Psaumes 4:6-8",
    "2HoUFBcRi8A": "Psaumes 90:12-17", "8XXbIMUIIbw": "Nombres 6:24-26",
    "938lmBMDNdc": "Psaumes 63:6-8", "BwQM4uuv8UU": "Psaumes 57:8-11",
    "23bQWa09A9o": "Psaumes 103:1-5", "81BBeVNfzWI": "Psaumes 134:1-3",
    "pSkIsT-6Qv0": "Psaumes 92:1-5", "E_m4AsuVYPc": "Psaumes 62:1-8",
    "vsIvePRRSyg": "Psaumes 139:7-12", "sxhSdtqIsag": "Genèse 24:12-14",
    "oY0JtebYlA8": "Genèse 32:9-12", "bhqbrDQCw08": "Lamentations 3:22-26",
    "6TDV9UyQSaU": "Psaumes 121:1-8", "qBt6EDJOAq0": "Psaumes 139:13-18",
    "rFRPdj3PhJ4": "1 Rois 3:6-9", "_5EtR2lTuys": "Jonas 2:2-6",
    "R1W3RXoPHfQ": "2 Rois 20:2-3", "40vGIr2kLSE": "Psaumes 25:1-7",
    "wNdFT3cDbvA": "2 Chroniques 14:11", "sRxH4gUxr-g": "Psaumes 16:5-11",
    "_WgQ79xnnvk": "Proverbes 30:7-9", "F0c7Bfhcwn8": "Jean 17:20-23",
    "b06hhouJRBI": "Psaumes 130:2-8", "1M4U4UQI9J4": "Psaumes 119:33-40",
    "z-IvHNAWsO8": "Psaumes 91:9-16",
}


def main():
    yt = ba.youtube_client()
    verifier_chaine(yt)
    faits = sautes = 0
    ids = list(VIDEOS)
    for i in range(0, len(ids), 50):
        rep = yt.videos().list(part="snippet", id=",".join(ids[i:i + 50])).execute()
        trouves = {v["id"]: v for v in rep.get("items", [])}
        for vid in ids[i:i + 50]:
            ref = VIDEOS[vid]
            c = CONTEXTE.get(ref)
            if vid not in trouves:
                print(f"::warning::{vid} ({ref}) introuvable (supprimee ?)")
                continue
            if not c:
                print(f"::warning::{ref} : pas de contexte")
                continue
            sn = trouves[vid]["snippet"]
            desc = sn.get("description", "")
            tete = f"{c[0]}\n{c[1]}\n\n"
            if desc.startswith(tete):
                sautes += 1
                continue
            if desc.startswith(c[0] + "\n"):              # ancienne 2e ligne (« À prier… ») : remplacee
                desc = desc.split("\n\n", 1)[1] if "\n\n" in desc else desc
            nouv = tete + desc
            while len(nouv.encode("utf-8")) > 4990:      # limite YouTube : 5000 octets
                nouv = nouv[:-50]
            corps = {"id": vid, "snippet": {k: sn[k] for k in (
                "title", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if k in sn}}
            corps["snippet"]["description"] = nouv
            yt.videos().update(part="snippet", body=corps).execute()
            faits += 1
            print(f"✅ {vid} {ref}")
    print(f"Termine : {faits} descriptions completees, {sautes} deja a jour.")


if __name__ == "__main__":
    main()

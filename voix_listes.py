"""voix_listes.py : voix des videos de listes_bible.json (champ « lecture »).

Une seule prise par video (voix continue), voix HeyGen « LaBible.app Lecteur
grave » par l'API du depot. Ecrit assets/listes/CLE.mp3 et CLE.json (instant de
chaque passage, tire des reperes de l'API). Texte : LSG 1910 tel quel.

  python voix_listes.py        -> seulement les voix absentes
"""
import json
import os

import requests

import compilation_audio as ca
import lire_comprendre as lc


def versets(ref):
    livre, _, v = ref.rpartition(":")
    a, _, z = v.partition("-")
    return [lc.verset(f"{livre}:{n}") for n in range(int(a), int(z or a) + 1)]


def main():
    for cle, c in json.load(open("listes_bible.json")).items():
        base = f"assets/listes/{cle}"
        if not c.get("lecture") or os.path.exists(base + ".mp3"):
            continue
        texte, debuts = "", []
        for ref in c["lecture"]:
            debuts.append(len(texte))
            texte += " ".join(versets(ref)) + " "
        r = requests.post(ca.HEYGEN_URL, timeout=180, headers={"X-Api-Key": os.environ["HEYGEN_API_KEY"]},
                          json={"voice_id": ca.HEYGEN_VOIX, "text": texte.strip(), "language": "fr",
                                "speed": 0.88, "expressiveness_boost": 0.8, "with_timestamps": True,
                                "output_format": {"encoding": "mp3"}})
        r.raise_for_status()
        j = r.json()
        j = j.get("data") or j
        car = j.get("original_characters") or []
        lu = "".join(x["text"] for x in car)
        assert len(lu) >= len(texte.strip()) - 2, ("reperes absents", list(j), len(lu), len(texte))
        instants = [round(car[d]["start_time"], 2) for d in debuts]
        son = requests.get(j["audio_url"], timeout=120)
        son.raise_for_status()
        open(base + ".mp3", "wb").write(son.content)
        json.dump({"duree": j.get("duration"), "instants": instants}, open(base + ".json", "w"))
        print(f"✅ {cle} : {j.get('duration')} s, {instants}")


if __name__ == "__main__":
    main()

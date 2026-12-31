"""Une information par semaine sur le canal Telegram (BC, 31 dec. 2026) : nouveautes,
playlists, installation, fonctions de l'application.

  python info_telegram.py            envoie la prochaine information approuvee
  python info_telegram.py --apercu   montre la suite sans rien envoyer

Les textes sont dans infos_telegram.json, dans l'ordre d'envoi. Rien ne part sans
"approuve": true. "besoin" : playlist_xxx ou video:<id> ; tant que la playlist ou la
video n'existe pas, l'information attend et la suivante passe. A la fin de la liste,
on recommence avec celles qui portent "reprendre": true.
"""
import json
import os
import sys

import requests

INFOS = "infos_telegram.json"
PROGRESS = "progress_infos_telegram.json"


def charger(chemin, defaut):
    return json.load(open(chemin, encoding="utf-8")) if os.path.exists(chemin) else defaut


def valeurs():
    v = {k: x for k, x in charger("progress_compilations.json", {}).items() if k.startswith("playlist")}
    v.update({f"video:{k}": x for k, x in charger("videos_compilations.json", {}).items()})
    return v


def lien(info, val):
    besoin = info.get("besoin")
    if besoin and not val.get(besoin):
        return None
    return info["lien"].replace("{%s}" % besoin, val[besoin]) if besoin else info["lien"]


def suivante(infos, faites, val):
    pretes = [i for i in infos if i.get("approuve") and lien(i, val)]
    for i in pretes:
        if i["id"] not in faites:
            return i
    reprises = [i for i in pretes if i.get("reprendre")]
    return min(reprises, key=lambda i: max(k for k, x in enumerate(faites) if x == i["id"])) if reprises else None


def main():
    infos, val = charger(INFOS, []), valeurs()
    faites = charger(PROGRESS, {"faites": []})["faites"]
    if "--apercu" in sys.argv:
        for i in infos:
            print("✅" if i.get("approuve") else "⏸️ ", "envoyée" if i["id"] in faites else "", i["id"], "→",
                  lien(i, val) or f"attend {i['besoin']}")
        return
    i = suivante(infos, faites, val)
    if not i:
        print("::warning::Telegram : aucune information approuvée à envoyer.")
        return
    r = requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage", timeout=60, data={
        "chat_id": os.environ["TELEGRAM_CHANNEL"], "text": i["texte"], "parse_mode": "HTML",
        "reply_markup": json.dumps({"inline_keyboard": [[{"text": i["bouton"], "url": lien(i, val)}]]})})
    if r.status_code != 200:
        sys.exit(f"❌ Telegram : HTTP {r.status_code} {r.text[:200]}")
    json.dump({"faites": faites + [i["id"]]}, open(PROGRESS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"✅ Telegram, information envoyée : {i['id']}")


if __name__ == "__main__":
    main()

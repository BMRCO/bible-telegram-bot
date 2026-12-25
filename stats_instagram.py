"""stats_instagram.py : lecture seule des chiffres des dernieres publications Instagram.

BC, 25 dec. 2026 : comprendre pourquoi la genealogie depasse les autres. Rien
n'est publie ni modifie. Une ligne par publication, separee par des tabulations.
"""
import os

import requests

G = "https://graph.facebook.com/v25.0"
JETON = os.environ["FB_PAGE_TOKEN"]
COMPTE = os.environ["IG_ACCOUNT_ID"]
MAXI = int(os.environ.get("MAXI") or 150)
MESURES = ["views", "reach", "saved", "shares", "ig_reels_avg_watch_time"]


def lire(url, **p):
    r = requests.get(url, params={**p, "access_token": JETON}, timeout=60)
    j = r.json()
    if "error" in j:
        return None, f"{j['error'].get('code')} {j['error'].get('message', '')[:140]}"
    return j, None


def main():
    medias, apres = [], None
    while len(medias) < MAXI:
        p = {"fields": "id,timestamp,media_product_type,like_count,comments_count,caption", "limit": 50}
        if apres:
            p["after"] = apres
        j, err = lire(f"{G}/{COMPTE}/media", **p)
        if err:
            print("::error::media :", err)
            return
        medias += j["data"]
        apres = j.get("paging", {}).get("cursors", {}).get("after")
        if not apres or not j["data"]:
            break
    print("STAT\tdate\ttype\t" + "\t".join(MESURES) + "\tlikes\tcomm\tlegende")
    vues_err = set()
    for m in medias[:MAXI]:
        mes = MESURES if m.get("media_product_type") == "REELS" else MESURES[:4]
        j, err = lire(f"{G}/{m['id']}/insights", metric=",".join(mes))
        if err:
            vues_err.add(err)
        v = {x["name"]: x["values"][0]["value"] for x in j["data"]} if j else {}
        leg = " ".join((m.get("caption") or "").split())[:110]
        print("STAT\t" + "\t".join(str(x) for x in [m["timestamp"][:16], m.get("media_product_type"),
              *[v.get(k, "") for k in MESURES], m.get("like_count", ""), m.get("comments_count", ""), leg]))
    for e in vues_err:
        print("ERREUR insights :", e)


if __name__ == "__main__":
    main()

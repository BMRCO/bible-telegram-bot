"""commentaires_meta.py : commentaires Facebook, Instagram et Threads.

Meme principe que reponses_commentaires.py (YouTube), toujours avec l'accord
de BC entre les deux etapes :
  MODE=lister   : imprime (balises =====COMMENTAIRES=====) les commentaires
                  recents des publications de la Page, du compte Instagram et
                  du compte Threads auxquels le compte n'a pas encore repondu.
                  Lecture seule. Pour chaque reseau, dit aussi si l'API a
                  refuse la lecture (permission manquante) : =====ACCES=====.
  MODE=repondre : publie les reponses approuvees par BC, lues dans
                  reponses_meta.json :
                  [{"reseau": "facebook|instagram|threads", "parent": "<id>", "texte": "..."}]
                  puis note les ids dans reponses_meta_faites.json.
Permissions necessaires pour repondre : pages_manage_engagement (Facebook),
instagram_manage_comments (Instagram), threads_read_replies et
threads_manage_replies (Threads). N'affiche jamais de secret.
"""
import json
import os
import sys
import time

import requests

RACINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MODE = os.environ.get("MODE", "lister")
JOURS = int(os.environ.get("JOURS") or 14)
A_FAIRE = os.path.join(RACINE, "reponses_meta.json")
FAITES = os.path.join(RACINE, "reponses_meta_faites.json")

FB = "https://graph.facebook.com/v25.0"
TH = "https://graph.threads.net/v1.0"
FB_PAGE_ID = os.environ.get("FB_PAGE_ID", "").strip()
FB_PAGE_TOKEN = os.environ.get("FB_PAGE_TOKEN", "").strip()
IG_ACCOUNT_ID = os.environ.get("IG_ACCOUNT_ID", "").strip()
TH_TOKEN = os.environ.get("THREADS_ACCESS_TOKEN", "").strip()

LIMITE = time.time() - JOURS * 86400


class Refus(Exception):
    pass


def charger(p, defaut):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return defaut


def get(url, params):
    r = requests.get(url, params=params, timeout=30)
    if r.status_code != 200:
        try:
            e = r.json().get("error", {})
            raise Refus(f"HTTP {r.status_code}, code {e.get('code')}/{e.get('error_subcode')} : {e.get('message', '')[:160]}")
        except ValueError:
            raise Refus(f"HTTP {r.status_code}")
    return r.json()


def recent(iso):
    try:
        return time.mktime(time.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S")) >= LIMITE
    except Exception:
        return True


def facebook(faites):
    if not (FB_PAGE_ID and FB_PAGE_TOKEN):
        raise Refus("FB_PAGE_ID ou FB_PAGE_TOKEN absent")
    sortie = []
    posts = get(f"{FB}/{FB_PAGE_ID}/posts", {
        "fields": "id,created_time,message,permalink_url",
        "limit": 50, "access_token": FB_PAGE_TOKEN}).get("data", [])
    for p in posts:
        if not recent(p.get("created_time", "")):
            continue
        coms = get(f"{FB}/{p['id']}/comments", {
            "fields": "id,from,message,created_time,comments.limit(25){from}",
            "filter": "toplevel", "limit": 100, "access_token": FB_PAGE_TOKEN}).get("data", [])
        for c in coms:
            auteur = c.get("from") or {}
            if auteur.get("id") == FB_PAGE_ID or c["id"] in faites:
                continue
            reps = (c.get("comments") or {}).get("data", [])
            if any((r.get("from") or {}).get("id") == FB_PAGE_ID for r in reps):
                continue
            sortie.append({"reseau": "facebook", "id": c["id"], "auteur": auteur.get("name", "(masque)"),
                           "date": c.get("created_time", "")[:10], "texte": (c.get("message") or "")[:500],
                           "publication": (p.get("message") or "")[:80], "lien": p.get("permalink_url", "")})
    return sortie


def instagram(faites):
    if not (IG_ACCOUNT_ID and FB_PAGE_TOKEN):
        raise Refus("IG_ACCOUNT_ID ou FB_PAGE_TOKEN absent")
    sortie = []
    moi = get(f"{FB}/{IG_ACCOUNT_ID}", {"fields": "username", "access_token": FB_PAGE_TOKEN}).get("username")
    medias = get(f"{FB}/{IG_ACCOUNT_ID}/media", {
        "fields": "id,timestamp,caption,permalink,comments_count",
        "limit": 50, "access_token": FB_PAGE_TOKEN}).get("data", [])
    for m in medias:
        if not recent(m.get("timestamp", "")) or not m.get("comments_count"):
            continue
        coms = get(f"{FB}/{m['id']}/comments", {
            "fields": "id,username,text,timestamp,replies{username}",
            "limit": 50, "access_token": FB_PAGE_TOKEN}).get("data", [])
        for c in coms:
            if c.get("username") == moi or c["id"] in faites:
                continue
            reps = (c.get("replies") or {}).get("data", [])
            if any(r.get("username") == moi for r in reps):
                continue
            sortie.append({"reseau": "instagram", "id": c["id"], "auteur": c.get("username", ""),
                           "date": c.get("timestamp", "")[:10], "texte": (c.get("text") or "")[:500],
                           "publication": (m.get("caption") or "")[:80], "lien": m.get("permalink", "")})
    return sortie


def threads(faites):
    if not TH_TOKEN:
        raise Refus("THREADS_ACCESS_TOKEN absent")
    sortie = []
    moi = get(f"{TH}/me", {"fields": "id,username", "access_token": TH_TOKEN})
    fils = get(f"{TH}/me/threads", {"fields": "id,timestamp,text,permalink",
                                     "limit": 50, "access_token": TH_TOKEN}).get("data", [])
    for f in fils:
        if not recent(f.get("timestamp", "")):
            continue
        reps = get(f"{TH}/{f['id']}/conversation", {
            "fields": "id,username,text,timestamp,replied_to,is_reply_owned_by_me",
            "reverse": "false", "access_token": TH_TOKEN}).get("data", [])
        deja = {(r.get("replied_to") or {}).get("id") for r in reps if r.get("username") == moi.get("username")}
        for r in reps:
            if r.get("username") == moi.get("username") or r["id"] in faites or r["id"] in deja:
                continue
            sortie.append({"reseau": "threads", "id": r["id"], "auteur": r.get("username", ""),
                           "date": r.get("timestamp", "")[:10], "texte": (r.get("text") or "")[:500],
                           "publication": (f.get("text") or "")[:80], "lien": f.get("permalink", "")})
    return sortie


def lister():
    faites = set(charger(FAITES, []))
    tout, acces = [], {}
    for nom, fn in (("facebook", facebook), ("instagram", instagram), ("threads", threads)):
        try:
            l = fn(faites)
            tout += l
            acces[nom] = f"OK, {len(l)} commentaire(s) sans reponse"
        except Refus as e:
            acces[nom] = f"REFUS : {e}"
        except Exception as e:
            acces[nom] = f"ERREUR : {type(e).__name__}"
        print(f"::notice::{nom} : {acces[nom]}")
    print("=====ACCES=====")
    print(json.dumps(acces, ensure_ascii=False))
    print("=====COMMENTAIRES=====")
    print(json.dumps(tout, ensure_ascii=False))
    print("=====FIN=====")


def repondre():
    a_faire = charger(A_FAIRE, [])
    faites = charger(FAITES, [])
    echecs = 0
    for r in a_faire:
        if r["parent"] in faites:
            continue
        try:
            if r["reseau"] == "facebook":
                x = requests.post(f"{FB}/{r['parent']}/comments",
                                  data={"message": r["texte"], "access_token": FB_PAGE_TOKEN}, timeout=30)
            elif r["reseau"] == "instagram":
                x = requests.post(f"{FB}/{r['parent']}/replies",
                                  data={"message": r["texte"], "access_token": FB_PAGE_TOKEN}, timeout=30)
            elif r["reseau"] == "threads":
                c = requests.post(f"{TH}/me/threads", data={"media_type": "TEXT", "text": r["texte"],
                                  "reply_to_id": r["parent"], "access_token": TH_TOKEN}, timeout=30)
                c.raise_for_status()
                time.sleep(5)
                x = requests.post(f"{TH}/me/threads_publish",
                                  data={"creation_id": c.json()["id"], "access_token": TH_TOKEN}, timeout=30)
            else:
                continue
            x.raise_for_status()
            faites.append(r["parent"])
            print(f"::notice::{r['reseau']} : reponse publiee")
        except requests.HTTPError as e:
            echecs += 1
            try:
                err = e.response.json().get("error", {})
                detail = f"code {err.get('code')}/{err.get('error_subcode')} : {err.get('message', '')[:160]}"
            except Exception:
                detail = f"HTTP {e.response.status_code}"
            print(f"::error::{r['reseau']} : echec de la reponse ({detail})")
        except Exception as e:
            echecs += 1
            print(f"::error::{r['reseau']} : echec de la reponse ({type(e).__name__})")
    json.dump(faites, open(FAITES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    repondre() if MODE == "repondre" else lister()

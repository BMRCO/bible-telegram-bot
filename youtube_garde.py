"""youtube_garde.py : refuse d'envoyer une video si le jeton YouTube pointe
vers une autre chaine que celle de LaBible.app.

La chaine LaBible.app compte des centaines de videos. Un jeton obtenu sur le
mauvais compte ou la mauvaise chaine (chaine vide creee par Google) passerait
sans erreur et publierait au mauvais endroit : on verifie donc le nombre de
videos avant chaque envoi. L'exception levee suit le meme chemin qu'un jeton
expire : les autres plateformes continuent.
"""

MIN_VIDEOS = 100


def verifier_chaine(yt):
    items = yt.channels().list(part="snippet,statistics", mine=True).execute().get("items", [])
    if not items:
        raise RuntimeError("jeton YouTube sans chaine : envoi annule")
    n = int(items[0].get("statistics", {}).get("videoCount", 0) or 0)
    if n < MIN_VIDEOS:
        titre = items[0].get("snippet", {}).get("title", "?")
        raise RuntimeError(f"jeton YouTube lie a la chaine « {titre} » ({n} videos), "
                           f"pas a LaBible.app : envoi annule")
    return items[0]["id"]


# ---------------------------------------------------------------------------
# Hashtags YouTube (BC, 10 dec. 2026 : « melhora as hashtags dos videos e
# shorts »). YouTube affiche les 3 premiers hashtags de la description au-dessus
# du titre et ignore tout au-dela de 15 : on met en tete ce que les gens
# cherchent (le theme, le livre ou le Psaume, « Bible »), la marque en dernier,
# 8 au plus, sans #Shorts (inutile aujourd'hui pour classer un Short).
# Appliquee a chaque envoi : hashtags_youtube(body) avant videos().insert.
import re as _re

LIVRES = ["Genèse", "Exode", "Lévitique", "Nombres", "Deutéronome", "Josué", "Juges", "Ruth",
          "1 Samuel", "2 Samuel", "1 Rois", "2 Rois", "1 Chroniques", "2 Chroniques", "Esdras",
          "Néhémie", "Esther", "Job", "Psaumes", "Psaume", "Proverbes", "Ecclésiaste",
          "Cantique des cantiques", "Ésaïe", "Jérémie", "Lamentations", "Ézéchiel", "Daniel",
          "Osée", "Joël", "Amos", "Abdias", "Jonas", "Michée", "Nahum", "Habacuc", "Sophonie",
          "Aggée", "Zacharie", "Malachie", "Matthieu", "Marc", "Luc", "Jean", "Actes", "Romains",
          "1 Corinthiens", "2 Corinthiens", "Galates", "Éphésiens", "Philippiens", "Colossiens",
          "1 Thessaloniciens", "2 Thessaloniciens", "1 Timothée", "2 Timothée", "Tite", "Philémon",
          "Hébreux", "Jacques", "1 Pierre", "2 Pierre", "1 Jean", "2 Jean", "3 Jean", "Jude",
          "Apocalypse"]
_REF = _re.compile(r"(?<![\wÀ-ÿ])(" + "|".join(sorted((_re.escape(x) for x in LIVRES), key=len, reverse=True))
                   + r")\s+(\d+)(?::\d+)?", _re.I)
_TAG = _re.compile(r"#[\wÀ-ÿ]+")
# trop generaux ou propres a la marque : apres les hashtags du theme
GENERIQUES = {t.lower() for t in [
    "#Bible", "#ParoleDeDieu", "#LSG1910", "#LouisSegond", "#LaBibleApp", "#Shorts", "#Foi",
    "#Chrétien", "#BibleFrancaise", "#Méditation", "#VersetDuJour", "#BibleLSG1910"]}
QUEUE = ["#ParoleDeDieu", "#LouisSegond", "#LaBibleApp"]
# theme lu dans le titre (les anciennes videos ont parfois 16 hashtags sans ordre)
THEMES_TITRE = [("pour dormir", "#Dormir"), ("derniers temps", "#DerniersTemps"),
                ("quiz", "#QuizBiblique"), ("promesse", "#PromesseDeDieu"),
                ("protection", "#Protection"), ("sagesse", "#Sagesse"),
                ("prophétie", "#Prophétie"), ("parabole", "#Parabole"),
                ("comment prier", "#CommentPrier"), ("prière", "#Prière"),
                ("lecture audio", "#BibleAudio"), ("paroles de jésus", "#Jésus")]
VAGUES = {t.lower() for t in ["#Jésus", "#JésusChrist", "#Dieu", "#Évangile", "#Espérance",
                               "#GrâceDeDieu", "#Amen", "#Christ", "#Louange", "#Bénédiction"]}


def specifiques_tries(anciens, titre):
    """Hashtags du theme : celui du titre d'abord, les vagues ensuite."""
    spec = [t for t in anciens if t.lower() not in GENERIQUES]
    tl = (titre or "").lower()
    theme = next((h for k, h in THEMES_TITRE if k in tl), None)
    if theme and theme.lower() not in VAGUES:
        spec = [theme] + [t for t in spec if t.lower() != theme.lower()]
    elif theme:
        spec = [theme] + [t for t in spec if t.lower() != theme.lower()]
    precis = [t for t in spec if t.lower() not in VAGUES or t == spec[0]]
    return precis + [t for t in spec if t not in precis]
MAXI = 8


def hashtag_livre(titre):
    """« Psaumes 91:1 » -> #Psaume91 ; « Proverbes 3 » -> #Proverbes3 ;
    « Jean 3:16 » -> #Jean ; rien si le titre ne cite aucun livre."""
    m = _REF.search(titre or "")
    if not m:
        return None
    livre = next((x for x in LIVRES if x.lower() == m.group(1).lower()), m.group(1))
    plage = _re.match(r"\s*(à|-|–)\s*\d", titre[m.end():]) and ":" not in m.group(0)
    if livre.startswith("Psaume") and plage:
        return "#Psaumes"
    if livre.startswith("Psaume"):
        return f"#Psaume{m.group(2)}"
    if livre == "Proverbes":
        return f"#Proverbes{m.group(2)}"
    return "#" + "".join(w[:1].upper() + w[1:] for w in livre.split())


_LIVRES_TAGS = {"#" + "".join(w[:1].upper() + w[1:] for w in x.split()).lower() for x in LIVRES}


def est_livre(t):
    tl = t.lower()
    return tl in _LIVRES_TAGS or bool(_re.fullmatch(r"#[\wÀ-ÿ]+?\d+", tl)) and \
        _re.sub(r"\d+$", "", tl) in _LIVRES_TAGS | {"#psaume"}


def ordonner(anciens, titre, avec_marque):
    """Ordre commun : theme, puis le Psaume ou chapitre (#Psaume91) ou un 2e theme
    precis, #Bible, puis le reste ; resultat stable si on le repasse."""
    spec = specifiques_tries(anciens, titre)
    livres = [t for t in spec if est_livre(t)]
    spec = [t for t in spec if not est_livre(t)]
    numerotes = [t for t in livres if _re.search(r"\d$", t)]
    du_titre = hashtag_livre(titre)
    if numerotes:
        livre = numerotes[0]
    elif du_titre and _re.search(r"\d$", du_titre):
        livre = du_titre                               # « Psaumes 37:7 » -> #Psaume37
    else:
        livre = livres[0] if livres else du_titre
    numerote = bool(livre and _re.search(r"\d$", livre))
    precis = [t for t in spec[1:] if t.lower() not in VAGUES]
    vagues = [t for t in spec[1:] if t.lower() in VAGUES]
    if numerote:
        deux = [livre]
    elif precis:
        deux = precis[:1]
    elif livre:
        deux = [livre]
    else:
        deux = vagues[:1]
    ordre = spec[:1] + deux + ["#Bible"] + precis + ([livre] if livre else []) + vagues[:1]
    if any(t.lower() == "#versetdujour" for t in anciens):
        ordre.append("#VersetDuJour")
    ordre += vagues[1:2] + QUEUE
    out, vus = [], set()
    for t in ordre:
        if t and t.lower() not in vus and (avec_marque or t.lower() not in MARQUE):
            vus.add(t.lower())
            out.append(t)
    return out


def hashtags_youtube(body):
    """Reecrit la ligne de hashtags de la description (body de videos().insert)."""
    installer_archive()          # canal prive d'archive (voir plus bas)
    sn = body.get("snippet", {})
    desc, titre = sn.get("description", ""), sn.get("title", "")
    lignes = desc.rstrip().split("\n")
    anciens = []
    while lignes and (not lignes[-1].strip() or all(_TAG.fullmatch(w) for w in lignes[-1].split())):
        anciens = _TAG.findall(lignes.pop()) + anciens
    if not anciens:
        return limiter_octets(body)                    # rien a reordonner
    if len(anciens) <= 5 and anciens[0].lower() in ("#psaumespourdormir", "#biblepourdormir"):
        return limiter_octets(body)    # videos pour dormir : 5 hashtags choisis a la main (BC, 26 dec. 2026)
    nouveaux, vus = [], set()

    def ajouter(t):
        if t and t.lower() not in vus:
            vus.add(t.lower())
            nouveaux.append(t)

    nouveaux = ordonner(anciens, titre, avec_marque=True)
    sn["description"] = "\n".join(lignes).rstrip() + "\n\n" + " ".join(nouveaux[:MAXI])
    return limiter_octets(body)


def limiter_octets(body, maxi=4990):
    """YouTube refuse une description de plus de 5000 octets (UTF-8) ; on coupe le
    texte avant la ligne de hashtags, a une fin de ligne (14 dec. 2026)."""
    sn = body.get("snippet", {})
    desc = sn.get("description", "")
    if len(desc.encode("utf-8")) <= maxi:
        return body
    corps, sep, tags = desc.rpartition("\n\n")
    if not sep or not tags.startswith("#"):
        corps, tags = desc, ""
    queue = ("\n\n" + tags) if tags else ""
    place = maxi - len(queue.encode("utf-8")) - 4
    coupe = corps.encode("utf-8")[:place].decode("utf-8", "ignore")
    coupe = coupe[:coupe.rfind("\n")] if "\n" in coupe else coupe
    sn["description"] = coupe.rstrip() + "\n…" + queue
    return body


# Instagram et Facebook (BC, 10 dec. 2026 : « cuida das hashtags do Facebook e do
# Instagram tb »). Instagram : Meta conseille 3 a 5 hashtags precis ; Facebook :
# 2 ou 3 suffisent, au-dela ils encombrent. Ni #LaBibleApp ni #LSG1910 (personne
# ne les cherche ; la marque est dans le texte et le profil).
MAXI_RESEAU = {"ig": 5, "fb": 3}
MARQUE = {"#labibleapp", "#lsg1910", "#shorts", "#biblelsg1910"}


def hashtags_reseau(texte, reseau):
    """Reecrit la derniere ligne de hashtags d'une legende Instagram ou Facebook."""
    if not texte or reseau not in MAXI_RESEAU:
        return texte
    lignes = texte.rstrip().split("\n")
    anciens = []
    while lignes and (not lignes[-1].strip() or all(_TAG.fullmatch(w) for w in lignes[-1].split())):
        anciens = _TAG.findall(lignes.pop()) + anciens
    if not anciens:
        return texte
    corps = "\n".join(lignes).rstrip()
    nouveaux = ordonner(anciens, corps, avec_marque=False)
    nouveaux = [t for t in nouveaux if t.lower() not in {"#louissegond"}]
    return corps + "\n\n" + " ".join(nouveaux[:MAXI_RESEAU[reseau]])


# ---------------------------------------------------------------------------
# Canal prive d'archive sur Telegram (BC, 12 dec. 2026 : « um canal privado de
# backup no telegram para onde vão todos os vídeos postados », pour les
# reprendre a la main sur d'autres reseaux et en garder une trace).
#
# Chaque video que l'API YouTube accepte part aussi dans ce canal, avec son
# titre et sa description. Un seul point d'entree pour tous les scripts :
# hashtags_youtube(body) est deja appele avant chaque videos().insert, il pose
# ici un crochet sur googleapiclient (execute / next_chunk) qui reconnait la
# reponse « youtube#video » d'un envoi et retrouve le fichier envoye.
#
# Jamais bloquant : sans TELEGRAM_SAUVEGARDE (identifiant -100... du canal,
# secret du depot) rien ne se passe ; une erreur d'archive n'arrete pas la
# publication. Rien n'est jamais envoye au canal public TELEGRAM_CHANNEL.
# L'API des bots refuse les fichiers de plus de 50 Mo : au-dela (lectures
# longues), le canal recoit le titre, la description et le lien YouTube.
import os as _os

TELEGRAM_MAX = 49 * 1024 * 1024
_ARCHIVEES = set()


def _legende(titre, description, vid):
    lien = f"https://youtu.be/{vid}"
    tete = f"{titre}\n{lien}\n\n"
    return (tete + (description or ""))[:1024]


def canal_archive():
    """Identifiant du canal. Telegram Web (version K) affiche « -123... » sans le
    « 100 » des canaux : on le remet, l'API ne connait que « -100123... »."""
    c = _os.environ.get("TELEGRAM_SAUVEGARDE", "").strip()
    # l'adresse entiere de Telegram Web collee telle quelle (« https://web.telegram.org/k/#-123... »)
    m = _re.search(r"(-?\d{6,})\s*$", c.split("#")[-1])
    if m:
        c = m.group(1)
    if c.startswith("-") and not c.startswith("-100") and c[1:].isdigit():
        c = "-100" + c[1:]
    elif c.isdigit():
        c = "-100" + c
    return c


def archiver(chemin, vid, titre, description):
    canal = canal_archive()
    jeton = _os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not (canal and jeton) or vid in _ARCHIVEES:
        return
    _ARCHIVEES.add(vid)
    import requests
    base = f"https://api.telegram.org/bot{jeton}"
    try:
        taille = _os.path.getsize(chemin) if chemin and _os.path.exists(chemin) else 0
        if 0 < taille <= TELEGRAM_MAX:
            with open(chemin, "rb") as f:
                r = requests.post(f"{base}/sendVideo", timeout=300,
                                  data={"chat_id": canal, "caption": _legende(titre, description, vid),
                                        "supports_streaming": True, "disable_notification": True},
                                  files={"video": (_os.path.basename(chemin), f, "video/mp4")})
        else:
            texte = _legende(titre, description, vid)
            if taille:
                texte = f"[{taille / 1048576:.0f} Mo, trop lourd pour Telegram]\n" + texte
            r = requests.post(f"{base}/sendMessage", timeout=60,
                              data={"chat_id": canal, "text": texte[:4096], "disable_notification": True})
        if r.status_code == 200:
            print(f"🗄️  Archive Telegram : {titre[:60]}")
        else:
            print(f"⚠️  Archive Telegram non envoyee : HTTP {r.status_code} {r.text[:150]}")
    except Exception as e:
        print(f"⚠️  Archive Telegram non envoyee : {type(e).__name__} : {str(e)[:150]}")


def _apres_envoi(req, rep):
    try:
        if not (isinstance(rep, dict) and rep.get("kind") == "youtube#video" and rep.get("id")):
            return
        media = getattr(req, "resumable", None)
        chemin = getattr(media, "_filename", None)
        if not chemin:
            return
        import json as _json
        corps = req.body if isinstance(req.body, str) else (req.body or b"").decode("utf-8", "ignore")
        try:
            snippet = _json.loads(corps).get("snippet", {})
        except ValueError:
            snippet = {}
        titre = snippet.get("title") or rep.get("snippet", {}).get("title", "")
        description = snippet.get("description") or rep.get("snippet", {}).get("description", "")
        archiver(chemin, rep["id"], titre, description)
    except Exception as e:
        print(f"⚠️  Archive Telegram : {type(e).__name__} : {str(e)[:150]}")


def installer_archive():
    try:
        from googleapiclient import http as _h
    except ImportError:
        return
    if getattr(_h.HttpRequest, "_archive_labible", False):
        return
    _execute, _next_chunk = _h.HttpRequest.execute, _h.HttpRequest.next_chunk

    def execute(self, *a, **k):
        rep = _execute(self, *a, **k)
        _apres_envoi(self, rep)
        return rep

    def next_chunk(self, *a, **k):
        statut, rep = _next_chunk(self, *a, **k)
        if rep is not None:
            _apres_envoi(self, rep)
        return statut, rep

    _h.HttpRequest.execute = execute
    _h.HttpRequest.next_chunk = next_chunk
    _h.HttpRequest._archive_labible = True


installer_archive()

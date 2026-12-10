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
    sn = body.get("snippet", {})
    desc, titre = sn.get("description", ""), sn.get("title", "")
    lignes = desc.rstrip().split("\n")
    anciens = []
    while lignes and (not lignes[-1].strip() or all(_TAG.fullmatch(w) for w in lignes[-1].split())):
        anciens = _TAG.findall(lignes.pop()) + anciens
    if not anciens:
        return body                                    # rien a reordonner
    nouveaux, vus = [], set()

    def ajouter(t):
        if t and t.lower() not in vus:
            vus.add(t.lower())
            nouveaux.append(t)

    nouveaux = ordonner(anciens, titre, avec_marque=True)
    sn["description"] = "\n".join(lignes).rstrip() + "\n\n" + " ".join(nouveaux[:MAXI])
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

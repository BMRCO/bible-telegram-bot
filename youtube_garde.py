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
MAXI = 8


def hashtag_livre(titre):
    """« Psaumes 91:1 » -> #Psaume91 ; « Proverbes 3 » -> #Proverbes3 ;
    « Jean 3:16 » -> #Jean ; rien si le titre ne cite aucun livre."""
    m = _REF.search(titre or "")
    if not m:
        return None
    livre = next((x for x in LIVRES if x.lower() == m.group(1).lower()), m.group(1))
    if livre.startswith("Psaume"):
        return f"#Psaume{m.group(2)}"
    if livre == "Proverbes":
        return f"#Proverbes{m.group(2)}"
    return "#" + "".join(w[:1].upper() + w[1:] for w in livre.split())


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
    garder = lambda t: t.lower() not in GENERIQUES
    nouveaux, vus = [], set()

    def ajouter(t):
        if t and t.lower() not in vus:
            vus.add(t.lower())
            nouveaux.append(t)

    specifiques = [t for t in anciens if garder(t)]
    livre = hashtag_livre(titre)
    if livre and any(t.lower().startswith(livre.lower()) for t in specifiques):
        livre = None                                   # deja la (#Exode39, #Psaume91…)
    # les 3 premiers (affiches au-dessus du titre) : theme, livre ou 2e theme, #Bible
    # un Psaume ou un chapitre des Proverbes (#Psaume91) est tres cherche : 2e place ;
    # un livre seul (#Luc) passe apres #Bible
    numerote = bool(livre and _re.search(r"\d$", livre))
    for t in specifiques[:1]:
        ajouter(t)
    if numerote:
        ajouter(livre)
    for t in specifiques[1:]:
        if len(nouveaux) >= 2:
            break
        ajouter(t)
    ajouter("#Bible")
    ajouter(livre)
    for t in specifiques[1:4]:
        ajouter(t)
    if any(t.lower() == "#versetdujour" for t in anciens):
        ajouter("#VersetDuJour")
    for t in QUEUE:
        ajouter(t)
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
    livre = hashtag_livre(corps)
    specifiques = [t for t in anciens if t.lower() not in GENERIQUES]
    if livre and any(t.lower().startswith(livre.lower()) for t in specifiques):
        livre = None
    numerote = bool(livre and _re.search(r"\d$", livre))
    ordre = specifiques[:1] + ([livre] if numerote else []) + specifiques[1:2] + ["#Bible"]
    if any(t.lower() == "#versetdujour" for t in anciens):
        ordre.append("#VersetDuJour")
    ordre += specifiques[2:3] + ([livre] if livre and not numerote else []) + ["#ParoleDeDieu"]
    nouveaux, vus = [], set()
    for t in ordre:
        if t and t.lower() not in vus and t.lower() not in MARQUE:
            vus.add(t.lower())
            nouveaux.append(t)
    return corps + "\n\n" + " ".join(nouveaux[:MAXI_RESEAU[reseau]])

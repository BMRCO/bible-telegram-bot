"""contexte.py : jamais un verset isole qui n'a pas de sens seul.

Regle de BC (9 dec. 2026) : « Tem que completar os versiculos com o contexto.
Nunca versiculos isolados se nao tiver sentido. »

  - avec_contexte(livre, ch, v1, v2) : un passage qui commence au milieu d'une
    phrase (minuscule) prend le ou les versets d'avant ; un passage qui s'arrete
    au milieu d'une phrase (virgule, point-virgule, deux-points, pas de point)
    prend le ou les suivants. Trois versets de plus au maximum de chaque cote.
  - joindre(livre, ch, v1, v2) : le texte du passage, versets joints tels qu'ils
    sont ecrits. Le fichier de la Bible finit chaque verset par un point ; quand
    le verset suivant continue la phrase (minuscule), ce point devient une
    virgule (c'est la ponctuation de la LSG 1910 a ces endroits).

Le texte biblique lui-meme (bible/lsg1910.json) n'est jamais modifie.
"""
from bot import clean_text, load_verse, strip_rubric

MAXI = 3


def _texte(livre, ch, n):
    try:
        t = load_verse(livre, ch, n)
    except (KeyError, IndexError, ValueError):
        return None
    return clean_text(strip_rubric(t)).strip() if t else None


def avec_contexte(livre, ch, v1, v2=None, maxi=MAXI):
    v2 = v2 or v1
    for _ in range(maxi):
        t = _texte(livre, ch, v1)
        if v1 > 1 and t and t[:1].islower() and _texte(livre, ch, v1 - 1):
            v1 -= 1
        else:
            break
    for _ in range(maxi):
        t = _texte(livre, ch, v2)
        if t and not t.rstrip().endswith((".", "!", "?", "»")) and _texte(livre, ch, v2 + 1):
            v2 += 1
        else:
            break
    return v1, v2


def joindre_brut(livre, ch, v1, v2):
    """Versets bruts (avant clean_text) joints, point de fin de verset devenu
    virgule quand le verset suivant commence par une minuscule."""
    bruts = [load_verse(livre, ch, n) for n in range(v1, v2 + 1)]
    out = []
    for k, x in enumerate(bruts):
        x = x.rstrip()
        suivant = _texte(livre, ch, v1 + k + 1) if k + 1 < len(bruts) else None
        if suivant and suivant[:1].islower() and x.endswith(".") and not x.endswith(".."):
            x = x[:-1] + ","
        out.append(x)
    return " ".join(out)


# Versets qui commencent par « Il », « Elle », « Ils », « Ses »… sans dire de qui
# il s'agit : on les publie avec le verset qui le dit (revue du 9 dec. 2026), ou
# on les retire quand ce contexte serait trop long. Cle : « Livre C:V » tel
# qu'ecrit dans les listes (Psaumes au pluriel) ; valeur : (debut, fin) ou None.
REMPLACER = {
    "Apocalypse 12:11": (10, 11),
    "Psaumes 147:3": (2, 3),
    "Lamentations 3:23": (22, 23),
    "Tite 2:13": (11, 13),
    "Tite 2:12": (11, 13),
    "Ésaïe 40:29": (28, 29),
    "Psaumes 23:2": (1, 2),
    "Psaumes 23:3": (1, 3),
    "Psaumes 107:20": (19, 20),
    "Psaumes 107:35": None,
    "Matthieu 20:26": (25, 26),
    "Marc 10:43": (42, 43),
    "Marc 1:15": (14, 15),
    "Luc 10:27": (26, 27),
    "Michée 7:19": (18, 19),
    "2 Corinthiens 2:7": None,
    "2 Corinthiens 2:6": None,
    "Jérémie 17:8": (7, 8),
    "Psaumes 102:17": (16, 17),
    "Ésaïe 2:4": (3, 4),
    "Ésaïe 11:3": (2, 3),
    "Ésaïe 35:2": (1, 2),
    "Ésaïe 42:2": (1, 3),
    "Ésaïe 42:3": (1, 3),
    "Ésaïe 42:4": None,
    "Ésaïe 53:2": (1, 2),
    "Matthieu 24:31": (30, 31),
    "Actes 1:7": (6, 7),
    "2 Thessaloniciens 1:10": None,
    "Apocalypse 19:16": None,
    "Apocalypse 21:4": (3, 4),
    "Apocalypse 21:25": (23, 25),
    "Apocalypse 21:27": None,
    "Daniel 2:22": (20, 22),
    "Psaumes 91:4": (3, 4),
    "Psaumes 91:15": (14, 15),
    "Psaumes 121:3": (2, 3),
    "Psaumes 18:19": None,
    "Ecclésiaste 3:11": (10, 11),
    "Proverbes 31:25": None,
    "Psaumes 1:3": (1, 3),
    "Psaumes 40:2": (1, 3),
    "Psaumes 40:3": (1, 3),
    "Psaumes 25:9": (8, 9),
}


import re as _re
_PRONOM = _re.compile(r"^(Il|Elle|Ils|Elles|Lui|Ses|Son|Sa|Leur|Leurs)\b")
_IMPERSONNEL = _re.compile(r"^Il (y a|y aura|n[’']y a|est (bon|beau|temps)|faut|arrivera|n[’']en)\b")


def etendre(livre, ch, v1, v2=None, pronoms=False):
    """(debut, fin) a publier pour l'entree de liste (livre, ch, v1[, v2]), ou None
    si le passage ne se comprend pas seul et n'a pas de contexte court.
    pronoms=True (listes du site, non revues une a une) : un passage qui commence
    par « Il », « Ils », « Ses »… (hors « Il y a », « Il faut »…) prend aussi un ou
    deux versets d'avant."""
    v2 = v2 or v1
    cle = f"{livre} {ch}:{v1}" + (f"-{v2}" if v2 != v1 else "")
    if cle in REMPLACER:
        r = REMPLACER[cle]
        if r is None:
            return None
        v1, v2 = r
    v1, v2 = avec_contexte(livre, ch, v1, v2)
    if pronoms:
        for _ in range(2):
            t = _texte(livre, ch, v1) or ""
            if v1 > 1 and _PRONOM.match(t) and not _IMPERSONNEL.match(t) and _texte(livre, ch, v1 - 1):
                v1 = avec_contexte(livre, ch, v1 - 1, v2)[0]
            else:
                break
    return v1, v2

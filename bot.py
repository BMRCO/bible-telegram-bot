import os
import json
import random
import re
import unicodedata
import datetime
import time
import math
import hashlib
import subprocess
import requests
import numpy as np
import socket
import traceback
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# ---------------------------------------------------------------------
# RESEAU : aucun appel ne doit pouvoir bloquer indefiniment.
#
# Les appels `requests` ont tous un timeout= explicite. Mais
# googleapiclient (upload YouTube, vignette) passe par httplib2, qui n'a
# AUCUN timeout par defaut : un next_chunk() sur une connexion figee
# bloque pour toujours, et rien ne l'interrompt.
#
# Run #1442 du 7 octobre 2026 : 30 min 24 s, tue par GitHub avec
# "The job has exceeded the maximum execution time of 30m0s". Aucune
# exception n'avait ete levee — il n'y a rien a rattraper quand ca bloque.
#
# NE PAS RETIRER CETTE LIGNE.
# ---------------------------------------------------------------------
socket.setdefaulttimeout(120)

TOKEN         = os.environ["TELEGRAM_BOT_TOKEN"]
CHANNEL       = os.environ["TELEGRAM_CHANNEL"]

FB_PAGE_ID    = os.environ.get("FB_PAGE_ID", "")
FB_PAGE_TOKEN = os.environ.get("FB_PAGE_TOKEN", "")
IG_ACCOUNT_ID = os.environ.get("IG_ACCOUNT_ID", "")
IMGBB_API_KEY = os.environ.get("IMGBB_API_KEY", "")
YT_CLIENT_ID      = os.environ.get("YOUTUBE_CLIENT_ID", "")
YT_CLIENT_SECRET  = os.environ.get("YOUTUBE_CLIENT_SECRET", "")
YT_REFRESH_TOKEN  = os.environ.get("YOUTUBE_REFRESH_TOKEN", "")
CLOUDINARY_CLOUD_NAME = os.environ.get("CLOUDINARY_CLOUD_NAME", "")
CLOUDINARY_API_KEY    = os.environ.get("CLOUDINARY_API_KEY", "")
CLOUDINARY_API_SECRET = os.environ.get("CLOUDINARY_API_SECRET", "")
THREADS_ACCESS_TOKEN = os.environ.get("THREADS_ACCESS_TOKEN", "")
PINTEREST_ACCESS_TOKEN = os.environ.get("PINTEREST_ACCESS_TOKEN", "")
PINTEREST_BOARD_ID     = os.environ.get("PINTEREST_BOARD_ID", "")

# Conversation privee de BC, pour les alertes de panne.
# VIT UNIQUEMENT DANS LES GITHUB SECRETS : ce depot est PUBLIC, et un
# chat_id est un identifiant personnel. Ne jamais ecrire la valeur ici.


# ---------------------------------------------------------------------
# ECHECS : ce qui a rate pendant ce run
#
# Avant : chaque fonction de publication imprimait son erreur et rendait
# la main. Le run restait vert. Une plateforme pouvait etre muette des
# semaines sans que rien ne le dise.
#
# Pire : une exception reseau (et non un code HTTP) n'etait rattrapee
# nulle part et tuait le run entier. Run du 9 octobre 2026 : ImgBB
# injoignable -> ConnectTimeout -> post_to_pinterest -> main() -> exit 1.
# Telegram, Facebook, Instagram et YouTube avaient deja publie, et
# save_json(PROGRESS_FILE) — derniere ligne de main() — n'a jamais tourne.
# Le verset est donc reste "non utilise" et ressort une seconde fois sur
# les quatre plateformes qui l'avaient deja recu.
#
# Republier est pire que rater.
# ---------------------------------------------------------------------
ECHECS = []


def _annoter_github(plateforme, detail):
    """Annotation GitHub Actions.

    Ajoute le 13 octobre 2026. Les echecs partiels etaient deja visibles — run
    rouge, e-mail GitHub — mais il fallait ouvrir le journal et le faire defiler
    pour savoir QUELLE plateforme et POURQUOI. Une annotation ::error:: parait
    dans la boite « Annotations », tout en haut de la page du run : un seul
    clic sur « View workflow run », sans ouvrir le journal.

    CORRIGE le 19 octobre 2026 : l'e-mail de notification GitHub n'affiche
    PAS le texte des annotations, seulement leur NOMBRE. Ce nombre reste un
    signal utile — 2 = rien de neuf (Node 20 + code de sortie), 3 ou plus =
    un motif ecrit attend sur la page du run. Mais le diagnostic lui-meme
    n'est pas dans l'e-mail. Ne pas le promettre.

    Le format n'accepte pas de saut de ligne : ils deviennent %0A. Les deux
    points doubles sont neutralises, sinon ils coupent la commande.
    """
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    def _net(t):
        return (str(t).replace("%", "%25").replace("\r", "")
                      .replace("\n", "%0A").replace("::", ":​:"))
    print(f"::error title=❌ {_net(plateforme)}::{_net(detail)}")


def signaler_echec(plateforme, detail):
    """Note un echec et l'imprime. Remplace les anciens print("❌ ...")."""
    detail = str(detail)[:300]
    ECHECS.append((plateforme, detail))
    print(f"❌ {plateforme} : {detail}")
    _annoter_github(plateforme, detail)


def publier(plateforme, fonction, *args, **kwargs):
    """Appelle une fonction de publication en l'isolant.

    Une plateforme qui tombe ne doit pas emporter les cinq autres, ni
    empecher l'enregistrement de la progression. Rattrape TOUT, y compris
    les exceptions reseau que les anciens print() ne voyaient pas.
    """
    try:
        return fonction(*args, **kwargs)
    except Exception as e:
        signaler_echec(plateforme, f"{type(e).__name__} : {e}")
        traceback.print_exc()
        return None


def finaliser(contexte):
    """Derniere instruction de chaque run.

    Sans echec : ne fait rien, le run reste vert, aucun bruit.
    Avec echecs : sort en code 1, pour que la notification GitHub parte.
    (L'alerte privee par Telegram a ete retiree le 15 nov. 2026, choix de BC.)
    """
    if not ECHECS:
        return
    raise SystemExit(1)

# ----- Filtro de plataforma -----
# Variavel ONLY_PLATFORM, passada pelos workflows.
#   all                        -> todas
#   telegram                   -> so uma (comportamento historico, mantido)
#   telegram,youtube,threads   -> varias, separadas por virgula
#
# PLATEFORMES vale None quando nao ha restricao. E a unica coisa que
# should_post() consulta; ONLY_PLATFORM fica para as mensagens e para a
# compatibilidade com os workflows antigos.
PLATEFORMES_CONNUES = {"telegram", "facebook", "instagram",
                       "youtube", "pinterest", "threads"}

ONLY_PLATFORM = os.environ.get("ONLY_PLATFORM", "all").strip().lower()
if ONLY_PLATFORM in ("", "all"):
    ONLY_PLATFORM = "all"
    PLATEFORMES = None
else:
    PLATEFORMES = {p.strip() for p in ONLY_PLATFORM.split(",") if p.strip()}
    _inconnues = PLATEFORMES - PLATEFORMES_CONNUES
    if _inconnues:
        # Une faute de frappe dans un nom de plateforme passerait inapercue :
        # le run reussirait en ne publiant nulle part. On arrete.
        raise SystemExit(
            "ONLY_PLATFORM : plateforme(s) inconnue(s) " + ", ".join(sorted(_inconnues))
            + ". Connues : " + ", ".join(sorted(PLATEFORMES_CONNUES)))
    print("📡 Plateformes : " + ", ".join(sorted(PLATEFORMES)))

# ----- Reference forcee (publication manuelle) -----
# FORCE_REF="Jean 3:16" ou "Romains 8:38-39" : publie CE verset au lieu de
# tirer le suivant du vivier. La progression du vivier n'avance pas.
FORCE_REF = os.environ.get("FORCE_REF", "").strip()

# Categories publiees sur le canal Telegram public.
#
# Par defaut : TOUTES. Le canal recoit chaque publication, comme les autres
# plateformes.
#
# Historique : la liste avait ete reduite a "proverbe,psaume" parce que
# Telegram n'est pas un fil — chaque message declenche une notification, et
# huit par jour semblaient fatiguer le canal. La restriction n'a rien change
# au nombre d'abonnes ; elle est donc levee.
#
# Pour restreindre a nouveau, definir la variable d'environnement dans le
# workflow, p. ex. TELEGRAM_CATEGORIES="proverbe,psaume". Les categories
# possibles sont celles de CATEGORIES : promise, jesus, psaume, proverbe,
# prophetie, protection. Une valeur vide = aucune restriction.
_tg_cats = os.environ.get("TELEGRAM_CATEGORIES", "")
TELEGRAM_CATEGORIES = {c.strip().lower() for c in _tg_cats.split(",") if c.strip()}


def should_post(platform: str) -> bool:
    """True se a plataforma deve publicar neste run. 'all' = publica em todas."""
    # Le filtre ne s'applique qu'aux publications automatiques : un envoi
    # force a la main (ONLY_PLATFORM=telegram) doit toujours passer.
    # Le filtre par categorie ne s'applique qu'aux publications automatiques :
    # si Telegram a ete nomme explicitement, c'est un envoi voulu, il passe.
    demande = PLATEFORMES is not None and "telegram" in PLATEFORMES
    if platform == "telegram" and TELEGRAM_CATEGORIES and not demande:
        cat = os.environ.get("BOT_CATEGORY", "").strip().lower()
        # Sans categorie (parabole, lancement manuel), on laisse passer.
        if cat and cat not in TELEGRAM_CATEGORIES:
            return False
    if PLATEFORMES is None:
        return True
    return platform in PLATEFORMES
# -------------------------------------------------------

PROGRESS_FILE = "progress.json"
BIBLE_FILE    = "bible/lsg1910.json"

FONT_SERIF      = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"
FONT_SERIF_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
FONT_SANS       = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

WATERMARK    = "LaBible.app"
# Ligne du carton de cloture des reels (12,7 s -> 15 s). Elle ne parait NI
# dans le pied de page NI dans les legendes : une seule fois, a la fin.
# Elle tourne par _rotate(), comme les clotures : la meme reference donne
# toujours la meme ligne, mais elle change d'une publication a l'autre.
# Toutes se terminent par « sur », le nom etant ecrit juste au-dessous.
LIGNES_FIN = [
    "Lisez le chapitre entier sur",
    "Le chapitre entier est sur",
    "Ce chapitre en entier sur",
    "La Bible entière, gratuitement, sur",
]
MINI_APP_URL = "https://t.me/BIBLE_APP_BOT/labible"
APP_URL      = "https://labible.app"


def slugify_book(name: str) -> str:
    """'Cantique des Cantiques' -> 'cantique-des-cantiques' ; 'Ésaïe' -> 'esaie'
    (même algorithme que generate_chapter_pages.py, cote labible.app)."""
    s = unicodedata.normalize("NFD", name)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = s.lower().replace(" ", "-")
    s = re.sub(r"[^a-z0-9-]", "", s)
    return s


def parse_ref_to_chapter_url(ref: str) -> str:
    """'Jean 3:16' ou '1 Corinthiens 13:4-6' -> lien direct vers la page du
    chapitre (labible.app/lsg/{livre}/{chapitre}). Repli sur APP_URL si le
    format de la référence n'est pas reconnu — jamais de lien casse."""
    m = re.match(r"^(.+?)\s+(\d+):\d+", (ref or "").strip())
    if not m:
        return APP_URL
    book, ch = m.group(1), m.group(2)
    return f"{APP_URL}/lsg/{slugify_book(book)}/{ch}"


def miniapp_start_param(ref: str) -> str:
    """'Jean 3:16' -> 'jean-3_16' ; 'Psaumes 91' -> 'psaumes-91'.

    Telegram n'accepte que [A-Za-z0-9_-] dans ?startapp= : le ':' du verset est
    donc remplace par '_'. Chaine vide si la reference n'est pas reconnue, pour
    que le bouton retombe sur la page d'accueil plutot que sur un lien casse."""
    m = re.match(r"^(.+?)\s+(\d+)(?::(\d+))?", (ref or "").strip())
    if not m:
        return ""
    slug = f"{slugify_book(m.group(1))}-{m.group(2)}"
    if m.group(3):
        slug += f"_{m.group(3)}"
    return slug


def miniapp_url(ref: str = None) -> str:
    """Lien vers la Mini App. Avec une reference, l'application s'ouvre
    directement sur le passage publie au lieu de sa page d'accueil."""
    sp = miniapp_start_param(ref) if ref else ""
    return f"{MINI_APP_URL}?startapp={sp}" if sp else MINI_APP_URL


def telegram_markup(ref: str = None) -> str:
    """Bouton unique place sous chaque publication du canal Telegram."""
    return json.dumps({"inline_keyboard": [[
        {"text": "📖 Lire dans LaBible.app", "url": miniapp_url(ref)},
    ]]})


HASHTAGS_BASE_IG = [
    "#LaBibleApp", "#VersetDuJour", "#LSG1910", "#Bible",
]

HASHTAGS_BASE_FB = [
    "#LaBibleApp", "#Bible", "#VersetDuJour", "#Foi", "#BibleFrancaise", "#LSG1910",
]

# Instagram (2026) : Meta recommande 3 à 5 hashtags precis plutot que d'en empiler
# beaucoup ; on garde 4 fixes + 1 seul tag de categorie, tres specifique (= 5 au total).
HASHTAGS_CAT_IG = {
    "promise":   ["#PromesseDeDieu"],
    "jesus":     ["#JésusChrist"],
    "psaume":    ["#Psaumes"],
    "proverbe":  ["#Sagesse"],
    "prophetie": ["#Prophétie"],
    "protection": ["#Protection"],
}

HASHTAGS_CAT_FB = {
    "promise":   ["#Promesse", "#Bénédiction"],
    "jesus":     ["#JésusChrist", "#GrâceDeDieu"],
    "psaume":    ["#Louange", "#Adoration"],
    "proverbe":  ["#Sagesse", "#Discernement"],
    "prophetie": ["#Prophétie", "#EspoirEnDieu"],
    "protection": ["#Protection", "#Refuge"],
}

CATEGORIES = {
    "promise":   {"key": "i_promise",   "file": "promesses_curated.json",  "emoji": "🌿", "tag": "#Promesse"},
    "jesus":     {"key": "i_jesus",     "file": "jesus_curated.json",       "emoji": "✝️", "tag": "#ParoleDeJésus"},
    "psaume":    {"key": "i_psaume",    "file": "psaumes_curated.json",     "emoji": "🎵", "tag": "#Psaumes"},
    "proverbe":  {"key": "i_proverbe",  "file": "proverbes_curated.json",   "emoji": "💡", "tag": "#Sagesse"},
    "prophetie": {"key": "i_prophetie", "file": "propheties_curated.json",  "emoji": "📯", "tag": "#Prophétie"},
    "protection": {"key": "i_protection", "file": "protection_curated.json", "emoji": "🛡️", "tag": "#Protection"},
}

# CTA par catégorie (FB/IG/Threads) — remplace la ligne générique unique
# "Partagez ce verset avec quelqu'un qui en a besoin 🙏" répétée partout.
# Vouvoiement, même ton que les CTA déjà utilisés sur TikTok (manuel).
# Une valeur peut etre une CHAINE (phrase unique) ou une LISTE : dans ce cas
# cta_for() tire par _rotate(), donc la meme reference donne toujours la meme
# phrase mais elle change d'une publication a l'autre.
#
# Pourquoi des listes : mesure du 24 septembre sur les viviers cures, la phrase
# fixe sortait sur 78 % des propheties, 75 % des « jesus », 61 % des proverbes.
# Le lecteur du canal voyait la meme ligne presque tous les jours.
#
# Chaque phrase est declarative, au vouvoiement, et ne dit rien que l'Ecriture
# ne dise (§2.3 du cahier). La marque temporelle doit correspondre a l'heure du
# cron : « aujourd'hui » le matin, « ce soir » pour les psaumes de 17h34 UTC.
CTA_BY_CATEGORY = {
    "promise": [
        "Une promesse de Dieu pour aujourd'hui. Partagez-la avec celui qui en a besoin 🙏",
        "Ce que Dieu promet, il l'accomplit. Partagez-la 🙏",
        "Ses promesses ne dépendent pas de nos forces. Partagez-la 🙏",
        "Dieu ne se rétracte pas. Partagez cette promesse 🙏",
        "Il est fidèle, celui qui a promis. Partagez-la 🙏",
        "La promesse tient, même quand l'attente dure. Partagez-la 🙏",
        "Aucune de ses paroles n'est tombée à terre. Partagez-la 🙏",
        "Ce qu'il a dit, il le fera. Partagez cette promesse 🙏",
        "Une parole donnée par Dieu ne se reprend pas. Partagez-la 🙏",
    ],
    "jesus": [
        "Les paroles de Jésus traversent les siècles. Partagez cette Parole 🙏",
        "Ses paroles ne passeront point. Partagez-les 🙏",
        "Il parle, et sa parole demeure. Partagez-la 🙏",
        "Ce qu'il a dit, il le dit encore. Partagez cette Parole 🙏",
        "Jamais homme n'a parlé comme cet homme. Partagez cette Parole 🙏",
        "Il enseignait comme ayant autorité. Partagez-la 🙏",
        "Ses paroles sont esprit et vie. Partagez-les 🙏",
        "Ce sont ses mots, rapportés tels quels. Partagez-les 🙏",
        "Sa parole s'adresse encore à qui la lit. Partagez-la 🙏",
    ],
    # 17h34 UTC = 19h34 en France : la journee est finie, la marque est le soir.
    "psaume": [
        "Que ce Psaume vous accompagne ce soir. Partagez-le 🙏",
        "Un Psaume pour finir le jour. Partagez-le 🙏",
        "Le soir venu, la Parole demeure. Partagez-la 🙏",
        "Que ces mots vous accompagnent jusqu'au repos. Partagez-les 🙏",
        "Un Psaume à relire avant la nuit. Partagez-le 🙏",
        "La nuit ne suspend pas sa garde. Partagez cette assurance 🙏",
        "Le repos vient de lui. Partagez-la 🙏",
        "Dieu écoute aussi le soir. Partagez-la 🙏",
        "Une prière déjà écrite, pour ce soir. Partagez-la 🙏",
    ],
    "proverbe": [
        "La sagesse de la Parole pour votre journée. Partagez-la 🙏",
        "La sagesse commence par la crainte de l'Éternel. Partagez-la 🙏",
        "Un proverbe se médite plus qu'il ne se lit. Partagez-le 🙏",
        "Gardez ce verset pour le moment venu. Partagez-le 🙏",
        "La sagesse se demande, et elle est donnée. Partagez-la 🙏",
        "Une parole dite à propos vaut de l'or. Partagez-la 🙏",
        "La sagesse ne vieillit pas. Partagez-la 🙏",
        "Il y a des mots qui éclairent une décision. Partagez-les 🙏",
        "La sagesse s'écoute avant de s'apprendre. Partagez-la 🙏",
    ],
    "prophetie": [
        "La Parole annoncée, la Parole accomplie. Partagez cette vérité 🙏",
        "Ce qui avait été annoncé s'est accompli. Partagez-la 🙏",
        "Dieu dit d'avance ce qu'il fera. Partagez cette vérité 🙏",
        "L'Écriture annonce avant de raconter. Partagez-la 🙏",
        "L'annonce précède les faits de plusieurs siècles. Partagez-la 🙏",
        "La prophétie ne vient pas d'une volonté d'homme. Partagez-la 🙏",
        "Ce qui est écrit s'accomplit. Partagez cette vérité 🙏",
        "Ce qui a été écrit d'avance l'a été pour notre instruction. Partagez-la 🙏",
        "Dieu tient parole, siècle après siècle. Partagez cette vérité 🙏",
    ],
    "protection": [
        "L'Éternel veille sur les siens. Partagez cette assurance 🙏",
        "Il garde ceux qui se confient en lui. Partagez-la 🙏",
        "Sa garde ne s'interrompt pas. Partagez cette assurance 🙏",
        "Le refuge est en Dieu, non dans les circonstances. Partagez-la 🙏",
        "Celui qui vous garde ne sommeille pas. Partagez cette assurance 🙏",
        "Il est un rempart pour qui se réfugie en lui. Partagez-la 🙏",
        "Rien ne se passe hors de sa vue. Partagez cette assurance 🙏",
        "Sous ses ailes vous trouvez un refuge. Partagez cette assurance 🙏",
        "Le jour commence sous sa garde. Partagez cette assurance 🙏",
    ],
}
CTA_DEFAULT = "Partagez ce verset avec quelqu'un qui en a besoin 🙏"

# ---------------------------------------------------
# OPTION A — CTA par mots-clés du verset (active par défaut)
# Chaque groupe : mots-clés (sous-chaînes, insensible à la casse) + plusieurs
# variantes de phrase, choisies au hasard à chaque publication pour éviter
# la répétition. Vérifiés dans l'ordre — le premier groupe qui matche gagne.
# ---------------------------------------------------
CTA_KEYWORD_GROUPS = [
    ("protection", [
        "refuge", "forteresse", "=rocher", "bouclier", "rempart", "abri",
        "protèg", "protégera", "veille sur", "gardera", "gardien", "te garde",
    ], [
        "Dieu est votre refuge en toute circonstance. Partagez cette protection 🙏",
        "Sous sa garde, rien ne vous atteint sans qu'il le permette. Partagez cette assurance 🙏",
        "Il est votre rocher et votre forteresse. Partagez cette confiance 🙏",
        "L'Éternel veille sur les siens à chaque instant. Partagez cette vérité 🙏",
    ], [
        # C'est l'HOMME qui garde, pas Dieu qui protege.
        "veille sur sa bouche", "gardera ma parole", "gardez mes commandements",
    ]),
    ("peur", [
        "crains", "crainte", "=peur", "effroi", "trembl", "épouvant",
    ], [
        "N'ayez crainte : il marche avec vous. Partagez cette parole avec quelqu'un qui a peur 🙏",
        "La peur recule devant sa présence. Partagez cet encouragement 🙏",
        "Il chasse toute crainte du cœur qui se confie en lui. Partagez cette paix 🙏",
    ], [
        # LA FAUTE LA PLUS GRAVE DU LOT. « La crainte de l'Eternel est le
        # commencement de la sagesse » : le verset COMMANDE cette crainte, et
        # la phrase de cloture disait que Dieu la chasse. Elle contredisait le
        # texte qu'elle accompagnait. Dix passages touches — Proverbes 1:7,
        # 9:10, 15:33, 22:4, 23:17, 2:1-5, Psaumes 111:10, Job 28:28,
        # Esaie 11:2-3, Ecclesiaste 12:13.
        "crainte de l'éternel", "crainte du seigneur", "crains l'éternel",
        "crains dieu", "crainte des hommes", "ont eu de la crainte",
        # « de peur que » = afin que ne pas. Aucun rapport avec la peur.
        "de peur que",
    ]),
    ("paix", [
        "paix", "tranquille", "tranquillité", "calme", "apaise",
    ], [
        "Recevez cette paix qui dépasse toute intelligence. Partagez-la 🙏",
        "Que ce verset apporte le calme. Partagez-le 🙏",
        "Sa paix surpasse toute agitation. Partagez cette tranquillité 🙏",
    ], [
        # Esaie 53:5 : « Le chatiment qui nous donne la paix est tombe sur
        # lui. » La paix y est le fruit de la croix, pas le calme d'une
        # journee. Idem pour le Prince de la paix (Esaie 9:6).
        "châtiment qui nous donne la paix", "prince de la paix",
        # Ici la paix est COMMANDEE au lecteur, pas donnee.
        "recherchez la paix", "procurent la paix",
        # « calme la fureur », « la querelle s'apaise » : rien a voir.
        "calme la fureur", "querelle s'apaise", "esprit calme",
    ]),
    ("amour", [
        "aime", "amour", "aimé", "charité", "tendresse",
    ], [
        "L'amour de Dieu ne s'épuise jamais. Partagez cette vérité 🙏",
        "Vous êtes aimé au-delà de ce que vous imaginez. Partagez cet amour 🙏",
        "Son amour est fidèle, jour après jour. Partagez-le avec un proche 🙏",
    ], [
        # L'amour de l'argent n'est pas l'amour de Dieu.
        "aime l'argent", "amour de l'argent", "aimera l'autre",
        # « bien-aimes » est un vocatif — Paul s'adresse a ses freres. Le mot
        # ne dit rien de l'amour de Dieu dans ces versets.
        "bien-aimé",
        # Ici l'amour est COMMANDE, pas recu.
        "aimez vos ennemis",
    ]),
    ("esperance", [
        "espérance", "espère", "espérer", "espoir", "avenir",
    ], [
        "Gardez espérance — Dieu est fidèle à ses promesses. Partagez avec celui qui doute 🙏",
        "Il tient l'avenir entre ses mains. Partagez cette espérance 🙏",
        "L'espérance en Dieu ne déçoit jamais. Partagez-la aujourd'hui 🙏",
    ], [
        # Proverbes 31:25 parle de la femme vaillante, pas de l'esperance en Dieu.
        "se rit de l'avenir",
    ]),
    ("force", [
        "force", "=fort", "forte", "courage", "fortifie", "puissance",
    ], [
        "Il renouvelle vos forces chaque jour. Partagez cet encouragement 🙏",
        "Soyez fort et courageux : il est avec vous. Partagez cette assurance 🙏",
        "Sa puissance se déploie dans votre faiblesse. Partagez cette vérité 🙏",
    ], [
        # La « puissance » du Fils de l'homme venant sur les nuees est celle du
        # jugement, pas un encouragement quotidien. Matthieu 24:30 et 26:64,
        # Marc 13:26, Luc 21:25-27, 2 Thessaloniciens 1:7-8.
        "sur les nuées", "sur une nuée", "fils de l'homme venant",
        # Proverbes 24:10 est un reproche : « Ta force n'est que detresse. »
        "ta force n'est que", "peu de puissance",
        # Esaie 11:2 : l'Esprit repose sur le CHRIST annonce, ce n'est pas un
        # encouragement adresse au lecteur. Proverbes 31:25 decrit la femme
        # vaillante, pas la force que Dieu donne.
        "esprit de conseil et de force", "revêtue de force",
    ]),
    # « sage » est ancre (=) : en sous-chaine il attrapait viSAGE, mesSAGEr et
    # uSAGE. Constate sur Esaie 53:3 — la prophetie du Serviteur souffrant se
    # terminait par une phrase sur la sagesse, parce que le verset dit
    # « visage ». Voir aussi Esaie 25:8, 50:6, Malachie 3:1, Proverbes 15:13,
    # Hebreux 5:14.
    #
    # « conseil » a ete RETIRE (9 septembre), pour la meme raison que
    # « enfants » l'avait ete du groupe famille : le mot apparait surtout dans
    # un sens contraire. Psaumes 1:1 dit « le conseil des mechants » — le
    # psaume enseigne a le REJETER — et Ephesiens 1:11 « le conseil de sa
    # volonte », qui est le decret de Dieu, pas un avis sage. Les Proverbes
    # legitimes (11:14, 15:22, 20:18, 27:9) ne perdent rien : ils retombent sur
    # le CTA de categorie, « La sagesse de la Parole pour votre journee ».
    ("sagesse", [
        "sagesse", "=sage", "discernement", "intelligence", "instruction",
    ], [
        "La sagesse de la Parole traverse les temps. Partagez-la 🙏",
        "Sa sagesse dépasse toute compréhension humaine. Partagez cette lumière 🙏",
        "Sa Parole instruit celui qui l'écoute. Partagez cet encouragement 🙏",
    ]),
    ("priere", [
        "prie", "prière", "invoque", "supplication",
    ], [
        "La prière fervente a une grande efficacité. Partagez cet encouragement 🙏",
        "Il entend chaque prière du cœur sincère. Partagez cette confiance 🙏",
    ]),
    ("pardon", [
        "pardonne", "pardon", "grâce", "miséricorde",
    ], [
        "Son pardon efface tout, sans condition. Partagez cette bonne nouvelle 🙏",
        "La grâce de Dieu couvre toute faute. Partagez cette vérité 🙏",
    ], [
        # Colossiens 3:12 : la misericorde y est un vetement a REVETIR par le
        # lecteur, pas le pardon que Dieu accorde.
        "entrailles de miséricorde",
    ]),
    ("deuil", [
        "console", "consolation", "pleure", "larmes", "deuil", "chagrin", "quebranté", "quebrantés",
    ], [
        "Il console ceux qui pleurent. Partagez ce réconfort avec un proche 🙏",
        "Même dans la peine, il reste proche. Partagez cette présence 🙏",
    ]),
    ("guerison", [
        "guéri", "guérison", "guérit", "guéris",
    ], [
        "Il guérit ceux qui ont le cœur brisé. Partagez cette espérance 🙏",
        "Sa guérison touche le corps et l'âme. Partagez cette vérité 🙏",
    ], [
        # Esaie 53:5 : « par ses meurtrissures nous sommes gueris ». La
        # guerison y est celle du peche, pas du corps. Y mettre « sa guerison
        # touche le corps et l'ame » serait lire l'expiation comme une
        # promesse de sante. Le verset retombe sur le CTA de sa categorie.
        "meurtrissures",
    ]),
    ("combat", [
        "ennemi", "victoire", "vainc", "vainqueur", "combat", "armure", "diable", "satan",
    ], [
        "En Christ, vous êtes plus que vainqueur. Partagez cette victoire 🙏",
        "Aucune arme forgée contre vous ne prospérera. Partagez cette assurance 🙏",
    ], [
        # Proverbes 24:17 defend precisement de se rejouir de la chute de
        # l'ennemi ; « vous etes plus que vainqueur » dirait le contraire.
        "ne te réjouis pas de la chute",
    ]),
    ("solitude", [
        "abandonnera", "délaissera", "jamais seul",
    ], [
        "Vous n'êtes jamais seul : il reste avec vous. Partagez cette présence 🙏",
        "Il ne vous abandonnera jamais. Partagez cette promesse 🙏",
    ]),
    # « enfants » retire : il apparait surtout dans des comparaisons (« Comme
    # un père a compassion de ses enfants », Psaumes 103:13) et dans des
    # instructions aux parents. Sur 34 versets qui declenchaient ce groupe, 31
    # ne le faisaient que par ce mot, et presque aucun ne parle du foyer.
    # Les 3 autres passent toujours ; le reste retombe sur le CTA de categorie.
    ("famille", [
        "famille", "foyer", "époux", "épouse",
    ], [
        "La sagesse de Dieu pour le foyer. Partagez avec votre famille 🙏",
        "Ses instructions bâtissent des familles fortes. Partagez cette parole 🙏",
    ]),
    ("confiance", [
        "confie", "confiance", "s'appuie", "remets", "espère en",
    ], [
        "Confiez-vous en l'Éternel de tout votre cœur. Partagez cette assurance 🙏",
        "Remettez votre sort entre ses mains. Partagez cette confiance 🙏",
        "Il dirige les pas de celui qui s'appuie sur lui. Partagez cette vérité 🙏",
    ]),
    ("gratitude", [
        "grâces", "reconnaissant", "louange", "remerci",
    ], [
        "Rendez grâces en toute circonstance. Partagez cette reconnaissance 🙏",
        "La louange ouvre le cœur à sa présence. Partagez cet encouragement 🙏",
    ]),
    ("prophetie", [
        "accompli", "prophète", "prophétie", "annoncé",
    ], [
        "Ce que Dieu annonce, il l'accomplit. Partagez cette vérité 🙏",
    ], [
        # 1 Jean 4:1 parle des FAUX prophetes ; Jacques 1:20 dit ce que la
        # colere de l'homme N'accomplit PAS. Le mot est la, le sens est inverse.
        "faux prophètes", "n'accomplit pas",
    ]),
    ("promesse", [
        "promesse", "promet",
    ], [
        "Une promesse de Dieu pour aujourd'hui. Partagez-la avec celui qui en a besoin 🙏",
    ]),
]


def _kw_present(kw, low):
    """Un mot-cle ordinaire est cherche en SOUS-CHAINE : c'est voulu, cela
    couvre les accords francais sans lister aime/aime/aimez/aimait.

    Mais la sous-chaine se retourne contre les mots courts : « sage » est
    dans visage, message et usage ; « paix » ne l'est dans rien, « foi » est
    dans fois et foie. Un mot-cle prefixe de « = » exige donc une frontiere
    de mot a GAUCHE, tout en gardant les suffixes a droite : « =sage »
    attrape sage, sages et sagesse, mais plus visage.
    """
    if kw.startswith("="):
        return re.search(r"\b" + re.escape(kw[1:]) + r"\w*", low) is not None
    return kw in low


def pick_cta_by_keywords(verse_text):
    """
    Cherche le premier groupe thématique dont un mot-clé apparaît dans le
    texte du verset (recherche insensible à la casse ; sous-chaîne par défaut,
    mot entier pour les clés préfixées de « = » — voir _kw_present).
    Retourne une phrase au hasard parmi les variantes du groupe, ou None
    si aucun groupe ne correspond.

    ⚠️ Le premier groupe qui correspond gagne : l'ORDRE de CTA_KEYWORD_GROUPS
    est significatif. Avant d'ajouter un mot-clé, mesurer sur les ~914
    passages publiables combien de versets il déclenche, et LIRE ceux qu'il
    attrape. Deux mots ont déjà dû être retirés pour avoir attrapé le sens
    contraire : « enfants » et « conseil ».
    """
    if not verse_text:
        return None
    # clean_text() pose des apostrophes TYPOGRAPHIQUES (U+2019) dans le texte
    # biblique. Sans cette normalisation, un motif ecrit avec l'apostrophe
    # droite ne matche jamais : « crainte de l'Eternel » passait au travers,
    # et c'etait exactement le cas le plus grave de la liste.
    low = verse_text.lower().replace("\u2019", "'")
    for groupe in CTA_KEYWORD_GROUPS:
        _name, keywords, phrases = groupe[0], groupe[1], groupe[2]
        exclusions = groupe[3] if len(groupe) > 3 else ()
        if not any(_kw_present(kw, low) for kw in keywords):
            continue
        # Le veto passe AVANT le choix de la phrase : un seul motif d'exclusion
        # present et le groupe entier est ecarte. Le verset retombe alors sur le
        # CTA de categorie, generique et toujours vrai. C'est voulu : devant un
        # doute, mieux vaut une phrase large qu'une phrase fausse.
        if any(x in low for x in exclusions):
            continue
        return random.choice(phrases)
    return None


# ---------------------------------------------------
# ACCROCHE — premiere ligne generee par l'API Claude
# ---------------------------------------------------
# Pourquoi la premiere ligne et pas la cloture : sur Instagram, Threads et
# Facebook, c'est la seule ligne visible avant le « ... plus ». La cloture,
# elle, reste fixe et ecrite a la main (SOCIAL_CLOSERS / TG_CLOSERS).
# L'accroche sert les QUATRE plateformes, Telegram compris.
#
# Registre retenu (« B ») : gagner l'attention par le CONTEXTE reel du passage
# — a qui il s'adresse, quand, dans quelle situation — jamais par une promesse
# ni un superlatif. Le prompt interdit explicitement d'inventer une date, un
# auteur ou une circonstance : c'est le seul risque reel de ce registre, et le
# repli fixe couvre le cas ou le modele n'a rien de sur a dire.
#
# ACTIVE par defaut. Pour couper sans toucher au code : definir la variable
# USE_AI_HOOK a "false" dans le workflow (ou en secret).
# Sans ANTHROPIC_API_KEY dans le workflow (meditation, thematique, pentecote,
# semaine sainte), l'appel est simplement saute : repli fixe, aucune erreur.
# Une panne d'API ne bloque jamais un post.
USE_AI_HOOK = os.environ.get("USE_AI_HOOK", "true").strip().lower() not in ("0", "false", "no", "off")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = "claude-haiku-4-5-20251001"

# Repli : vrai, sobre, sans fait a verifier.
#
# ⚠️ REGLE DE CONSTRUCTION, revue le 9 septembre. Un repli sert la CATEGORIE
# entiere, jamais un verset precis. Il doit donc etre vrai pour CHACUN des
# passages de cette categorie — sinon il affirme un fait faux, ce qui est pire
# que de ne rien dire. Quatre replis ont ete remplaces pour cette raison :
#
#  · « Une priere ecrite pour etre chantee » (psaume) — sortie le 9 septembre
#    sur Psaumes 112:1, qui ne porte AUCUN titre musical : c'est un psaume
#    alphabetique, de facture sapientiale. La phrase affirmait du texte quelque
#    chose qu'il ne dit pas. C'est BC qui l'a reperee dans le canal.
#  · « La sagesse des Proverbes… » et « Un proverbe se lit vite… » (proverbe) —
#    la categorie ne contient que 53 % de Proverbes ; les 87 autres passages
#    viennent de Romains, Jacques, Ephesiens, Matthieu, Esaie, Job, Josue…
#    Annoncer « les Proverbes » devant un verset de Romains est faux.
#  · « Une parole annoncee, puis accomplie » (prophetie) — plusieurs passages
#    de la categorie ne sont PAS accomplis (Apocalypse 21:4, « il n'y aura plus
#    ni deuil »). Le repli ne doit pas trancher sur l'accomplissement.
#
# Ce qui reste sur : le STATUT du texte (une promesse, une parole de Jesus, une
# assurance) et le geste de lecture. Pas le genre litteraire, pas la datation,
# pas l'accomplissement, pas le livre d'origine.
HOOK_FALLBACK = {
    "promise": [
        "Une promesse, pas un encouragement.",
        "Ce verset n'invite pas : il engage Dieu.",
    ],
    "jesus": [
        "Les paroles de Jésus, sans commentaire ajouté.",
        "Le texte est donné tel quel, sans glose.",
    ],
    "psaume": [
        "À lire lentement, puis à relire.",
        "Ces mots se prient autant qu'ils se lisent.",
    ],
    # ⚠️ « Une phrase courte, a porter toute la journee » a ete retiree le
    # 10 septembre — ecrite la veille par moi, en corrigeant justement des
    # replis qui affirmaient des faits faux. Elle annonce la LONGUEUR du
    # verset, et 39 des 189 passages de la categorie depassent 25 mots :
    # elle est sortie devant Josue 1:8 (44 mots), et Psaumes 1:1 en fait 79.
    # Un repli ne decrit pas le verset — il ne peut pas le voir.
    "proverbe": [
        "La sagesse de la Parole, donnée à lire.",
        "À garder avec vous.",
    ],
    "prophetie": [
        "Une parole annoncée. Dieu tient ce qu'il dit.",
        "Ce qui est annoncé ici vient de Dieu.",
    ],
    "protection": [
        "Ce que Dieu déclare aux siens.",
        "Une assurance donnée, pas une consolation.",
    ],
}
HOOK_FALLBACK_DEFAULT = ["Un verset de la Bible Louis Segond 1910."]

# Formules a rejeter : promesse creuse, statistique inventee, flatterie.
_HOOK_INTERDIT = re.compile(
    r"(%|\bva changer\b|\bchangera\b|\bpersonne ne\b|\bincroyable\b|\bsecret\b"
    r"|\bvous ne (croirez|devinerez)\b|\bla plupart des\b|\bjamais expliqu)", re.I)

# Marques d'un contexte que le modele ne connait pas et devine : hesitation
# entre deux circonstances (« dans l'exil ou l'epreuve ») ou adverbe de doute.
# S'il hesite, c'est qu'il n'en sait rien — on prend le repli fixe.
# Note : les motifs ne contiennent QUE des mots non accentues (« face a » ne
# matcherait pas « face à »), et « ou » ne peut pas matcher « ou » accentue.
_HOOK_HESITE = re.compile(
    r"((?:\bdans\b|\bdurant\b|\bpendant\b|\blors\b|\bface\b|\btemps\b"
    r"|\bmilieu\b|\bheure\b|\bmoment\b)[^.]{0,45}\bou\b"
    r"|peut-\w{2,5}re|\bsans doute\b|\bprobablement\b|\bsemble\b"
    r"|\bvraisemblablement\b|\bsupposer\b|\bcertains pensent\b)", re.I)

# Classe distincte de la precedente : ici le modele n'hesite pas, il ENCADRE.
# Il presente l'Ecriture comme un recit transmis, compile ou attribue — un
# cadre historico-critique qui la traite comme du folklore. Constate sur
# Genese 1:1 : « Moise rapporte le recit de la creation tel que transmis dans
# la tradition israelite ancienne. » Les deux filtres precedents laissaient
# passer : aucune hesitation, aucun adverbe de doute.
#
# Note sur les accents, differente de _HOOK_HESITE : ces mots-la en portent
# par nature. On ecrit les radicaux sans accent quand c'est possible
# (attribu-, compil-, transmis, tradition) et [ee] la ou il en faut.
_HOOK_TRADITION = re.compile(
    r"(\btradition\w*\b|\btransmis\w*\b|\battribu[ée]?\w*\b|\bcompil\w*\b"
    r"|\br[ée]dacteur\w*\b|\br[ée]daction\b|\bl[ée]gende\w*\b|\bmythe\w*\b"
    r"|\bfolklore\b|\brecueil\b|\bmis par ecrit\b|\bmis par écrit\b)", re.I)

# Cinquieme defense : la duree inventee.
#
# Constate le 10 septembre sur Romains 8:31 : « Paul ecrit a des eglises
# habitees par l'Esprit Saint depuis des annees. » Le texte ne donne aucune
# duree, et l'epitre elle-meme dit le contraire de ce que la phrase suppose :
# Paul n'etait JAMAIS alle a Rome (Romains 1:13, « j'ai souvent forme le projet
# d'aller vous voir, mais j'en ai ete empeche jusqu'ici »).
#
# Une duree vague est le raccourci le plus courant pour fabriquer du contexte :
# elle sonne informee, ne coute rien a ecrire, et n'est verifiable nulle part
# dans le passage. Aucun des quatre filtres precedents ne l'attrapait — la
# phrase n'hesite pas, ne recopie pas, ne parle pas de tradition.
#
# On vise la FORME « depuis / pendant / cela fait + quantite vague ». Une
# duree precise donnee par le texte lui-meme (« quarante ans », « trois
# jours ») passe, et c'est voulu : celle-la, le texte la dit.
_HOOK_DUREE = re.compile(
    r"((depuis|pendant|apr[eè]s)\s+(de\s+)?(tr[eè]s\s+)?"
    r"(longtemps|des\s+(ann[ée]es|mois|jours|si[eè]cles|d[ée]cennies|g[ée]n[ée]rations))"
    r"|cela fait des\s+(ann[ée]es|mois|si[eè]cles)"
    r"|de\s+longue\s+date|de\s+longues\s+ann[ée]es)", re.I)

# Septieme defense : la designation par la fonction.
#
# Constate le 11 septembre sur Romains 8:37 : « Avant la tribulation, la
# persecution et la faim, l'Apotre affirme qui nous rend vainqueurs. »
# Romains 8 — tout ce que le modele a sous les yeux — ne prononce pas une
# seule fois le nom de Paul. C'est Romains 1:1 qui le donne. « L'Apotre » est
# donc une etiquette de catechisme plaquee sur un chapitre qui ne nomme
# personne : exactement la meme faute que « les apotres » sur Luc 24:46, mais
# portee sur l'auteur au lieu du public.
#
# On rejette la fonction employee SEULE. « L'apotre Paul », « le prophete
# Esaie » passent : le nom propre suit, et la phrase devient verifiable. Le
# drapeau re.I ne doit pas atteindre le lookahead — sinon [A-Z] matcherait
# aussi les minuscules et le filtre ne servirait a rien — d'ou le (?-i:...).
_HOOK_TITRE = re.compile(
    r"\b(l['\u2019]ap[o\u00f4]tre|le psalmiste|l['\u2019][e\u00e9]vang[e\u00e9]liste"
    r"|le proph[e\u00e8]te|l['\u2019]auteur|l['\u2019][e\u00e9]crivain sacr"
    r"|le narrateur|le l[e\u00e9]gislateur)"
    r"(?!\s+(?-i:[A-Z\u00c9\u00c8\u00ca\u00c0\u00ce\u00d4\u00c2\u00db]))", re.I)

# Huitieme defense : la personne absente du chapitre.
#
# Les filtres precedents traitent des FORMULES. Celui-ci traite d'un FAIT
# verifiable : si l'accroche nomme quelqu'un, ce nom doit se trouver dans le
# chapitre que le modele avait sous les yeux. C'est ce que trois regles du
# prompt disent en prose depuis le 9 septembre, et que rien ne verifiait.
#
# Exemples reels : « Paul ecrit a des eglises... » devant Romains 8 — le
# chapitre ne prononce pas ce nom, c'est Romains 1:1 qui le donne ; « l'Apotre
# affirme... » devant Romains 8:37, meme faute.
#
# Les noms divins sont volontairement ABSENTS de la liste : Dieu, Jesus,
# Christ, le Seigneur, l'Eternel, l'Esprit ne sont jamais du contexte invente,
# et le prompt autorise a eclairer un passage par une autre page de l'Ecriture.
#
# Sans contexte de chapitre (livre indisponible), le controle est saute : on ne
# refuse pas faute de pouvoir verifier.
_PERSONNES = set("""apotre apotres psalmiste prophete prophetes evangeliste
auteur narrateur legislateur disciple disciples foule pharisien pharisiens
scribe scribes sacrificateur sacrificateurs anciens levites israelites
moise josue david salomon esaie jeremie ezechiel daniel osee jonas
paul pierre jean jacques matthieu marc luc timothee tite philemon barnabas
abraham isaac jacob joseph samuel saul elie elisee noe adam eve
marie marthe zachee lazare judas thomas etienne nicodeme pilate herode""".split())


def _sans_accents(txt):
    s = unicodedata.normalize("NFD", txt.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


# Les livres du Nouveau Testament, pour distinguer un renvoi d'une invention.
_LIVRES_NT = {"matthieu", "marc", "luc", "jean", "actes", "romains",
              "corinthiens", "galates", "ephesiens", "philippiens",
              "colossiens", "thessaloniciens", "timothee", "tite", "philemon",
              "hebreux", "jacques", "pierre", "jude", "apocalypse"}

_RX_CHRIST = re.compile(r"\bChrist\b|\bJ[ée]sus\b|\bMessie\b|Agneau de Dieu",
                        re.I)


def _est_ancien_testament(ref):
    m = re.match(r"^((?:\d\s)?.+?)\s+\d+:", (ref or "").strip())
    if not m:
        return False
    return _sans_accents(m.group(1)).split()[-1] not in _LIVRES_NT


def personnes_hors_chapitre(hook, contexte, ref=""):
    """Personnes nommees dans l'accroche que le chapitre ne nomme pas.
    Comparaison sur les 5 premieres lettres, pour que « apotre » et
    « apotres » comptent comme le meme mot.

    EXCEPTION — le renvoi au Nouveau Testament. Devant un passage de l'Ancien
    Testament, une accroche qui nomme le Christ fait ce que le prompt lui
    demande : dire qui le passage annonce. Elle nomme alors legitimement le
    temoin du Nouveau Testament qui etablit le lien — « l'Agneau de Dieu que
    Jean-Baptiste designe » (Jean 1:29) devant Esaie 53. Ce filtre refusait
    cette phrase parce qu'Esaie 53 ne prononce pas le nom de Jean ; il entrait
    donc en contradiction directe avec la regle du prompt.
    Le cas dangereux est l'inverse, et il reste couvert : pretendre que « Paul
    ecrit » devant un chapitre de Romains qui ne le nomme pas."""
    if not contexte:
        return []
    if _RX_CHRIST.search(hook) and _est_ancien_testament(ref):
        return []
    dans = {w[:5] for w in re.findall(r"[a-z]+", _sans_accents(contexte))}
    vues, manquantes = set(), []
    for w in re.findall(r"[a-z]+", _sans_accents(hook)):
        if w in _PERSONNES and w[:5] not in dans and w[:5] not in vues:
            vues.add(w[:5])
            manquantes.append(w)
    return manquantes


# Sixieme defense : l'accroche qui recopie le verset.
#
# Le defaut n'est pas une faute, c'est un gachis : la premiere ligne est la
# SEULE visible avant « ... plus », et elle sert a redire ce que le lecteur
# va lire deux lignes plus bas. Constate le 9 septembre sur Psaumes 1:1-3 :
# « Celui qui rejette le conseil des mechants prospere comme un arbre aupres
# de l'eau. » — conseil, mechants, arbre, eau : tout vient du verset.
#
# LIMITE CONNUE, a garder en tete : cette mesure est LEXICALE. Elle attrape la
# recopie, pas la paraphrase par synonymes. « Dieu satisfait celui qui a soif »
# devant « il a satisfait l'ame alteree » ne marque que 20 % et passe. C'est
# le prompt qui doit traiter ce cas ; ce filtre n'est que le dernier grillage.
_REFORM_STOP = set("""au aux avec ce ces dans de des du elle en et eux il ils je
la le les leur lui ma mais me meme mes moi mon ne nos notre nous on ou par pas
pour qu que qui sa se ses son sur ta te tes toi ton tu un une vos votre vous
ete etee etees etes etant suis est sommes sont sera serai seras serons seront
avons avez ont aura auras aurons auront comme si plus tout tous toute toutes
cela celui celle ceux car donc or ni lorsque quand alors ainsi aussi bien
encore deja jamais toujours etre avoir faire dire leurs""".split())


def _mots_de_contenu(txt):
    s = unicodedata.normalize("NFD", txt.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return [w for w in re.findall(r"[a-z]+", s)
            if len(w) > 3 and w not in _REFORM_STOP]


def taux_de_recopie(hook, verse_text):
    """Part des mots de contenu de l'accroche deja presents dans le verset.
    Comparaison sur les 5 premieres lettres, pour que « satisfait » et
    « satisfaire » comptent comme le meme mot."""
    h = _mots_de_contenu(hook)
    if not h:
        return 0.0
    v = {w[:5] for w in _mots_de_contenu(verse_text)}
    return sum(1 for w in h if w[:5] in v) / len(h)


# 0,40 — abaisse de 0,45 le 10 septembre.
#
# A 0,45, une reformulation est passee : sur Genese 1:27 (« Dieu crea l'homme a
# son image… il crea l'homme et la femme »), l'accroche « Au commencement, Dieu
# etablit l'homme et la femme dans sa propre ressemblance » marque 43 % et est
# sortie. C'est bien une reformulation : etablit = crea, ressemblance = image.
#
# Mesure sur les cas connus : les accroches saines tombent entre 0 et 17 %, les
# reformulations a 43 % et 50 %. Le trou est large ; 0,40 tombe dedans avec
# 23 points de marge sous la meilleure accroche saine. Ne pas descendre plus
# bas sans remesurer : sur un verset court, une bonne accroche partage
# fatalement quelques mots avec lui.
HOOK_RECOPIE_MAX = 0.40

# Une seule generation par publication : social_caption est appele une fois par
# plateforme ; sans cache on paierait 6 appels ET on publierait 6 accroches
# differentes pour le meme verset le meme jour.
_HOOK_CACHE = {}


# 6000 caracteres ~ 1500 tokens : 90 % des chapitres publies passent entiers
# (median 2983, p90 5752). Au-dessus, on decoupe — voir plus bas.
CONTEXTE_MAX_CAR = 6000


def contexte_du_chapitre(ref):
    """Le chapitre d'ou vient le verset, numerote, pour le donner au modele.

    POURQUOI. Jusqu'au 10 septembre, le prompt ne recevait QUE le verset isole.
    Toutes les inventions constatees viennent de la : le modele avait besoin de
    contexte, n'en avait aucun, et l'a fabrique.

      · « en descendant de Zachee » (Luc 19:10) — c'est Zachee qui descend, le
        chapitre le dit deux fois.
      · « des eglises habitees depuis des annees » (Romains 8:31) — une seule
        eglise, que Paul n'avait jamais visitee ; Romains 1 le dit.
      · « celui qui rejette le conseil des mechants prospere » (Psaumes 1) — le
        « Mais » du verset 2 donne la vraie cause, il etait hors du champ.

    Les trois etaient verifiables dans le chapitre. Le modele ne l'avait pas.

    Retourne "" si le chapitre est introuvable : le prompt fonctionne sans,
    exactement comme avant. Ce n'est jamais bloquant.

    Les chapitres tres longs (Psaumes 119, 13 000 caracteres) sont ramenes a
    une fenetre autour du verset : au-dela, on paie des tokens pour du texte
    qui n'eclaire plus le passage.
    """
    mm = re.match(r"^(.+?)\s+(\d+):(\d+)", ref.strip())
    if not mm:
        return ""
    book, ch, v0 = mm.group(1), mm.group(2), int(mm.group(3))
    try:
        index = get_bible_index()
        real = BOOK_NAME_MAP.get(book, book)
        versets = index.get(real, {}).get(ch)
        if not versets:
            return ""
        tous = sorted(int(n) for n in versets)
        entier = sum(len(versets[str(n)]) for n in tous)
        if entier <= CONTEXTE_MAX_CAR:
            nums = tous
        else:
            # Fenetre autour du verset, PLUS les deux premiers versets du
            # chapitre : c'est la qu'une epitre nomme ses destinataires et
            # qu'un recit plante la scene. Sans eux, on retombe pile dans
            # l'erreur de Romains 8:31, ou le destinataire a ete invente.
            fen = {n for n in tous if v0 - 12 <= n <= v0 + 12}
            nums = sorted(fen | set(tous[:2]))
        lignes, precedent = [], None
        for n in nums:
            if precedent is not None and n > precedent + 1:
                lignes.append("[...]")
            lignes.append(f"{n}. {clean_text(strip_rubric(versets[str(n)]))}")
            precedent = n
        return f"{book} {ch}\n" + "\n".join(lignes)
    except Exception as e:
        print(f"⚠️  Contexte du chapitre indisponible : {str(e)[:100]}")
        return ""


# Neuvieme defense : l'accroche doit DECLARER ce qu'elle apporte.
#
# Toutes les defenses precedentes sont lexicales ou factuelles. Il restait un
# defaut qu'aucune ne voit : la paraphrase par synonymes. « Dieu satisfait
# celui qui a soif » devant « il a satisfait l'ame alteree » (Psaumes 107:9,
# publie) ne marque que 20 % de recopie et passe tout.
#
# On ne peut pas mesurer un synonyme ; on peut en revanche obliger le modele a
# nommer, dans une seconde ligne, ce que sa phrase APPREND au lecteur. Une
# paraphrase n'a rien a mettre dans cette ligne — ou elle y remet l'accroche,
# ce qui se mesure. La ligne n'est jamais publiee.
#
# Cout : zero appel de plus. Le prix d'une generation est dans le chapitre
# envoye en entree ; quarante tokens de sortie de plus ne se sentent pas.
_RX_ACCROCHE = re.compile(r"^\s*ACCROCHE\s*:\s*(.+?)\s*$", re.I | re.M)
_RX_APPORT = re.compile(r"^\s*APPORT\s*:\s*(.+?)\s*$", re.I | re.M)

# L'aveu : le modele ecrit lui-meme qu'il n'apporte rien.
_APPORT_AVEU = re.compile(
    r"(reformul|\bredit\b|\bredis\b|r[ée]p[eè]te|la m[eê]me chose"
    r"|rien de plus|rien de nouveau|rien a ajouter|aucun apport"
    r"|paraphras|\br[ée]sume\b)", re.I)

# 0,50 et 0,60 : deux seuils volontairement larges. Un refus ne coute plus une
# publication — il declenche la seconde tentative — mais il ne faut pas
# refuser une ligne APPORT honnete qui partage forcement quelques mots avec
# l'accroche qu'elle explique.
APPORT_RECOPIE_HOOK = 0.50
APPORT_RECOPIE_VERSET = 0.60


def _nettoyer_ligne(s):
    return s.strip().strip('"').strip("«»").strip()


def decouper_reponse(brut):
    """Separe « ACCROCHE : ... » et « APPORT : ... ». Si le modele a repondu
    une seule ligne — cela arrive —, cette ligne est prise pour l'accroche et
    l'apport revient vide, ce qui declenche une seconde tentative."""
    a = _RX_ACCROCHE.search(brut)
    p = _RX_APPORT.search(brut)
    if a:
        hook = a.group(1)
    else:
        lignes = [l for l in (x.strip() for x in brut.splitlines()) if l]
        hook = lignes[0] if lignes else ""
        if hook.upper().startswith("APPORT"):
            hook = ""
    return _nettoyer_ligne(hook), _nettoyer_ligne(p.group(1) if p else "")


def verifier_apport(hook, apport, verse_text):
    """Retourne None si la ligne APPORT tient, sinon le motif du refus."""
    if not apport or len(_mots_de_contenu(apport)) < 3:
        return ("tu n'as rien mis dans la ligne APPORT : ton accroche "
                "n'apprend donc rien que le verset ne dise deja")
    if _APPORT_AVEU.search(apport):
        return ("ta ligne APPORT reconnait elle-meme que l'accroche redit le "
                "verset")
    if taux_de_recopie(apport, hook) >= APPORT_RECOPIE_HOOK:
        return ("ta ligne APPORT ne fait que recopier l'accroche : nomme la "
                "SOURCE de ce que tu apportes, pas ta propre phrase")
    if taux_de_recopie(apport, verse_text) >= APPORT_RECOPIE_VERSET:
        return ("ce que tu presentes comme un apport sort du verset lui-meme : "
                "le lecteur l'a deja sous les yeux")
    return None


# Dixieme defense : le contexte pris APRES le verset.
#
# Constate le 11 septembre sur Genese 2:18 : « L'homme a nomme tous les animaux,
# mais aucun ne lui convint comme compagne. » Dans le chapitre, Dieu dit qu'il
# n'est pas bon que l'homme soit seul au v.18 ; il forme les animaux au v.19 et
# l'homme les nomme au v.20. L'accroche a donc presente la SUITE comme si elle
# precedait — et a fabrique une cause que le texte n'etablit pas : comme si Dieu
# avait decide a cause de l'echec de la recherche.
#
# Le chapitre est fourni NUMEROTE. On peut donc verifier mecaniquement une
# partie du cas : si la ligne APPORT cite un numero de verset superieur a celui
# qu'on annonce, ce n'est pas du contexte, c'est la suite. Les renvois a un
# autre livre ou chapitre (« Romains 1:1 ») sont retires avant l'examen.
# « les versets 3 et 4 », « versets 19-20 », « versets 2, 5 » : on capture
# la suite entiere, pas seulement le premier nombre.
_RX_VERSET_CITE = re.compile(
    r"\bversets?\s+(\d+(?:\s*(?:,|et|a|\u00e0|-|\u2013)\s*\d+)*)"
    r"|(?<![\w:])v\.?\s*(\d+)\b", re.I)
_RX_RENVOI = re.compile(r"\b[1-3]?\s?[A-Z\u00c9\u00c8\u00c0][\w\u2019'-]+\s+\d+:\d+(?:-\d+)?")


def versets_posterieurs(apport, ref):
    """Numeros de versets cites dans la ligne APPORT qui viennent APRES le
    passage annonce. Sur une plage (« Psaumes 1:1-3 »), la borne est la fin."""
    m = re.match(r"^.+?\s+\d+:(\d+)(?:-(\d+))?", (ref or "").strip())
    if not m or not apport:
        return []
    cible = int(m.group(2) or m.group(1))
    nettoye = _RX_RENVOI.sub(" ", apport)
    trouves = set()
    for suite, seul in _RX_VERSET_CITE.findall(nettoye):
        trouves.update(int(n) for n in re.findall(r"\d+", suite or seul))
    return sorted(n for n in trouves if n > cible)


def _verifier_hook(hook, verse_text, contexte="", apport=None, ref=""):
    """Passe l'accroche aux sept filtres. Retourne None si elle passe, sinon
    le motif du refus — redige en francais, parce qu'il est renvoye tel quel
    au modele pour sa seconde tentative."""
    if not hook or len(hook) > 120 or len(hook.split()) > 18:
        return "phrase vide ou trop longue : 14 mots maximum"
    if _HOOK_INTERDIT.search(hook):
        return "formule interdite : promesse, superlatif, statistique ou flatterie"
    if _HOOK_HESITE.search(hook):
        return ("contexte incertain : tu hesites entre deux circonstances, ou "
                "tu emploies un adverbe de doute")
    if _HOOK_TRADITION.search(hook):
        return ("cadre de tradition : tu presentes l'Ecriture comme un recit "
                "transmis, compile ou attribue")
    if _HOOK_DUREE.search(hook):
        return "duree inventee : le passage ne donne aucune duree"
    if _HOOK_TITRE.search(hook):
        return ("designation par la fonction (« l'apotre », « le psalmiste », "
                "« l'auteur ») alors que le chapitre ne nomme personne")
    if apport is not None:
        motif = verifier_apport(hook, apport, verse_text)
        if motif:
            return motif
        apres = versets_posterieurs(apport, ref)
        if apres:
            nums = ", ".join(str(n) for n in apres)
            return (f"tu donnes comme contexte le verset {nums}, qui vient "
                    f"APRES celui que tu annonces : ce n'est pas son contexte, "
                    f"c'est sa suite")
    absentes = personnes_hors_chapitre(hook, contexte, ref)
    if absentes:
        noms = ", ".join(f"« {n} »" for n in absentes)
        return (f"tu nommes {noms}, or ce mot ne figure nulle part dans le "
                f"chapitre donne ci-dessus : ce n'est pas du contexte, c'est "
                f"un souvenir")
    taux = taux_de_recopie(hook, verse_text)
    if taux >= HOOK_RECOPIE_MAX:
        return (f"tu recopies le verset : {taux:.0%} de tes mots en viennent, "
                f"or le lecteur le lit deux lignes plus bas")
    return None


def generate_hook_ai(verse_text, ref, cat_name):
    """Premiere ligne generee. Retourne None en cas d'echec — ne leve JAMAIS :
    un souci d'API ne doit pas bloquer une publication."""
    if not ANTHROPIC_API_KEY:
        return None
    try:
        contexte = contexte_du_chapitre(ref)
        prompt = (
            "Tu ecris UNE seule phrase d'accroche en francais, placee juste avant "
            "un verset biblique, pour un post Instagram/Facebook/Threads de "
            "LaBible.app (Bible Louis Segond 1910, gratuite).\n\n"
            "CADRE. Tu ecris pour un lectorat evangelique francophone. L'Ecriture "
            "est la Parole de Dieu : on la donne a lire, on ne discute pas son "
            "origine. N'applique aucune grille exterieure au texte — historico-"
            "critique, politique, sociologique, ideologique. Chaque affirmation "
            "repose sur ce que le passage DIT, ou sur ce qu'une autre page de "
            "l'Ecriture dit clairement de lui. Rien d'autre.\n\n"
            + (f"LE CHAPITRE, pour que tu n'aies rien a deviner. C'est la SEULE "
               f"source de contexte autorisee : si un fait n'y est pas, il "
               f"n'existe pas pour cette accroche.\n\n{contexte}\n\n"
               if contexte else "")
            + f"LE VERSET A ANNONCER ({ref}) : « {verse_text} »\n\n"
            "But : donner envie de lire le verset en eclairant SON CONTEXTE reel "
            "— a qui il s'adresse, dans quelle situation, a quelle distance de son "
            "accomplissement.\n\n"
            "Regles strictes :\n"
            "- NE REFORMULE PAS LE VERSET. Le lecteur le lit juste en dessous. "
            "Redire son contenu avec d'autres mots ne lui apprend rien et gache "
            "la seule ligne visible avant « ... plus ». Devant « il a satisfait "
            "l'ame alteree », ecrire « Dieu satisfait celui qui a soif » est un "
            "echec, meme si c'est vrai. Un synonyme reste une reformulation : "
            "devant « Il ne craint point les mauvaises nouvelles ; son coeur est "
            "ferme », ecrire « Le juste ne s'effondre pas devant l'adversite : "
            "son coeur tient ferme en Dieu » ne fait que traduire mot a mot. "
            "Avant d'ecrire, demande-toi ce que ta phrase AJOUTE.\n"
            "- L'accroche apporte ce que le verset SEUL ne donne pas : qui parle, "
            "a qui, ce qui precede dans le chapitre, ou ce qu'une autre page de "
            "l'Ecriture affirme clairement de ce passage.\n"
            "- VISE LE CENTRE DU PASSAGE, PAS SA PREMIERE CLAUSE. Beaucoup de "
            "textes commencent par ce qu'il ne faut PAS faire, puis basculent "
            "sur « Mais » : le sujet est apres le « Mais ». Le Psaume 1 n'a pas "
            "pour sujet le conseil des mechants ; il a pour sujet le plaisir "
            "pris a la loi de l'Eternel, meditee jour et nuit. Prendre la partie "
            "negative pour le sujet, c'est inverser le passage.\n"
            "- Ne relie pas deux elements du texte par un lien de cause que le "
            "texte n'etablit pas. Dans le Psaume 1, l'arbre plante pres de l'eau "
            "ne decoule pas du refus des mechants, mais de la loi meditee.\n"
            "- L'ORDRE DU CHAPITRE EST DONNE : RESPECTE-LE. Les versets sont "
            "numerotes au-dessus. Si le fait que tu veux donner comme contexte "
            "porte un numero SUPERIEUR a celui du verset annonce, ce n'est pas "
            "son contexte : c'est sa suite, et t'en servir inverse le "
            "chapitre. Dans Genese 2, Dieu dit qu'il n'est pas bon que l'homme "
            "soit seul au verset 18 ; il forme les animaux au 19, et l'homme "
            "les nomme au 20. Ecrire que l'homme avait deja nomme les animaux "
            "renverse l'ordre et fabrique une cause que le texte ne donne pas : "
            "la decision de Dieu PRECEDE la recherche, elle n'en decoule pas.\n"
            "- Vouvoiement. Ton sobre et serieux. La foi est une certitude, pas "
            "une emotion.\n"
            "- INTERDIT d'inventer une date, un auteur, un lieu ou une "
            "circonstance. N'utilise qu'un contexte certain et largement atteste.\n"
            "- N'invente aucune circonstance de lieu ni de mouvement que le "
            "chapitre ne donne pas : pas de « en descendant de », « en sortant "
            "de », « sur le chemin de », « au bord du lac » si le texte ne le "
            "dit pas. Et verifie QUI accomplit l'action avant de l'ecrire : "
            "confondre le sujet d'un verbe est une erreur de fait.\n"
            "- AUCUNE DUREE. Jamais « depuis des annees », « depuis "
            "longtemps », « de longue date ». Ces formules sonnent informees et "
            "ne reposent sur rien. N'ecris une duree que si le passage la "
            "donne lui-meme.\n"
            "- LES DESTINATAIRES : ce que la lettre dit d'eux, rien de plus. "
            "Romains s'adresse a UNE eglise, celle de Rome (Romains 1:7), que "
            "Paul n'avait jamais visitee (Romains 1:13). Ecrire « des eglises » "
            "au pluriel, ou leur preter une histoire, est une erreur de fait. "
            "Si tu n'es pas certain du destinataire, ne le mentionne pas.\n"
            "- NE NOMME LE PUBLIC QUE SI LE TEXTE LE NOMME SIMPLEMENT (Paul, "
            "la foule, ses disciples). Quand le chapitre le designe par une "
            "formule composee — Luc 24:33 dit « les onze, et ceux qui etaient "
            "avec eux » — NE LE MENTIONNE PAS DU TOUT. Le remplacer par une "
            "categorie connue (« les apotres ») est une erreur de fait ; le "
            "recopier tel quel alourdit la phrase au point qu'elle ne donne "
            "plus envie de lire. Dans ce cas, parle de ce que le passage "
            "AFFIRME : il y a toujours mieux a dire que l'auditoire.\n"
            "- Beaucoup de passages ne donnent NI auteur NI situation : la "
            "plupart des Psaumes, les Proverbes, l'Ecclesiaste. Dans ce cas, "
            "n'en invente pas — et ne te rabats PAS sur le genre du texte. "
            "« Une priere ecrite pour etre chantee » ne dit rien de CE verset : "
            "la meme phrase servirait pour cent cinquante psaumes. Parle de ce "
            "que le passage affirme, sans recopier ses mots.\n"
            "- TEST AVANT DE REPONDRE : ta phrase servirait-elle telle quelle "
            "devant un autre passage ? Si oui, elle ne dit rien de celui-ci. "
            "Recommence.\n"
            "- Si tu hesites entre deux contextes, c'est que tu n'en connais "
            "aucun : n'ecris ni l'un ni l'autre. Jamais de « dans l'exil ou "
            "l'epreuve », jamais de « peut-etre », jamais de « sans doute ».\n"
            "- Phrase declarative au present. Le verset AFFIRME, il ne demande "
            "pas : n'ecris pas « demande a Dieu » quand le texte declare.\n"
            "- NE NOMME JAMAIS UN AUTEUR QUE LE LIVRE NE NOMME PAS. La Genese, "
            "Josue, les Juges, Hebreux et la plupart des Psaumes sont anonymes : "
            "n'ecris pas « Moise rapporte », « Salomon enseigne », « l'auteur de "
            "l'epitre ». Nomme un auteur seulement quand le texte lui-meme le "
            "designe (Paul, Pierre, Jean, Esaie, David quand le titre le porte).\n"
            "- NE DESIGNE PERSONNE PAR SA FONCTION. « L'Apotre », « le "
            "psalmiste », « le prophete », « l'auteur » sont des etiquettes "
            "de catechisme, pas les mots du texte. Le chapitre que tu as sous "
            "les yeux est TOUT ce que tu sais : Romains 8 ne prononce pas le "
            "nom de Paul, donc cette accroche-la ne parle ni de Paul ni de "
            "« l'Apotre ». Nomme quelqu'un seulement si CE chapitre le nomme ; "
            "sinon, ecris ce que le passage AFFIRME, sans sujet humain.\n"
            "- L'ACCOMPLISSEMENT EN CHRIST N'EST PAS UN CONTEXTE INVENTE, et "
            "les deux regles ci-dessus ne l'interdisent pas. Quand une page du "
            "Nouveau Testament cite ce passage et le rapporte a Jesus, dis-le. "
            "Esaie 53 n'annonce pas « un serviteur souffrant » anonyme : c'est "
            "le Christ, et Philippe, partant de ce chapitre, « lui annonca la "
            "bonne nouvelle de Jesus » (Actes 8:35). L'agneau du verset 7 est "
            "« l'Agneau de Dieu, qui ote le peche du monde » (Jean 1:29). De "
            "meme Esaie 7:14 (Matthieu 1:23), Michee 5:1 (Matthieu 2:6), "
            "Zacharie 9:9 (Matthieu 21:5), Psaume 22 (Matthieu 27:46). Decrire "
            "ces passages sans nommer celui qu'ils annoncent est une faute "
            "plus grave qu'une imprecision : c'est taire leur sujet. Ne le fais "
            "que si tu es certain que le Nouveau Testament etablit ce lien.\n"
            "- L'Ecriture n'est pas presentee comme un recit transmis. Jamais de "
            "« tradition », « transmis », « attribue a », « redacteur », "
            "« compile », « legende », « mythe ». Le texte est la Parole, pas un "
            "document dont on discute l'origine.\n"
            "- Aucune promesse (« va changer votre vie »), aucun superlatif, "
            "aucune statistique, aucune flatterie.\n"
            "- Ne cite pas le verset : il est affiche juste en dessous.\n"
            "- Une phrase, 14 mots maximum. Pas d'emoji, pas de hashtag.\n"
            "\n"
            "FORMAT DE REPONSE — exactement deux lignes, rien avant, rien "
            "apres :\n"
            "ACCROCHE : <la phrase, sans guillemets>\n"
            "APPORT : <ce que cette phrase APPREND au lecteur et que le "
            "verset ne dit pas lui-meme>\n\n"
            "La ligne APPORT n'est pas publiee : elle sert a verifier ton "
            "travail. Si tu ne trouves rien a y ecrire, c'est que ton "
            "accroche redit le verset — recommence avant de repondre. Ne "
            "recopie pas l'accroche dans l'APPORT : nomme la SOURCE de ce "
            "que tu apportes (le verset qui precede, ce que le chapitre "
            "etablit, a qui la parole est adressee)."
        )
        # Deux tentatives au plus. Jusqu'au 10 septembre, un seul filtre qui
        # se declenchait envoyait la publication au repli fixe — une phrase
        # vraie de la CATEGORIE, donc muette sur le verset du jour. Renvoyer
        # au modele sa phrase refusee et le motif coute un appel de plus sur
        # les seules generations fautives, et rend le repli exceptionnel.
        refuse, motif = "", None
        for tentative in (1, 2):
            corps = prompt if motif is None else (
                prompt
                + f"\n\nTA PHRASE PRECEDENTE A ETE REFUSEE : « {refuse} »\n"
                + f"MOTIF DU REFUS : {motif}.\n"
                + "Ecris une AUTRE phrase, qui ne repete pas ce defaut et qui "
                + "ne soit pas une simple variante de la precedente. Ne "
                + "commente pas ce refus : reponds dans le meme format, les "
                + "deux lignes ACCROCHE puis APPORT, et rien d'autre."
            )
            r = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": ANTHROPIC_API_KEY,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": ANTHROPIC_MODEL,
                    "max_tokens": 200,
                    "messages": [{"role": "user", "content": corps}],
                },
                timeout=10,
            )
            if r.status_code != 200:
                print(f"⚠️  Accroche IA ({r.status_code}) : {r.text[:150]}")
                return None
            data = r.json()
            brut = "".join(
                b.get("text", "") for b in data.get("content", [])
                if b.get("type") == "text"
            ).strip()
            hook, apport = decouper_reponse(brut)
            # A la seconde tentative on n'exige plus le format : si la phrase
            # passe les huit autres defenses, une ligne APPORT manquante ne
            # doit pas nous faire perdre une bonne accroche au profit du repli.
            motif = _verifier_hook(
                hook, verse_text, contexte,
                apport if tentative == 1 else (apport or None), ref)
            if motif is None:
                if tentative == 2:
                    print("✅ Accroche IA obtenue a la seconde tentative.")
                return hook
            refuse = hook
            print(f"⚠️  Accroche IA rejetee ({tentative}/2 — {motif}) : "
                  f"{hook[:70]!r}")
        return None
    except Exception as e:
        print(f"⚠️  Accroche IA indisponible : {str(e)[:150]}")
        return None


# ===========================================================================
# ACCROCHE — RETIREE DES PUBLICATIONS LE 11 SEPTEMBRE 2026
#
# Plus aucun chemin de publication n'appelle hook_for(). Les legendes sont
# revenues a leur forme du 5 septembre, anterieure a l'accroche : la premiere
# ligne est le verset (Instagram, Pinterest, YouTube) ou sa reference
# (Facebook, Threads, Telegram). Aucun appel a l'API Anthropic n'a plus lieu
# depuis bot.py.
#
# POURQUOI. L'accroche etait le SEUL texte du systeme que personne n'avait relu
# avant publication. Neuf defauts distincts ont ete trouves entre le 7 et le 11
# septembre — tous de la meme facon : BC lisant le canal, une publication a la
# fois. Le dispositif qui les arrete existe et reste entier ci-dessous (dix
# defenses, vingt-trois regles), mais c'est toujours une personne qui decouvre
# le dixieme defaut. Par le §10 du cahier des charges, le temps est la
# ressource rare : ce cout-la pesait plus que la ligne de contexte gagnee.
#
# RIEN N'A ETE SUPPRIME. generate_hook_ai, les dix filtres, le repli fixe et
# test_accroches.py sont intacts et coherents entre eux. Le banc d'essai
# fonctionne toujours : il peut servir a decider AVANT de remettre quoi que ce
# soit. Pour remettre l'accroche, il suffit de replacer l'appel a hook_for()
# aux cinq endroits d'ou il a ete retire — social_caption, telegram_caption,
# post_to_pinterest, et les deux descriptions YouTube.
# ===========================================================================
def hook_for(ref, verse_text, cat_name):
    """Accroche de la publication — PLUS APPELEE, voir la note ci-dessus.

    IA si activee, sinon repli fixe.
    Mise en cache : une seule accroche (et un seul appel) par verset."""
    cle = (ref, cat_name)
    if cle in _HOOK_CACHE:
        return _HOOK_CACHE[cle]
    hook = None
    if USE_AI_HOOK and verse_text:
        hook = generate_hook_ai(verse_text, ref, cat_name)
        if hook:
            print(f"✍️  Accroche IA : {hook}")
    if not hook:
        pool = HOOK_FALLBACK.get(cat_name, HOOK_FALLBACK_DEFAULT)
        hook = _rotate(pool, f"{ref}|{cat_name}")
    _HOOK_CACHE[cle] = hook
    return hook


def cta_for(cat_name, verse_text=None, ref=None):
    """
    Phrase de fond de la cloture, par ordre de priorite :
    1. Palavras-chave — se o texto do verset bater com um grupo temático,
       usa uma frase ao calhas de entre 3-4 variantes desse grupo.
    2. CTA fixo da categoria.
    3. Frase genérica, último recurso.

    L'IA n'intervient PAS ici : la cloture est volontairement fixe et ecrite a
    la main. Ce qui est genere, c'est l'accroche (voir hook_for).
    """
    if verse_text:
        kw_cta = pick_cta_by_keywords(verse_text)
        if kw_cta:
            return kw_cta

    base = CTA_BY_CATEGORY.get(cat_name, CTA_DEFAULT)
    if isinstance(base, (list, tuple)):
        # Rotation stable : meme reference -> meme phrase (logs reproductibles),
        # mais elle change d'une publication a l'autre. Jamais de random.
        base = _rotate(base, f"{ref}|{cat_name}")
    return base


# ---------------------------------------------------
# CLOTURE DES LEGENDES
# ---------------------------------------------------
# Toutes les variantes de CTA_BY_CATEGORY / THEMED_CTA se terminaient par
# « Partagez ... 🙏 ». La variation n'existait donc qu'a moitie : la phrase de
# fond changeait, mais le lecteur voyait la meme injonction a chaque
# publication. On garde la phrase de fond et on fait tourner la cloture a part.
_SHARE_CLAUSE = re.compile(r"\s*Partage[^.]*$")

# Clotures reseaux (Facebook, Instagram, Threads).
SOCIAL_CLOSERS = [
    "Partagez-le avec celui qui en a besoin.",
    "Transmettez cette parole autour de vous.",
    "Gardez ce verset avec vous.",
    "Offrez cette parole à quelqu'un.",
    "Prenez un instant pour le relire.",
]
# « Le chapitre entier vous attend sur LaBible.app. » a ete retire du pool :
# le carton de cloture du reel dit deja cela, dans le meme message.

# Clotures Telegram. Sur Telegram, le geste qui porte le nom de la chaine est
# le TRANSFERT, pas la copie : le vocabulaire suit.
TG_CLOSERS = [
    "Transférez ce verset à quelqu'un qui en a besoin.",
    "Transmettez cette parole à un proche.",
    "Gardez ce verset avec vous.",
    "Prenez un instant pour le relire.",
]
# Idem : « Le chapitre entier est a un clic. » faisait doublon avec le carton.


def _strip_share_clause(line: str) -> str:
    """« Il console ceux qui pleurent. Partagez ce reconfort 🙏 »
    -> « Il console ceux qui pleurent. »"""
    return _SHARE_CLAUSE.sub("", (line or "").strip()).strip()


def _rotate(pool, seed_text: str):
    """Rotation stable : la meme reference le meme jour donne toujours la meme
    cloture (logs reproductibles), mais elle change d'une publication a
    l'autre. Pas de random : une reprise de run ne changerait pas le texte."""
    h = int(hashlib.md5(seed_text.encode("utf-8")).hexdigest(), 16)
    return pool[h % len(pool)]


def closing_line(cat_name, text, ref, pool):
    """Phrase de fond (variable par theme) + cloture (variable par publication).

    Si la cloture tiree reprend le verbe qui ouvre la phrase de fond
    (« Gardez esperance... Gardez ce verset... »), on passe a la suivante du
    pool. Les mots de 3 lettres ou moins (« Le », « Un »...) sont exemptes,
    sinon un article en tete ecarterait la cloture a chaque fois."""
    base = _strip_share_clause(cta_for(cat_name, text, ref))
    graine = f"{ref}|{datetime.date.today().isoformat()}|{cat_name}"
    depart = int(hashlib.md5(graine.encode("utf-8")).hexdigest(), 16) % len(pool)
    if not base:
        return pool[depart]
    bas = base.lower()
    for k in range(len(pool)):
        cand = pool[(depart + k) % len(pool)]
        tete = cand.split()[0].lower().strip(",.;:")
        if len(tete) <= 3 or tete not in bas:
            return f"{base} {cand}"
    return f"{base} {pool[depart]}"


def social_caption(ref, text, cat, cat_name, chapter_url=None, reseau="fb"):
    """Legende unique pour Facebook, Instagram et Threads.

    Le meme texte etait recopie a six endroits ; une correction devait donc
    etre faite six fois. Ici, une seule.
    reseau : "fb" (hashtags Facebook), "ig" (Instagram, lien en bio),
             "threads" (hashtags courts + lien)."""
    fin = closing_line(cat_name, text, ref, SOCIAL_CLOSERS)
    if reseau == "ig":
        return (f"« {text} »\n— {cat['emoji']} {ref}\n\n"
                f"📖 Bible complète et gratuite — lien en bio\n\n"
                f"{fin}\n\n{build_hashtags_ig(cat_name)}")
    tags = build_hashtags_fb(cat_name) if reseau == "fb" else build_hashtags_ig(cat_name)
    legende = (f"{cat['emoji']} {ref}\n\n« {text} »\n\n"
               f"📖 Lisez le chapitre complet gratuitement → {chapter_url}\n\n"
               f"{fin}\n\n{tags}")
    if reseau == "threads":
        legende = _limite_threads(legende, cat, ref, text, chapter_url, fin, tags)
    return legende


# Threads refuse un texte de plus de 500 caracteres (HTTP 500, « Param text
# must be at most 500 characters long », meditation thematique du 15 nov.
# 2026, premier verset long). On retire d'abord les hashtags, puis la phrase
# de cloture ; le verset n'est coupe qu'en dernier recours, a un mot, avec « … ».
THREADS_MAX = 490


def _limite_threads(legende, cat, ref, text, chapter_url, fin, tags):
    if len(legende) <= THREADS_MAX:
        return legende
    tete = f"{cat['emoji']} {ref}\n\n« "
    pied = f" »\n\n📖 Lisez le chapitre complet gratuitement → {chapter_url}"
    for suite in (f"\n\n{fin}", ""):
        legende = f"{tete}{text}{pied}{suite}"
        if len(legende) <= THREADS_MAX:
            return legende
    place = THREADS_MAX - len(tete) - len(pied) - 1
    coupe = text[:place].rsplit(" ", 1)[0].rstrip(" ,;:")
    return f"{tete}{coupe}…{pied}"


def telegram_caption(ref, text, cat, cat_name, chapter_url):
    """Legende du canal.

    Pas de hashtags : sur Telegram une hashtag ne cherche que dans la
    conversation courante, elle n'apporte aucune decouverte.

    Pas d'accroche non plus : voir la note au-dessus de hook_for()."""
    fin = closing_line(cat_name, text, ref, TG_CLOSERS)
    # Les hashtags ne servent a rien SUR Telegram — mais la legende du canal est
    # recopiee a la main vers TikTok, ou elles comptent. Elles restent donc en
    # fin de message, apres le lien, hors du chemin de lecture.
    return (f"{cat['emoji']} <b>{ref}</b>\n\n« {text} »\n\n"
            f"{fin}\n📖 {chapter_url}\n\n"
            f"#LaBibleApp #LSG1910 #VersetDuJour {cat['tag']}")


# ---------------------------------------------------
# ROTATION PAR HEURE UTC — alignée avec publish.yml
# 05h UTC → 07h France — image → psaume  (Matin)
# 06h UTC → 08h France — reel  → promise
# 11h UTC → 13h France — image → proverbe
# 13h UTC → 15h France — reel  → jesus
# 17h UTC → 19h France — image → prophetie
# 19h UTC → 21h France — reel  → psaume  (Soir)
# ---------------------------------------------------
HOUR_SCHEDULE = {
    5:  "psaume",
    6:  "promise",
    7:  "promise",
    11: "proverbe",
    12: "proverbe",
    13: "jesus",
    14: "jesus",
    17: "prophetie",
    18: "prophetie",
    19: "psaume",
    20: "psaume",
}

# Fallback par heure approximative — évite la répétition du même thème
HOUR_FALLBACK = {
    0:  "promise",
    1:  "psaume",
    2:  "proverbe",
    3:  "jesus",
    4:  "prophetie",
    5:  "psaume",
    6:  "promise",
    7:  "proverbe",
    8:  "jesus",
    9:  "prophetie",
    10: "promise",
    11: "proverbe",
    12: "jesus",
    13: "jesus",
    14: "prophetie",
    15: "promise",
    16: "proverbe",
    17: "prophetie",
    18: "promise",
    19: "psaume",
    20: "proverbe",
    21: "jesus",
    22: "promise",
    23: "psaume",
}


def category_label(cat_name, hour_utc=None):
    """Libelle lisible d'une categorie — titre YouTube et vignette."""
    if cat_name == "psaume":
        return "Psaume du Matin" if hour_utc == 5 else "Psaume du Soir"
    return {
        "promise":    "Promesses",
        "jesus":      "Paroles de Jésus",
        "proverbe":   "Sagesse Biblique",
        "prophetie":  "Prophéties Bibliques",
        "protection": "Protection Divine",
    }.get(cat_name, "Verset Biblique")


_PHRASES_TITRE = {}


def _passage_exact(texte, brut):
    """Retrouve `brut` dans `texte` en ignorant la ponctuation, les apostrophes
    et les espaces (l'IA les laisse parfois tomber), puis renvoie le passage TEL
    QU'IL EST ECRIT dans le verset, ponctuation comprise. None si absent."""
    import unicodedata
    def cle(c):
        c = unicodedata.normalize("NFC", c).lower()
        return c if c.isalnum() else ""
    lettres, pos = [], []
    for i, c in enumerate(texte):
        k = cle(c)
        if k:
            lettres.append(k)
            pos.append(i)
    cible = "".join(cle(c) for c in brut)
    j = "".join(lettres).find(cible) if cible else -1
    if j < 0:
        return None
    debut, fin = pos[j], pos[j + len(cible) - 1] + 1
    return texte[debut:fin].strip()


def phrase_titre(texte):
    """Titres des Shorts (BC, 30 nov. 2026 : plus d'attrait « sans sortir de
    l'Esprit ») : la Parole elle-meme sert d'accroche. L'IA CHOISIT un passage du
    verset, elle n'ecrit rien : le passage n'est garde que s'il se trouve tel quel
    dans le verset. Sinon None, et le titre reste celui d'avant."""
    if not ANTHROPIC_API_KEY or not texte:
        return None
    if texte in _PHRASES_TITRE:
        return _PHRASES_TITRE[texte]
    phrase = None
    try:
        import requests
        consigne = (
            "Voici un verset de la Bible (Louis Segond 1910) :\n\n« " + texte + " »\n\n"
            "Choisis dans ce verset le passage de 4 a 10 mots qui porte son idee principale "
            "(si le verset tourne sur un « Mais », l'idee principale est apres le « Mais »). "
            "Le passage doit se comprendre seul et parler de Dieu, de sa parole ou de ce qu'il "
            "donne, de preference. Recopie-le EXACTEMENT, lettre pour lettre, sans rien changer, "
            "sans guillemets et sans ponctuation finale. Reponds uniquement par ce passage.")
        r = requests.post("https://api.anthropic.com/v1/messages",
                          headers={"x-api-key": ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01",
                                   "content-type": "application/json"},
                          json={"model": ANTHROPIC_MODEL, "max_tokens": 60,
                                "messages": [{"role": "user", "content": consigne}]}, timeout=10)
        if r.status_code == 200:
            brut = "".join(b.get("text", "") for b in r.json().get("content", [])
                           if b.get("type") == "text").strip().strip("«»\"' ").rstrip(".,;:")
            phrase = _passage_exact(texte, brut) if brut and 3 <= len(brut.split()) <= 12 else None
            if not phrase:
                print(f"⚠️  Phrase de titre refusee (pas dans le verset) : {brut[:80]}")
    except Exception as e:
        print(f"⚠️  Phrase de titre : {type(e).__name__} : {e}")
    _PHRASES_TITRE[texte] = phrase
    return phrase


def titre_avec_phrase(ref, texte, ancien):
    """« phrase » | ref | Bible LSG 1910, sinon l'ancien titre."""
    phrase = phrase_titre(texte)
    if phrase:
        titre = f"« {phrase} » | {ref} | Bible LSG 1910"
        if len(titre) <= 100:
            print(f"🏷️  Titre : {titre}")
            return titre
    return ancien


def build_yt_title(cat_name, cat, ref, hour_utc, text=None):
    label = category_label(cat_name, hour_utc)
    title = f"{ref} | {label} | Bible Louis Segond 1910"
    if text:
        title = titre_avec_phrase(ref, text, title)
    if len(title) > 100:
        title = title[:97] + "..."
    return title


def build_hashtags_ig(cat_name):
    specific = HASHTAGS_CAT_IG.get(cat_name, [])
    # 2026 : Meta recommande 3-5 hashtags precis (plus n'aide plus, et peut nuire).
    return " ".join((HASHTAGS_BASE_IG + specific)[:5])


def build_hashtags_fb(cat_name):
    specific = HASHTAGS_CAT_FB.get(cat_name, [])
    return " ".join((HASHTAGS_BASE_FB + specific)[:7])


def strip_rubric(text: str) -> str:
    """Retire les rubriques et superscriptions EN TETE de verset uniquement.

    ###################################################################
    #  A LIRE AVANT TOUTE MODIFICATION DE CETTE FONCTION              #
    ###################################################################

    NE JAMAIS elargir une alternative en motif ouvert du type
    `sur la[^.]*`, `sur les[^.]*`, `pour les...`, ni ajouter une passe
    par mots-cles appliquee au milieu du verset.

    Pourquoi : les vraies dedicaces musicales ("Sur alamoth",
    "Sur Biche de l'aurore") suivent TOUJOURS "Au chef des chantres."
    Elles n'ouvrent jamais un verset. En revanche, des versets
    ordinaires commencent par "Sur la/les" :

        Psaume 137:1  Sur les bords des fleuves de Babylone...
        Job 41:33     Sur la terre nul n'est son maitre...
        Ezechiel 48:2 Sur la limite de Dan...

    Un motif ouvert les ampute jusqu'au premier point. Une passe par
    mots-cles generiques fait pire : elle a supprime des phrases
    entieres au milieu des versets. Ces deux defauts ont coexiste
    jusqu'en aout 2026 et ont VIDE 24 versets et mutile 112 autres.
    Psaumes 46:10 ("...je domine sur les nations...") a ete publie
    sur toutes les plateformes sous la forme « -. ».

    Regle : chaque alternative doit etre ancree sur un terme de
    rubrique atteste. Apres toute modification, revalider sur les
    31 102 versets — attendu : 0 verset vide, 0 rubrique residuelle.
    """
    text = text.replace("\u00b6", "").strip()
    # Supprimer une chaine d'indications liminaires, segment par segment.
    # Chaque alternative est ancree sur un terme de rubrique reel : on ne
    # supprime jamais un debut de verset ordinaire ("Sur la terre...").
    lead_rubric = re.compile(
        r'^\s*(?:'
        r'au chef des chantres|pour le chef des chantres|'
        r'psaume de david|psaume d\u2019asaph|psaume d\'asaph|psaume des fils de kor\u00e9|'
        r'psaume[^.,]*|'
        # --- 14 septembre 2026 : \u00ab Cantique de David. \u00bb ----------------------
        # \u00ab cantique \u00bb exigeait un point ou une virgule IMMEDIATEMENT apres.
        # \u00ab Cantique de David. L'Eternel est mon berger... \u00bb ne matchait donc
        # rien, et Psaumes 23:1 \u2014 le verset le plus publie du projet \u2014 sortait
        # avec sa superscription dans l'image. 13 versets concernes sur 31 102,
        # dont 2 dans les viviers cures (Psaumes 23:1 et 92:1).
        #
        # Les superscriptions a VIRGULE INTERNE passent AVANT \u00ab cantique[^.,]* \u00bb
        # et \u00ab priere[^.,]* \u00bb, qui s'arretent a la premiere virgule et
        # laisseraient un fragment pendant (\u00ab l'Ezrachite. Je chanterai... \u00bb).
        # Elles sont enumerees en toutes lettres, comme l'exige la regle
        # ci-dessus : ce sont les seules attestees dans les 31 102 versets.
        r'cantique d[\u2019\']ethan, l[\u2019\']ezrachite|'
        r'cantique d[\u2019\']ez\u00e9chias, roi de juda, sur sa maladie et '
        r'sur son r\u00e9tablissement|'
        r'cantique des cantiques, de salomon|'
        r'pri\u00e8re d[\u2019\']un malheureux, lorsqu[\u2019\']il est abattu et '
        r'qu[\u2019\']il r\u00e9pand sa plainte devant l[\u2019\']eternel|'
        r'pri\u00e8re d[\u2019\']habakuk, le proph\u00e8te|'
        # \u00ab cantique des degres \u00bb est desormais couvert par \u00ab cantique[^.,]* \u00bb.
        # BORNE A LA VIRGULE, jamais au point : Psaumes 123:1 s'ecrit
        # \u00ab Cantique des degres, Je leve mes yeux vers toi... \u00bb \u2014 une borne au
        # point avalerait le verset entier.
        r'cantique[^.,]*|de david|d\u2019asaph|d\'asaph|'
        r'des fils de kor\u00e9|fils de kor\u00e9|'
        r'sur\s+(?:alamoth|la\s+gitthith|gitthith|schoschannim|mahalath|'
        r'muth-labben|nehiloth|neginoth|sheminith|l\u2019octave|l\'octave|'
        r'biche\b[^.,]*|la\s+biche\b[^.,]*|les\s+instruments[^.,]*|lis\b[^.,]*)|'
        r'a\s+jeduthun|d\u2019apr\u00e8s\s+jeduthun|d\'apr\u00e8s\s+jeduthun|jeduthun|'
        r'pri\u00e8re[^.,]*|maschil[^.,]*|michtam[^.,]*|hymne[^.,]*'
        r')\s*[.,]\s*',
        flags=re.IGNORECASE,
    )
    prev = None
    while prev != text:
        prev = text
        text = lead_rubric.sub('', text, count=1).strip()
    return text


def is_rubric(text: str) -> bool:
    """True si le verset ne contient qu'une rubrique / superscription
    (aucun contenu reel une fois le nettoyage applique). Ces versets sont
    ignores a la selection : ils n'ont pas de sens publies seuls."""
    if not text or not text.strip():
        return True
    core = strip_rubric(text)
    core = re.sub(r"[\s\-\u2014.,;:!?\u00ab\u00bb'\u2019]", "", core)
    return len(core) < 3


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("¶", "").strip()
    text = re.sub(r'\s*[-\u2014]?\s*Jeu d[\u2019\']instruments\.?', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\s*[-\u2014]?\s*Pause\.?', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\s*Sélah\.?', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\s*Selah\.?', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\s+', ' ', text).strip()
    # Typographie française : espace insécable normale avant « : »,
    # espace fine insécable avant « ; ! ? » (règle de l'Imprimerie nationale).
    text = re.sub(r'\s*:', '\u00a0:', text)
    text = re.sub(r'\s*([;!?])', '\u202f\\1', text)
    text = text.replace("'", "\u2019").replace("'", "\u2019")
    text = text.replace("Eternel", "Éternel")
    # œ (oeu -> œu): cœur, sœur, œuvre, œuf, bœuf, vœu, nœud, mœurs, chœur, manœuvre, rancœur…
    text = re.sub(r'[Oo][Ee]([Uu])', lambda m: ('Œ' if m.group(0)[0].isupper() else 'œ') + m.group(1), text)
    text = re.sub(r'\s*[-\u2014]\s*$', '', text).strip()
    text = text.rstrip(';').rstrip(':').rstrip(',').strip()
    text = re.sub(r'\s*[-\u2014]\s*$', '', text).strip()
    if not text.endswith(('.', '!', '?')):
        text += '.'
    return text


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


_bible_index = None

def get_bible_index():
    global _bible_index
    if _bible_index is None:
        data = load_json(BIBLE_FILE)
        _bible_index = {}
        for v in data["verses"]:
            bn, ch, vs = v["book_name"], str(v["chapter"]), str(v["verse"])
            if bn not in _bible_index:
                _bible_index[bn] = {}
            if ch not in _bible_index[bn]:
                _bible_index[bn][ch] = {}
            _bible_index[bn][ch][vs] = v["text"]
    return _bible_index


# Correspondance graphie usuelle -> graphie du fichier source.
#
# ATTENTION : le fichier bible/lsg1910.json contient le nom TRONQUE
# "Cantique Des Cantiqu" (et non "Cantique des cantiques"). L'entree
# ci-dessous pointe donc vers la graphie reelle du fichier. Aucun
# fichier cure n'utilise ce livre aujourd'hui ; le jour ou un verset
# du Cantique y sera ajoute, verifier que load_verse() le trouve ET
# que parse_ref_to_chapter_url() produit bien
# https://labible.app/lsg/cantique-des-cantiques/<n> — le slug est
# derive du nom affiche, pas de celui du fichier source.
BOOK_NAME_MAP = {
    "Psaumes": "Psaume",
    "Cantique des Cantiques": "Cantique Des Cantiqu",
    "Cantique des cantiques": "Cantique Des Cantiqu",
    "1 Rois": "1 Rois", "2 Rois": "2 Rois",
    "1 Samuel": "1 Samuel", "2 Samuel": "2 Samuel",
    "1 Chroniques": "1 Chroniques", "2 Chroniques": "2 Chroniques",
}

def load_verse(book_name, chapter, verse):
    index = get_bible_index()
    real_name = BOOK_NAME_MAP.get(book_name, book_name)
    if real_name not in index:
        for key in index:
            if key.lower() == real_name.lower():
                real_name = key
                break
    return index[real_name][str(chapter)][str(verse)]


# ---------------------------------------------------
# TELEGRAM
# ---------------------------------------------------
def copie_legere(chemin):
    """Copie 720p de quelques Mo pour un Telegram lent ; l'original si ffmpeg echoue."""
    import subprocess
    sortie = os.path.join(__import__("tempfile").gettempdir(), "telegram_leger.mp4")
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", chemin,
                        "-vf", "scale='if(gt(iw,ih),-2,720)':'if(gt(iw,ih),720,-2)'",
                        "-c:v", "libx264", "-preset", "fast", "-crf", "27",
                        "-maxrate", "700k", "-bufsize", "1400k", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", sortie])
    if r.returncode != 0 or os.path.getsize(sortie) >= os.path.getsize(chemin):
        return chemin
    print(f"🪶 Copie legere : {os.path.getsize(chemin) / 1e6:.1f} Mo -> {os.path.getsize(sortie) / 1e6:.1f} Mo")
    return sortie


def telegram_envoi(methode, donnees, champ, chemin, jeton=None, essais=3):
    """Envoi d'un fichier par l'API des bots. L'ecriture trop lente (« write
    operation timed out », 25, 27 et 28 dec. 2026) est retentee : le fichier
    n'est pas arrive en entier, donc rien n'a ete publie. Une reponse perdue
    apres l'envoi complet n'est PAS retentee, pour ne jamais publier deux fois.
    Des le 2e essai, une video part en copie 720p legere (28 dec. 2026 : deux
    essais de 240 s avec le fichier entier n'ont pas suffi)."""
    for essai in range(1, essais + 1):
        try:
            with open(chemin, "rb") as f:
                return requests.post(f"https://api.telegram.org/bot{jeton or TOKEN}/{methode}",
                                     data=donnees, files={champ: f}, timeout=150 if essai == 1 else 240)
        except requests.RequestException as e:
            incomplet = ("write operation timed out" in str(e)
                         or isinstance(e, requests.exceptions.ConnectTimeout))
            if essai == essais or not incomplet:
                raise
            print(f"ℹ️  Telegram lent, nouvel essai dans 30 s ({essai}/{essais})")
            if champ == "video" and essai == 1:
                chemin = copie_legere(chemin)
            time.sleep(30)


def send_photo(path, caption, ref=None):
    """`ref` ('Jean 3:16') fait pointer le bouton sur ce passage precis."""
    if not should_post("telegram"):
        print("⏭️  Telegram skip (filtro)")
        return
    reply_markup = telegram_markup(ref)
    r = telegram_envoi("sendPhoto", {"chat_id": CHANNEL, "caption": caption, "parse_mode": "HTML",
                                     "disable_web_page_preview": True, "reply_markup": reply_markup},
                       "photo", path)
    r.raise_for_status()
    print("✅ Telegram publié")


def send_message(texte):
    """Message texte HTML sur le canal (video trop lourde pour l'API : le lien)."""
    if not should_post("telegram"):
        print("⏭️  Telegram skip (filtro)")
        return
    r = requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id": CHANNEL, "text": texte, "parse_mode": "HTML"}, timeout=60)
    r.raise_for_status()
    print("✅ Telegram message publié")


def send_video(path, caption, ref=None):
    """`ref` ('Jean 3:16') fait pointer le bouton sur ce passage precis."""
    if not should_post("telegram"):
        print("⏭️  Telegram skip (filtro)")
        return
    reply_markup = telegram_markup(ref)
    r = telegram_envoi("sendVideo", {"chat_id": CHANNEL, "caption": caption, "parse_mode": "HTML",
                                     "disable_web_page_preview": True, "reply_markup": reply_markup},
                       "video", path)
    r.raise_for_status()
    print("✅ Telegram vidéo publié")


# ---------------------------------------------------
# FACEBOOK
# ---------------------------------------------------

def post_to_facebook(image_path, ref, text, cat, cat_name, link_override=None):
    if not should_post("facebook"):
        print("⏭️  Facebook skip (filtro)")
        return
    if not FB_PAGE_TOKEN:
        signaler_echec("Facebook", "FB_PAGE_TOKEN vide ou absent")
        return
    chapter_url = link_override or parse_ref_to_chapter_url(ref)
    msg = social_caption(ref, text, cat, cat_name, chapter_url, "fb")
    with open(image_path, "rb") as f:
        r = requests.post(f"https://graph.facebook.com/v25.0/{FB_PAGE_ID}/photos",
            data={"message": __import__("youtube_garde").hashtags_reseau(msg, "fb"), "access_token": FB_PAGE_TOKEN}, files={"source": f}, timeout=60)
    if r.status_code == 200:
        print(f"\u2705 Facebook publi\u00e9 \u2014 {r.json().get('post_id') or r.json().get('id')}")
    else:
        signaler_echec("Facebook", f"HTTP {r.status_code} — {r.text[:200]}")


def post_lien_facebook(message, lien):
    """Publication Facebook avec un lien (video YouTube trop longue pour un Reel)."""
    if not should_post("facebook"):
        print("⏭️  Facebook skip (filtro)")
        return
    if not (FB_PAGE_ID and FB_PAGE_TOKEN):
        signaler_echec("Facebook lien", "FB_PAGE_TOKEN ou FB_PAGE_ID vide")
        return
    r = requests.post(f"https://graph.facebook.com/v25.0/{FB_PAGE_ID}/feed",
                      data={"message": __import__("youtube_garde").hashtags_reseau(message, "fb"), "link": lien, "access_token": FB_PAGE_TOKEN}, timeout=60)
    if r.status_code == 200:
        print(f"✅ Facebook (lien) — {r.json().get('id')}")
    else:
        signaler_echec("Facebook lien", f"HTTP {r.status_code} {r.text[:200]}")


def publier_reel_facebook(video_path, description, plateforme="Facebook reel",
                          page_id=None, token=None):
    """Publie une video verticale courte (3 a 90 s) en Reel sur la Page.

    API Reels de Meta, en trois temps : start, envoi sur rupload, finish.
    Elle demande pages_show_list, pages_read_engagement et pages_manage_posts,
    que le jeton de Page possede. L'ancien envoi sur /{page}/videos exige en
    plus publish_video, que l'app LaBibleAPP ne propose plus : le 1er novembre
    2026 il repondait « (#100) No permission to publish the video ».
    Renvoie l'id de la video, ou None apres avoir signale l'echec.
    """
    page_id = page_id or FB_PAGE_ID
    token = token or FB_PAGE_TOKEN
    base = f"https://graph.facebook.com/v25.0/{page_id}/video_reels"
    r = requests.post(base, data={"upload_phase": "start", "access_token": token}, timeout=60)
    if r.status_code != 200 or not r.json().get("video_id"):
        signaler_echec(plateforme, f"start — HTTP {r.status_code} — {r.text[:200]}")
        return None
    video_id = r.json()["video_id"]
    upload_url = r.json().get("upload_url") or f"https://rupload.facebook.com/video-upload/v25.0/{video_id}"
    with open(video_path, "rb") as f:
        r = requests.post(upload_url, data=f, timeout=300, headers={
            "Authorization": f"OAuth {token}",
            "offset": "0",
            "file_size": str(os.path.getsize(video_path)),
        })
    if r.status_code != 200 or not r.json().get("success"):
        signaler_echec(plateforme, f"envoi — HTTP {r.status_code} — {r.text[:200]}")
        return None
    r = requests.post(base, timeout=60, data={
        "access_token": token, "video_id": video_id, "upload_phase": "finish",
        "video_state": "PUBLISHED", "description": __import__("youtube_garde").hashtags_reseau(description, "fb"),
    })
    if r.status_code != 200 or not r.json().get("success"):
        signaler_echec(plateforme, f"finish — HTTP {r.status_code} — {r.text[:200]}")
        return None
    print(f"\u2705 {plateforme} publi\u00e9 \u2014 {video_id}")
    return video_id


def post_reel_to_facebook(video_path, ref, text, cat, cat_name, link_override=None):
    if not should_post("facebook"):
        print("⏭️  Facebook reel skip (filtro)")
        return
    if not FB_PAGE_TOKEN:
        signaler_echec("Facebook reel", "FB_PAGE_TOKEN vide ou absent")
        return
    chapter_url = link_override or parse_ref_to_chapter_url(ref)
    desc = social_caption(ref, text, cat, cat_name, chapter_url, "fb")
    publier_reel_facebook(video_path, desc, "Facebook reel")


# ---------------------------------------------------
# IMGBB / CLOUDINARY
# ---------------------------------------------------
def upload_to_imgbb(image_path):
    if not IMGBB_API_KEY:
        return None
    with open(image_path, "rb") as f:
        r = requests.post("https://api.imgbb.com/1/upload", params={"key": IMGBB_API_KEY}, files={"image": f}, timeout=60)
    if r.status_code == 200:
        url = r.json()["data"]["url"]
        print(f"✅ ImgBB : {url}")
        import time; time.sleep(5)
        return url
    signaler_echec("ImgBB", f"HTTP {r.status_code} — {r.text[:200]}")
    return None


def upload_to_cloudinary(image_path):
    if not CLOUDINARY_CLOUD_NAME or not CLOUDINARY_API_KEY or not CLOUDINARY_API_SECRET:
        return upload_to_imgbb(image_path)
    import hashlib, time as _time
    ts = str(int(_time.time()))
    sig = hashlib.sha1(f"timestamp={ts}{CLOUDINARY_API_SECRET.strip()}".encode()).hexdigest()
    with open(image_path, "rb") as f:
        r = requests.post(f"https://api.cloudinary.com/v1_1/{CLOUDINARY_CLOUD_NAME}/image/upload",
            data={"api_key": CLOUDINARY_API_KEY, "timestamp": ts, "signature": sig}, files={"file": f}, timeout=60)
    if r.status_code == 200:
        url = r.json()["secure_url"]
        print(f"✅ Cloudinary : {url}")
        _time.sleep(3)
        return url
    print(f"❌ Cloudinary ({r.status_code}): {r.text[:300]}")
    return upload_to_imgbb(image_path)


def heberger_image(image_path, plateforme):
    """URL publique d'une image, avec DEUX hebergeurs au lieu d'un.

    Pinterest etait la seule plateforme a dependre d'ImgBB SEUL. Une
    indisponibilite d'api.imgbb.com suffisait donc a faire rougir la run
    entiere : 9, 11 et 17 octobre 2026, toujours le meme ConnectTimeout.
    Les autres plateformes passaient deja par Cloudinary sans rien voir.

    On essaie Cloudinary d'abord — c'est lui qui sert deja Instagram,
    Threads et l'epingle du quiz, donc Pinterest accepte ses URL — et
    ImgBB en secours. N'echoue, et ne signale, que si les DEUX echouent.
    """
    for nom, fonction in (("Cloudinary", upload_to_cloudinary),
                          ("ImgBB", upload_to_imgbb)):
        try:
            url = fonction(image_path)
        except Exception as e:
            print(f"⚠️  {nom} indisponible : {type(e).__name__} : {e}")
            continue
        if url:
            return url
    signaler_echec(plateforme,
                   "hébergement de l'image échoué — Cloudinary ET ImgBB")
    return None


def upload_video_public(video_path):
    if not CLOUDINARY_CLOUD_NAME or not CLOUDINARY_API_KEY or not CLOUDINARY_API_SECRET:
        return None
    import hashlib, time as _time
    print("⏳ Upload vidéo Cloudinary...")
    ts = str(int(_time.time()))
    sig = hashlib.sha1(f"timestamp={ts}{CLOUDINARY_API_SECRET.strip()}".encode()).hexdigest()
    with open(video_path, "rb") as f:
        r = requests.post(f"https://api.cloudinary.com/v1_1/{CLOUDINARY_CLOUD_NAME}/video/upload",
            data={"api_key": CLOUDINARY_API_KEY, "timestamp": ts, "signature": sig, "resource_type": "video"},
            files={"file": f}, timeout=180)
    if r.status_code == 200:
        url = r.json()["secure_url"]
        print(f"✅ Cloudinary vidéo : {url}")
        _time.sleep(5)
        return url
    print(f"❌ Cloudinary vidéo ({r.status_code}): {r.text[:300]}")
    return None


# ---------------------------------------------------
# INSTAGRAM
# ---------------------------------------------------
def post_to_instagram(image_path, ref, text, cat, cat_name, link_override=None):
    if not should_post("instagram"):
        print("⏭️  Instagram skip (filtro)")
        return
    if not FB_PAGE_TOKEN:
        signaler_echec("Instagram", "FB_PAGE_TOKEN vide ou absent")
        return
    image_url = upload_to_cloudinary(image_path)
    if not image_url:
        signaler_echec("Instagram", "hébergement de l'image échoué")
        return
    if "cloudinary.com" in image_url:
        image_url = image_url.replace("/upload/", "/upload/f_jpg/")
    chapter_url = link_override or parse_ref_to_chapter_url(ref)
    caption = social_caption(ref, text, cat, cat_name, chapter_url, "ig")
    r = requests.post(f"https://graph.facebook.com/v25.0/{IG_ACCOUNT_ID}/media",
        data={"image_url": image_url, "caption": __import__("youtube_garde").hashtags_reseau(caption, "ig"), "access_token": FB_PAGE_TOKEN}, timeout=60)
    if r.status_code != 200:
        signaler_echec("Instagram", f"container — HTTP {r.status_code} — {r.text[:200]}")
        return
    container_id = r.json().get("id")
    print(f"✅ Container Instagram : {container_id}")
    import time
    pret = False
    for attempt in range(8):
        time.sleep(8)
        rs = requests.get(f"https://graph.facebook.com/v25.0/{container_id}",
            params={"fields": "status_code", "access_token": FB_PAGE_TOKEN}, timeout=30)
        status = rs.json().get("status_code", "")
        print(f"  ⏳ {status} (tentative {attempt+1})")
        if status == "FINISHED":
            pret = True
            break
        if status == "ERROR":
            signaler_echec("Instagram", "container en ERROR côté Meta")
            return
    if not pret:
        signaler_echec("Instagram", f"container jamais prêt (dernier statut : {status or 'inconnu'})")
        return
    r2 = requests.post(f"https://graph.facebook.com/v25.0/{IG_ACCOUNT_ID}/media_publish",
        data={"creation_id": container_id, "access_token": FB_PAGE_TOKEN}, timeout=60)
    if r2.status_code == 200:
        print(f"✅ Instagram publié — {r2.json().get('id')}")
    else:
        signaler_echec("Instagram", f"publication — HTTP {r2.status_code} — {r2.text[:200]}")


def post_reel_to_instagram(video_path, ref, text, cat, cat_name, link_override=None, couverture=None):
    if not should_post("instagram"):
        print("⏭️  Instagram reel skip (filtro)")
        return
    if not FB_PAGE_TOKEN:
        signaler_echec("Instagram reel", "FB_PAGE_TOKEN vide ou absent")
        return
    video_url = upload_video_public(video_path)
    if not video_url:
        signaler_echec("Instagram reel", "hébergement de la vidéo échoué")
        return
    chapter_url = link_override or parse_ref_to_chapter_url(ref)
    caption = social_caption(ref, text, cat, cat_name, chapter_url, "ig")
    donnees = {"media_type": "REELS", "video_url": video_url, "caption": __import__("youtube_garde").hashtags_reseau(caption, "ig"), "access_token": FB_PAGE_TOKEN, "thumb_offset": "7500"}
    if couverture:                     # couverture verticale d'une video 16:9
        url_couverture = upload_to_cloudinary(couverture)
        if url_couverture:
            donnees["cover_url"] = url_couverture      # prioritaire sur thumb_offset
    r = requests.post(f"https://graph.facebook.com/v25.0/{IG_ACCOUNT_ID}/media", data=donnees, timeout=60)
    if r.status_code != 200:
        signaler_echec("Instagram reel", f"container — HTTP {r.status_code} — {r.text[:200]}")
        return
    container_id = r.json().get("id")
    print(f"✅ Container reel : {container_id}")
    import time
    pret = False
    for attempt in range(40):          # une video longue demande plus de temps
        time.sleep(15)
        rs = requests.get(f"https://graph.facebook.com/v25.0/{container_id}",
            params={"fields": "status_code", "access_token": FB_PAGE_TOKEN}, timeout=30)
        status = rs.json().get("status_code", "")
        print(f"  ⏳ {status} (tentative {attempt+1})")
        if status == "FINISHED":
            pret = True
            break
        if status == "ERROR":
            signaler_echec("Instagram reel", "container en ERROR côté Meta")
            return
    if not pret:
        signaler_echec("Instagram reel", f"container jamais prêt (dernier statut : {status or 'inconnu'})")
        return
    r2 = requests.post(f"https://graph.facebook.com/v25.0/{IG_ACCOUNT_ID}/media_publish",
        data={"creation_id": container_id, "access_token": FB_PAGE_TOKEN}, timeout=60)
    if r2.status_code == 200:
        print(f"✅ Instagram reel publié — {r2.json().get('id')}")
        try:
            post_story_to_instagram(video_path, video_url)
        except Exception as e:
            # la Story ne doit jamais faire passer le Reel, deja publie, pour un echec
            signaler_echec("Instagram story", f"{type(e).__name__} : {e}")
    else:
        signaler_echec("Instagram reel", f"publication — HTTP {r2.status_code} — {r2.text[:200]}")


# ---------------------------------------------------
STORY_MAX = 60   # une Story video dure au plus 60 s : les videos plus longues n'en ont pas


def duree_media(chemin):
    """Duree en secondes d'un fichier audio ou video. ffprobe d'abord ; s'il manque
    (secours imageio-ffmpeg, qui n'apporte que ffmpeg : 23 nov. 2026), on lit la
    ligne « Duration: » de ffmpeg. 0 si rien n'est lisible."""
    import subprocess, re as _re
    try:
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                     "-of", "csv=p=0", chemin], capture_output=True, text=True).stdout)
    except (FileNotFoundError, ValueError):
        pass
    try:
        err = subprocess.run(["ffmpeg", "-nostdin", "-i", chemin], capture_output=True, text=True).stderr
        m = _re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0
    except Exception:
        return 0.0


def post_story_to_instagram(video_path, video_url):
    """Chaque Reel de 60 s au plus part aussi en Story, avec la meme video hebergee
    (decision de BC, 21 nov. 2026). Le destaque « A la une » Astuces est classe a la main :
    l'API ne le permet pas. IG_STORY=0 dans l'environnement coupe la Story."""
    if os.environ.get("IG_STORY") == "0":
        return
    import subprocess, time
    duree = duree_media(video_path)
    if not 3 <= duree <= STORY_MAX:
        print(f"⏭️  Story Instagram : vidéo de {duree:.0f} s, hors des 3 à {STORY_MAX} s")
        return
    r = requests.post(f"https://graph.facebook.com/v25.0/{IG_ACCOUNT_ID}/media",
        data={"media_type": "STORIES", "video_url": video_url, "access_token": FB_PAGE_TOKEN}, timeout=60)
    if r.status_code != 200:
        signaler_echec("Instagram story", f"container — HTTP {r.status_code} — {r.text[:200]}")
        return
    cid = r.json().get("id")
    status = ""
    for attempt in range(10):
        time.sleep(15)
        status = requests.get(f"https://graph.facebook.com/v25.0/{cid}",
            params={"fields": "status_code", "access_token": FB_PAGE_TOKEN}, timeout=30).json().get("status_code", "")
        if status in ("FINISHED", "ERROR"):
            break
    if status != "FINISHED":
        signaler_echec("Instagram story", f"container non prêt (statut : {status or 'inconnu'})")
        return
    r2 = requests.post(f"https://graph.facebook.com/v25.0/{IG_ACCOUNT_ID}/media_publish",
        data={"creation_id": cid, "access_token": FB_PAGE_TOKEN}, timeout=60)
    if r2.status_code == 200:
        print(f"✅ Instagram story publiée — {r2.json().get('id')}")
    else:
        signaler_echec("Instagram story", f"publication — HTTP {r2.status_code} — {r2.text[:200]}")


# ---------------------------------------------------
# PINTEREST
# ---------------------------------------------------
def post_to_pinterest(image_path, ref, text, cat, cat_name):
    if not should_post("pinterest"):
        print("⏭️  Pinterest skip (filtro)")
        return
    if not PINTEREST_ACCESS_TOKEN:
        signaler_echec("Pinterest", "PINTEREST_ACCESS_TOKEN vide ou absent")
        return
    image_url = heberger_image(image_path, "Pinterest")
    if not image_url:
        return
    # Cloudinary sert le PNG tel quel ; f_jpg allege l'epingle sans rien
    # changer a ce qu'on voit. Meme transformation que pour Instagram.
    if "cloudinary.com" in image_url:
        image_url = image_url.replace("/upload/", "/upload/f_jpg/")
    chapter_url = parse_ref_to_chapter_url(ref)
    pin_keywords = {"promise": "Promesses de Dieu", "jesus": "Paroles de Jésus",
                    "psaume": "Psaumes Bibliques", "proverbe": "Sagesse Biblique", "prophetie": "Prophéties Bibliques",
                    "protection": "Protection Divine"}
    description = (f"« {text} »\n— {ref} (Bible Louis Segond 1910)\n\n"
                   f"{pin_keywords.get(cat_name, 'Verset biblique')} en français. "
                   f"Lisez le chapitre entier gratuitement, sans compte et sans publicité, "
                   f"sur LaBible.app :\n{chapter_url}")
    payload = {
        "board_id": PINTEREST_BOARD_ID,
        # Pinterest indexe le titre et la description comme du texte : les
        # mots-cles y valent plus que les hashtags, que la plateforme ignore
        # largement. Emoji retire du titre (100 caracteres utiles).
        "title": f"{ref} | {pin_keywords.get(cat_name, 'Verset biblique')} | Bible Louis Segond 1910"[:100],
        # 800 caracteres maximum cote API ; on coupe par securite.
        "description": description[:800],
        # Page reelle et crawlable (meilleure pour l'apercu Pinterest qu'un lien
        # #hash, que son robot ne peut pas rendre cote client).
        "link": chapter_url,
        "media_source": {"source_type": "image_url", "url": image_url}
    }
    r = requests.post("https://api.pinterest.com/v5/pins",
        headers={"Authorization": f"Bearer {PINTEREST_ACCESS_TOKEN}", "Content-Type": "application/json"},
        json=payload, timeout=60)
    if r.status_code in (200, 201):
        print(f"✅ Pinterest publié — {r.json().get('id')}")
    else:
        signaler_echec("Pinterest", f"HTTP {r.status_code} — {r.text[:200]}")


def post_video_to_pinterest(video_path, titre, description, lien):
    """Epingle video (BC, 25 dec. 2026 : « manda sempre para todas »).

    API v5 en trois temps : POST /media (enregistrement), envoi du fichier sur
    l'URL fournie, attente du traitement, puis POST /pins avec source video_id.
    La couverture est prise dans la video (cover_image_key_frame_time).
    """
    if not should_post("pinterest"):
        print("⏭️  Pinterest skip (filtro)")
        return None
    if not (PINTEREST_ACCESS_TOKEN and PINTEREST_BOARD_ID):
        signaler_echec("Pinterest vidéo", "PINTEREST_ACCESS_TOKEN ou PINTEREST_BOARD_ID vide")
        return None
    h = {"Authorization": f"Bearer {PINTEREST_ACCESS_TOKEN}"}
    r = requests.post("https://api.pinterest.com/v5/media", headers=h,
                      json={"media_type": "video"}, timeout=60)
    if r.status_code not in (200, 201):
        signaler_echec("Pinterest vidéo", f"media HTTP {r.status_code} — {r.text[:200]}")
        return None
    m = r.json()
    with open(video_path, "rb") as f:
        up = requests.post(m["upload_url"], data=m.get("upload_parameters", {}),
                           files={"file": f}, timeout=600)
    if up.status_code not in (200, 201, 204):
        signaler_echec("Pinterest vidéo", f"envoi HTTP {up.status_code} — {up.text[:200]}")
        return None
    etat = ""
    for _ in range(60):
        time.sleep(10)
        etat = requests.get(f"https://api.pinterest.com/v5/media/{m['media_id']}",
                            headers=h, timeout=30).json().get("status", "")
        if etat in ("succeeded", "failed"):
            break
    if etat != "succeeded":
        signaler_echec("Pinterest vidéo", f"traitement : {etat or 'sans réponse'}")
        return None
    pin = {"board_id": PINTEREST_BOARD_ID, "title": titre[:100], "description": description[:800],
           "link": lien, "media_source": {"source_type": "video_id", "media_id": m["media_id"],
                                          "cover_image_key_frame_time": 2}}
    r = requests.post("https://api.pinterest.com/v5/pins", headers=h, json=pin, timeout=60)
    # « This site doesn't allow you to save Pins » : refus passager (25 dec. 2026 :
    # refuse, puis accepte quelques minutes apres avec le meme lien). On attend.
    for attente in (120, 300):
        if not (r.status_code == 400 and "save Pins" in r.text):
            break
        print(f"ℹ️  Pinterest vidéo refusée, nouvel essai dans {attente} s")
        time.sleep(attente)
        r = requests.post("https://api.pinterest.com/v5/pins", headers=h, json=pin, timeout=60)
    if r.status_code in (200, 201):
        print(f"✅ Pinterest vidéo publiée — {r.json().get('id')}")
        return r.json().get("id")
    signaler_echec("Pinterest vidéo", f"HTTP {r.status_code} — {r.text[:200]}")
    return None


# ---------------------------------------------------
# THREADS
# ---------------------------------------------------
def _threads_publish(container_id):
    import time; time.sleep(5)
    r2 = requests.post("https://graph.threads.net/v1.0/me/threads_publish",
        data={"creation_id": container_id, "access_token": THREADS_ACCESS_TOKEN}, timeout=60)
    if r2.status_code == 200:
        print(f"✅ Threads publié — {r2.json().get('id')}")
    else:
        signaler_echec("Threads", f"publication — HTTP {r2.status_code} — {r2.text[:200]}")


def post_to_threads(image_path, ref, text, cat, cat_name, link_override=None):
    if not should_post("threads"):
        print("⏭️  Threads skip (filtro)")
        return
    if not THREADS_ACCESS_TOKEN:
        signaler_echec("Threads", "THREADS_ACCESS_TOKEN vide ou absent")
        return
    image_url = upload_to_cloudinary(image_path)
    if not image_url:
        signaler_echec("Threads", "hébergement de l'image échoué")
        return
    if "cloudinary.com" in image_url:
        image_url = image_url.replace("/upload/", "/upload/f_jpg/")
    chapter_url = link_override or parse_ref_to_chapter_url(ref)
    caption = social_caption(ref, text, cat, cat_name, chapter_url, "threads")
    r = requests.post("https://graph.threads.net/v1.0/me/threads",
        data={"media_type": "IMAGE", "image_url": image_url, "text": caption, "access_token": THREADS_ACCESS_TOKEN}, timeout=60)
    if r.status_code != 200:
        signaler_echec("Threads", f"container — HTTP {r.status_code} — {r.text[:200]}")
        return
    _threads_publish(r.json().get("id"))


def post_lien_threads(message, lien):
    """Threads : texte avec apercu du lien (video de plus de 5 minutes)."""
    if not should_post("threads"):
        print("⏭️  Threads skip (filtro)")
        return
    r = requests.post("https://graph.threads.net/v1.0/me/threads",
        data={"media_type": "TEXT", "text": message, "link_attachment": lien,
              "access_token": THREADS_ACCESS_TOKEN}, timeout=60)
    if r.status_code != 200:
        signaler_echec("Threads lien", f"container — HTTP {r.status_code} — {r.text[:200]}")
        return
    time.sleep(5)
    _threads_publish(r.json().get("id"))


def post_reel_to_threads(video_path, ref, text, cat, cat_name, link_override=None):
    if not should_post("threads"):
        print("⏭️  Threads reel skip (filtro)")
        return
    if not THREADS_ACCESS_TOKEN:
        signaler_echec("Threads reel", "THREADS_ACCESS_TOKEN vide ou absent")
        return
    print("📤 Upload vidéo Threads...")
    video_url = upload_video_public(video_path)
    if not video_url:
        signaler_echec("Threads reel", "hébergement de la vidéo échoué")
        return
    chapter_url = link_override or parse_ref_to_chapter_url(ref)
    caption = social_caption(ref, text, cat, cat_name, chapter_url, "threads")
    r = requests.post("https://graph.threads.net/v1.0/me/threads",
        data={"media_type": "VIDEO", "video_url": video_url, "text": caption, "access_token": THREADS_ACCESS_TOKEN}, timeout=60)
    if r.status_code != 200:
        signaler_echec("Threads reel", f"container — HTTP {r.status_code} — {r.text[:200]}")
        return
    container_id = r.json().get("id")
    # Attendre que le container soit prêt
    import time
    pret = False
    for _ in range(10):
        time.sleep(6)
        rs = requests.get(f"https://graph.threads.net/v1.0/{container_id}",
            params={"fields": "status,error_message", "access_token": THREADS_ACCESS_TOKEN}, timeout=30)
        status = rs.json().get("status", "")
        print(f"⏳ Threads status: {status}")
        if status == "FINISHED":
            pret = True
            break
        if status == "ERROR":
            signaler_echec("Threads reel", f"container — {rs.json().get('error_message')}")
            return
    if not pret:
        signaler_echec("Threads reel", f"container jamais prêt (dernier statut : {status or 'inconnu'})")
        return
    _threads_publish(container_id)


# ---------------------------------------------------
# IMAGE
# ---------------------------------------------------
PALETTES = [
    ((10, 14, 30),  (6,  10, 22),  (195, 165,  90), (195, 165,  90), (130, 120, 80)),
    ((8,  18, 38),  (5,  12, 28),  (160, 190, 220), (160, 190, 220), (100, 130, 160)),
    ((10, 22, 14),  (6,  15, 10),  (140, 195, 120), (140, 195, 120), (90,  140,  80)),
    ((28, 10, 14),  (18,  6,  9),  (210, 160, 120), (210, 160, 120), (150, 110,  80)),
    ((10, 10, 10),  (4,   4,  4),  (200, 180, 120), (200, 180, 120), (120, 110,  70)),
    ((10, 20, 50),  (6,  14, 36),  (200, 165,  80), (200, 165,  80), (130, 110,  55)),
]

# Paleta de imagem por tema (bg_top, bg_bot, border, ref, watermark)
# 🌿 Promesses=vert · 🎵 Psaumes=bleu nuit · ✝️ Jésus=noir&or · 💡 Sagesse=ambre · 📯 Prophéties=pourpre
IMAGE_PALETTE_BY_CAT = {
    "promise":   ((10, 24, 16), (5,  14,  9),  (150, 200, 130), (150, 200, 130), (95,  140,  85)),
    "psaume":    (( 8, 16, 40), (4,   9, 24),  (150, 185, 220), (150, 185, 220), (100, 130, 165)),
    "jesus":     ((12, 12, 12), (4,   4,  4),  (205, 180, 120), (205, 180, 120), (125, 112,  72)),
    "proverbe":  ((26, 18,  8), (15, 10,  4),  (214, 170,  90), (214, 170,  90), (150, 120,  70)),
    "prophetie": ((22, 10, 38), (13,  5, 24),  (190, 160, 210), (190, 160, 210), (140, 120, 165)),
    "protection": (( 8, 22, 28), (4,  13, 17),  (130, 195, 200), (130, 195, 200), (90,  140, 150)),
}

# Paleta de reel por tema (BG, GOLD/accent, GR/ref, WHITE/texto, SIL/secundário)
REEL_PALETTE_BY_CAT = {
    "promise":   (( 8, 24, 16), (140, 195, 115), (155, 205, 125), (236, 252, 238), (115, 160, 105)),
    "psaume":    (( 8, 14, 40), (150, 185, 220), (170, 200, 228), (235, 242, 252), (135, 160, 190)),
    "jesus":     ((10, 10, 10), (200, 176, 100), (214, 190, 112), (250, 248, 236), (150, 140, 100)),
    "proverbe":  ((24, 16,  6), (216, 168,  80), (226, 182,  96), (252, 244, 226), (168, 142,  98)),
    "prophetie": ((22,  8, 40), (190, 158, 210), (206, 176, 224), (248, 242, 252), (150, 132, 178)),
    "protection": (( 6, 26, 30), (130, 200, 195), (150, 210, 205), (235, 250, 248), (110, 165, 160)),
}


def _gradient(W, H, top, bot):
    img = Image.new("RGB", (W, H))
    draw = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        draw.line([(0, y), (W, y)], fill=tuple(int(top[i] + t * (bot[i] - top[i])) for i in range(3)))
    return img


def wrap_text(draw, text, font, max_w):
    words = text.split()
    if not words:
        return [""]
    lines, current = [], words[0]
    for w in words[1:]:
        # Ne pas couper avant ? ! : ; — les garder avec le mot précédent,
        # avec l'espacement français correct (fine avant ?!;, normale avant :)
        if w and w[0] in '?!:;':
            sep = '\u00a0' if w[0] == ':' else '\u202f'
            current = current + sep + w
            continue
        test = current + " " + w
        if draw.textlength(test, font=font) <= max_w:
            current = test
        else:
            lines.append(current)
            current = w
    lines.append(current)
    return lines


def make_image(text, ref, cat_name=None):
    palette = IMAGE_PALETTE_BY_CAT.get(cat_name) or random.choice(PALETTES)
    bg_top, bg_bot, color_border, color_ref, color_wm = palette
    W, H = 1080, 1080
    img = _gradient(W, H, bg_top, bg_bot)
    draw = ImageDraw.Draw(img)
    m = 60
    draw.rounded_rectangle([m, m, W-m, H-m], radius=30, outline=color_border, width=6)
    draw.rounded_rectangle([m+16, m+16, W-m-16, H-m-16], radius=24, outline=color_border, width=1)
    pad_x, top, bottom = 140, 180, 330
    max_w, max_h = W - 2*pad_x, H - top - bottom
    chosen_font = chosen_lines = chosen_lh = None
    for size in range(76, 38, -2):
        font = ImageFont.truetype(FONT_SERIF, size)
        lines = wrap_text(draw, text, font, max_w)
        lh = int(size * 1.38)
        if lh * len(lines) <= max_h:
            chosen_font, chosen_lines, chosen_lh = font, lines, lh
            break
    if chosen_font is None:
        chosen_font = ImageFont.truetype(FONT_SERIF, 34)
        chosen_lines = wrap_text(draw, text, chosen_font, max_w)
        chosen_lh = int(34 * 1.38)
    if chosen_lines:
        chosen_lines[0] = "« " + chosen_lines[0]
        chosen_lines[-1] = chosen_lines[-1] + " »"
    y = top + max(0, (max_h - chosen_lh * len(chosen_lines)) // 2)
    for line in chosen_lines:
        lw = draw.textlength(line, font=chosen_font)
        x = (W - lw) // 2
        draw.text((x+2, y+2), line, font=chosen_font, fill=(0, 0, 0))
        draw.text((x, y), line, font=chosen_font, fill=(245, 245, 245))
        y += chosen_lh
    draw.line([(pad_x, H-260), (W-pad_x, H-260)], fill=color_border, width=2)
    small = ImageFont.truetype(FONT_SANS, 36)
    tiny = ImageFont.truetype(FONT_SANS, 28)
    draw.text((pad_x, H-230), ref, font=small, fill=color_ref)
    draw.text((pad_x, H-185), "LSG 1910", font=tiny, fill=color_wm)
    ww = draw.textlength(WATERMARK, font=tiny)
    draw.text((W-pad_x-ww, H-185), WATERMARK, font=tiny, fill=color_wm)
    out = "verse.png"
    img.save(out, "PNG")
    return out


def make_thumbnail(title, cat_name=None, cat=None, subtitle=None, palette=None,
                   out="thumb.png"):
    """Vignette YouTube 1280x720, lisible a taille reduite.

    Le cadre choisi par YouTube (texte du verset, corps 40-76) devient
    illisible dans un resultat de recherche Google : la vignette n'y fait
    que ~120 px de large. On y met donc la SEULE chose que l'internaute a
    tapee — la reference — en tres gros, le libelle en second plan.

    Utilisee aussi par psaume_meditation.py et thematic_meditation.py, d'ou
    `subtitle` et `palette` explicites (leurs palettes leur sont propres).
    Une palette externe peut compter 6 elements : on ne lit que les 5
    premiers dans l'ordre (fond haut, fond bas, bordure, accent, filigrane).
    """
    if palette is not None:
        p = list(palette)
        bg_top, bg_bot, color_border, color_ref = p[0], p[1], p[2], p[3]
        color_wm = p[5] if len(p) > 5 else p[3]
    else:
        p = IMAGE_PALETTE_BY_CAT.get(cat_name) or random.choice(PALETTES)
        bg_top, bg_bot, color_border, color_ref, color_wm = p

    W, H = 1280, 720
    img = _gradient(W, H, bg_top, bg_bot)
    draw = ImageDraw.Draw(img)

    m = 34
    draw.rounded_rectangle([m, m, W - m, H - m], radius=22, outline=color_border, width=5)

    # Titre : la plus grande taille qui tienne sur une seule ligne.
    max_w = W - 200
    font_ref = None
    for size in range(168, 52, -4):
        f = ImageFont.truetype(FONT_SERIF_BOLD, size)
        if draw.textlength(title, font=f) <= max_w:
            font_ref = f
            break
    if font_ref is None:
        font_ref = ImageFont.truetype(FONT_SERIF_BOLD, 52)

    # Centrage du bloc (reference + libelle) dans la hauteur utile.
    f_cat_probe = ImageFont.truetype(FONT_SANS, 44)
    bloc_h = font_ref.size + 42 + f_cat_probe.size
    rw = draw.textlength(title, font=font_ref)
    ry = (H - bloc_h) // 2 - 10
    draw.text(((W - rw) // 2 + 3, ry + 3), title, font=font_ref, fill=(0, 0, 0))
    draw.text(((W - rw) // 2, ry), title, font=font_ref, fill=(250, 248, 240))

    # Categorie, en dessous, discrete.
    label = subtitle if subtitle is not None else category_label(cat_name)
    if label:
        f_cat = None
        for size in range(44, 24, -2):
            f = ImageFont.truetype(FONT_SANS, size)
            if draw.textlength(label, font=f) <= W - 240:
                f_cat = f
                break
        if f_cat is None:
            f_cat = ImageFont.truetype(FONT_SANS, 24)
        cw = draw.textlength(label, font=f_cat)
        cy = ry + font_ref.size + 42
        draw.line([(W // 2 - cw // 2 - 40, cy - 16), (W // 2 + cw // 2 + 40, cy - 16)],
                  fill=color_border, width=2)
        draw.text(((W - cw) // 2, cy), label, font=f_cat, fill=color_ref)

    f_wm = ImageFont.truetype(FONT_SANS, 32)
    draw.text((70, H - 82), "LSG 1910", font=f_wm, fill=color_wm)
    ww = draw.textlength(WATERMARK, font=f_wm)
    draw.text((W - 70 - ww, H - 82), WATERMARK, font=f_wm, fill=color_wm)

    img.save(out, "PNG")
    return out


# ---------------------------------------------------
# REEL
# ---------------------------------------------------
def wrap_text_with_quotes(draw, text, font, max_w):
    words = text.split()
    if not words:
        return [""]
    q_open = draw.textlength("« ", font=font)
    lines, current = [], words[0]
    for w in words[1:]:
        # Ne pas couper avant ? ! : ; — les garder avec le mot précédent,
        # avec l'espacement français correct (fine avant ?!;, normale avant :)
        if w and w[0] in '?!:;':
            sep = '\u00a0' if w[0] == ':' else '\u202f'
            current = current + sep + w
            continue
        test = current + " " + w
        margin = q_open if not lines else 0
        if draw.textlength(test, font=font) + margin <= max_w:
            current = test
        else:
            lines.append(current)
            current = w
    lines.append(current)
    last = lines[-1]
    if draw.textlength(last + " »", font=font) > max_w:
        words_last = last.split()
        new_last = words_last[0]
        for w in words_last[1:]:
            if w and w[0] in '?!:;':
                sep = '\u00a0' if w[0] == ':' else '\u202f'
                new_last = new_last + sep + w
                continue
            if draw.textlength(new_last + " " + w + " »", font=font) <= max_w:
                new_last += " " + w
            else:
                lines[-1] = new_last
                lines.append(w)
                new_last = w
        lines[-1] = new_last
    if lines:
        lines[0] = "« " + lines[0]
        lines[-1] = lines[-1] + " »"
    return lines


def list_music(folder="music"):
    """Lista as faixas de áudio da pasta (extensão insensível a maiúsculas),
    removendo duplicados EXATOS pelo conteúdo do ficheiro — mesmo com nomes
    diferentes (ex.: 'x.mp3', 'x_1.mp3', 'x_2.mp3') — para não inflar a rotação
    com a mesma música e dar sempre a sensação de repetição."""
    import hashlib
    if not os.path.isdir(folder):
        return []
    seen = set()
    out = []
    for f in sorted(os.listdir(folder)):
        if not f.lower().endswith((".mp3", ".m4a", ".ogg", ".wav")):
            continue
        p = os.path.join(folder, f)
        try:
            with open(p, "rb") as fh:
                h = hashlib.md5(fh.read()).hexdigest()
        except Exception:
            h = p  # se não conseguir ler, trata como faixa única
        if h in seen:
            continue  # duplicado exato -> ignora
        seen.add(h)
        out.append(p)
    return out


def pick_music(progress):
    """Toca TODAS as faixas distintas antes de repetir (saco baralhado).
    Lida com mudancas na pasta: faixas apagadas sao ignoradas; faixas novas
    entram JA no ciclo atual, sem repetir as ja tocadas."""
    # Pistes revendiquees (Content ID) ecartees, comme dans music_meditation/.
    from musique_revendiquee import libres
    tracks = libres(list_music("music"))
    if not tracks:
        return None
    tset = set(tracks)
    played = [t for t in (progress.get("music_played", []) if progress else []) if t in tset]
    bag = [t for t in (progress.get("music_bag", []) if progress else []) if t in tset]
    # faixas novas (nem tocadas neste ciclo nem ja no saco) entram agora
    known = set(played) | set(bag)
    new = [t for t in tracks if t not in known]
    if new:
        bag += new
        random.shuffle(bag)
    if not bag:
        # ciclo completo -> baralha tudo de novo
        bag = tracks[:]
        random.shuffle(bag)
        played = []
        last = progress.get("last_music") if progress else None
        if last and len(bag) > 1 and bag[0] == last:
            bag.append(bag.pop(0))   # evita repetir na junção de dois ciclos
    choice = bag.pop(0)
    played.append(choice)
    if progress is not None:
        progress["music_bag"] = bag
        progress["music_played"] = played
        progress["last_music"] = choice
    print(f"\U0001F3B5 {choice}  ({len(tracks)} faixas distintas; restam {len(bag)} no ciclo)")
    return choice


REEL_DOUX = True


def make_reel_video(text, ref, progress=None, cat_name=None):
    # 21 nov. 2026 (BC : « era como os tematicos com a referencia do versiculo ao
    # meio », puis « Agora sim ») : le reel suit le visuel des meditations
    # thematiques (reel_scene.faire_reel_doux) : degrade doux de la couleur du
    # theme, bordure fine, verset qui apparait en douceur, reference centree,
    # particules (plus nombreuses le soir). Le visuel « derniers temps »
    # (reel_scene.faire_reel) a ete refuse. En cas de panne : l'ancien reel.
    if REEL_DOUX:
        try:
            import reel_scene
            musique = pick_music(progress)
            if musique:
                print(f"🎵 {musique}")
            sortie = reel_scene.faire_reel_doux(text, ref, cat_name, "reel.mp4", musique=musique,
                                                ligne_fin=_rotate(LIGNES_FIN, ref))
            print(f"✅ Reel : {sortie}")
            return sortie
        except Exception as e:
            print(f"::warning::Reel au visuel thematique en panne ({type(e).__name__} : {e}) : ancien reel")
    return _ancien_reel(text, ref, progress, cat_name)


def _ancien_reel(text, ref, progress=None, cat_name=None):
    W, H = 1080, 1920
    FPS, TOTAL = 30, 30 * 15
    # md5 et non hash() : le hash des chaines est sale a chaque processus, donc
    # la meme reference ne donnait PAS la meme image d'un run a l'autre — ce que
    # le mot « seed » laissait pourtant croire. La palette, elle, vient de
    # REEL_PALETTE_BY_CAT et etait deja stable ; c'est la position des etoiles
    # qui changeait.
    seed = int(hashlib.md5(ref.encode("utf-8")).hexdigest(), 16) % (2**31)
    rng = np.random.default_rng(seed)
    fp, fpb = FONT_SERIF, FONT_SERIF_BOLD
    text_clean = text.rstrip('.')
    BORDER, CARD_PAD = 100, 100
    MAX_TW = W - BORDER*2 - CARD_PAD*2
    size = 72
    while size > 32:
        fv = ImageFont.truetype(fp, size)
        tmp = Image.new("RGB", (10, 10)); d = ImageDraw.Draw(tmp)
        test_lines = wrap_text_with_quotes(d, text_clean, fv, MAX_TW)
        lh = size + 20
        max_line_w = max(d.textbbox((0,0), l, font=fv)[2] for l in test_lines)
        total_h = lh * len(test_lines)
        if max_line_w <= MAX_TW and total_h <= int((H - BORDER*2) * 0.60):
            break
        size -= 2
    fv = ImageFont.truetype(fp, size)
    tmp = Image.new("RGB", (10, 10)); d = ImageDraw.Draw(tmp)
    verse_lines = wrap_text_with_quotes(d, text_clean, fv, MAX_TW)
    fr = ImageFont.truetype(fpb, 36)
    fl = ImageFont.truetype(fp, 28)
    fw = ImageFont.truetype(fpb, 34)   # filigrane : gras et dore, il etait illisible
    REEL_PALETTES = [
        ((10, 14, 38), (180, 148, 72),  (192, 158, 80),  (230, 228, 220), (160, 160, 175)),
        ((30,  8, 12), (210, 155, 75),  (220, 168, 85),  (255, 245, 225), (170, 145, 115)),
        (( 8, 24, 16), (130, 190, 110), (145, 205, 125), (235, 255, 235), (110, 155, 100)),
        ((22,  8, 40), (195, 160, 75),  (210, 175, 88),  (250, 245, 255), (155, 135, 180)),
        ((10, 10, 10), (195, 172,  95), (210, 187, 108), (250, 248, 235), (145, 135,  95)),
    ]
    BG, GOLD, GR, WHITE, SIL = REEL_PALETTE_BY_CAT.get(cat_name) or REEL_PALETTES[seed % len(REEL_PALETTES)]
    CX1, CY1, CX2, CY2 = BORDER, BORDER, W-BORDER, H-BORDER
    # POUSSIERE D'ETOILES (12 septembre 2026)
    #
    # Les particules existaient deja, mais etaient invisibles. Deux freins se
    # multipliaient : l'opacite plafonnait a 36/255 (14 %), et la couleur
    # elle-meme passait par blend(GOLD, ...) — donc etait deja fondue dans le
    # fond AVANT d'etre posee avec 14 % d'alpha. Sur un fond (10,10,10), le
    # resultat etait une tache grise indistinguable, meme en eclaircissant
    # l'image de 260 %.
    #
    # Ce qu'on veut est ce que donne le canvas du site : des points blancs
    # nets, petits, quelques-uns avec un halo dore. D'ou :
    #   - un COEUR blanc pose a pleine opacite (jusqu'a 235/255), sans blend ;
    #   - un rayon plus PETIT (1,0 a 2,6 px, contre 2 a 5) : un point net se
    #     lit, une grosse tache pale ne se lit pas ;
    #   - trois fois plus de particules, puisqu'elles sont discretes ;
    #   - un halo dore sur une particule sur trois, a 16 % — c'est lui qui
    #     donne la chaleur sans salir le fond.
    #
    # Le mouvement n'a pas change : derive lente vers le haut, balancement
    # sinusoidal, scintillement. Le ton reste sobre : ce sont des etoiles
    # lointaines, pas des paillettes.
    # Densite selon le moment. Il y a trois reels par jour : 06h UTC (matin,
    # « promise »), 13h (apres-midi, « jesus ») et 19h (soir, « psaume »).
    # Les etoiles sont a leur place le soir ; le jour elles restent, mais
    # discretes. Les retirer tout a fait vide la carte : c'est la seule
    # texture de l'image.
    N_P = 90 if cat_name == "psaume" else 28
    px = rng.uniform(CX1+20, CX2-20, N_P); py = rng.uniform(CY1+20, CY2-20, N_P)
    ps = rng.uniform(0.2, 0.8, N_P); pr = rng.uniform(1.0, 2.6, N_P)
    pa = rng.uniform(0, 2*math.pi, N_P)
    pb = rng.uniform(0.45, 1.0, N_P)   # luminosite propre a chaque particule
    pg = rng.uniform(0, 1, N_P)        # laquelle recoit un halo
    def ease(t): t = max(0, min(1, t)); return t*t*(3-2*t)
    def blend(base, a, bg=BG):
        a = max(0, min(1, a))
        return tuple(int(bg[i] + (base[i]-bg[i])*a) for i in range(3))
    LINE_H = size + 20
    start_y = int(CY1 + (CY2-CY1)*0.42 - len(verse_lines)*LINE_H//2)
    FL, FT = CY2-200, CY2-170
    # Le carton entrait a 12,7 s : plein a 13,2, le fondu final commencant a
    # 14,4, il ne restait qu'1,2 s pour le lire. Avance de deux secondes. Les
    # 15 s sont fixes, donc ce temps est pris au verset, qui garde ~10 s.
    CLOSE_OUT, CLOSE_IN = 10.2, 10.7
    ligne_fin = _rotate(LIGNES_FIN, ref)
    os.makedirs("frames", exist_ok=True)
    for f in range(TOTAL):
        s = f / FPS
        alpha = ease(s/0.5) if s < 0.5 else (ease((15-s)/0.45) if s > 14.55 else 1.0)
        # Le verset et sa carte s'effacent a 12,2 s pour laisser la place au
        # carton de cloture, qui entre a 12,7 s. Pas de chevauchement.
        v_a = alpha * (1.0 if s < CLOSE_OUT else max(0.0, 1.0 - (s-CLOSE_OUT)/0.5))
        img = Image.new("RGB", (W, H), BG)
        draw = ImageDraw.Draw(img)
        for y in range(0, H, 4):
            t2 = y/H
            draw.rectangle([(0, y), (W, min(y+4, H))], fill=tuple(max(0, int(BG[i]*(1-t2*0.3))) for i in range(3)))
        # blend() suppose que le fond est BG, alors que le vrai fond est un
        # degrade plus sombre : a alpha nul elle peint donc du BG sur du plus
        # sombre, c'est-a-dire un fantome plus CLAIR que le fond. Tant que la
        # carte etait visible cela ne se voyait pas ; depuis qu'elle s'eteint
        # pour le carton de cloture, il faut simplement ne plus rien dessiner.
        if v_a > 0.01:
            cl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            cd = ImageDraw.Draw(cl)
            cd.rounded_rectangle([CX1,CY1,CX2,CY2], radius=40, fill=(*BG, int(v_a*230)))
            img = Image.alpha_composite(img.convert("RGBA"), cl).convert("RGB")
            draw = ImageDraw.Draw(img)
            draw.rounded_rectangle([CX1,CY1,CX2,CY2], radius=40, outline=blend(GOLD, v_a), width=5)
            draw.rounded_rectangle([CX1+10,CY1+10,CX2-10,CY2-10], radius=34, outline=blend(GOLD, v_a*0.3), width=1)
        pl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        pd = ImageDraw.Draw(pl)
        for i in range(N_P):
            tp = s * ps[i]
            cx = (px[i] + math.sin(tp*0.5+pa[i])*20) % W
            cy = (py[i] - s*ps[i]*12) % H
            scint = (math.sin(tp*1.7+pa[i]) + 1) / 2          # 0..1
            bright = pb[i] * (0.55 + 0.45*scint)
            a_core = int(bright * alpha * 235)
            r = pr[i]
            if pg[i] > 0.66:                                   # halo dore
                rh = r * 3.2
                pd.ellipse([(cx-rh, cy-rh), (cx+rh, cy+rh)],
                           fill=(*GOLD, int(a_core * 0.16)))
            pd.ellipse([(cx-r, cy-r), (cx+r, cy+r)],
                       fill=(*WHITE, a_core))
        img = Image.alpha_composite(img.convert("RGBA"), pl).convert("RGB")
        draw = ImageDraw.Draw(img)
        if v_a > 0.01:
            for i, line in enumerate(verse_lines):
                ls = 0.1 + i*0.20; le = ls + 0.5
                la = (0 if s<ls else (ease((s-ls)/(le-ls)) if s<le else 1.0)) * v_a
                bbox = draw.textbbox((0,0), line, font=fv); tw = bbox[2]-bbox[0]
                x = (W-tw)//2; y = start_y + i*LINE_H
                draw.text((x+2, y+2), line, font=fv, fill=blend((0,0,0), la*0.6))
                draw.text((x, y), line, font=fv, fill=blend(WHITE, la))
            fs = 0.6 + len(verse_lines)*0.20 + 0.3
            fa = (0 if s<fs else (ease((s-fs)/0.6) if s<fs+0.6 else 1.0)) * v_a
            lx1, lx2 = CX1+CARD_PAD, CX2-CARD_PAD
            draw.line([(lx1, FL), (lx2, FL)], fill=blend(GOLD, fa*0.8), width=2)
            draw.text((lx1, FT), ref, font=fr, fill=blend(GR, fa))
            draw.text((lx1, FT+44), "LSG 1910", font=fl, fill=blend(SIL, fa*0.85))
            # Filigrane en or, en face de la reference. Il etait gris argent et
            # maigre : sur telephone on ne lisait pas le nom.
            wbbox = draw.textbbox((0,0), WATERMARK, font=fw)
            draw.text((lx2-(wbbox[2]-wbbox[0]), FT+8), WATERMARK, font=fw,
                      fill=blend(GR, fa))

        # Carton de cloture. Il remplace l'ancien « Abonnez-vous pour plus de
        # versets », qui etait ecrit SOUS la carte, dans la bande que
        # l'interface de Shorts recouvre : personne ne le voyait.
        if s >= CLOSE_IN:
            ea = ease((s-CLOSE_IN)/0.5) * alpha
            f_end_top = ImageFont.truetype(fp, 38)
            f_end_big = ImageFont.truetype(fpb, 84)
            f_end_sub = ImageFont.truetype(fp, 30)
            bas = "Gratuit \u00b7 Sans publicit\u00e9 \u00b7 LSG 1910"
            b1 = draw.textbbox((0,0), ligne_fin, font=f_end_top)
            b2 = draw.textbbox((0,0), WATERMARK, font=f_end_big)
            b3 = draw.textbbox((0,0), bas, font=f_end_sub)
            y0 = (H - 260)//2
            draw.text(((W-(b1[2]-b1[0]))//2, y0), ligne_fin, font=f_end_top,
                      fill=blend(SIL, ea*0.9))
            draw.text(((W-(b2[2]-b2[0]))//2+3, y0+72+3), WATERMARK, font=f_end_big,
                      fill=blend((0,0,0), ea*0.6))
            draw.text(((W-(b2[2]-b2[0]))//2, y0+72), WATERMARK, font=f_end_big,
                      fill=blend(GR, ea))
            draw.line([(W//2-170, y0+200), (W//2+170, y0+200)],
                      fill=blend(GOLD, ea*0.8), width=2)
            draw.text(((W-(b3[2]-b3[0]))//2, y0+224), bas, font=f_end_sub,
                      fill=blend(SIL, ea*0.75))
        img.save(f"frames/frame_{f:04d}.png")
    output_path = "reel.mp4"
    import glob, shutil
    music_file = pick_music(progress)
    if music_file:
        print(f"🎵 {music_file}")
        subprocess.run(['ffmpeg', '-framerate', '30', '-i', 'frames/frame_%04d.png', '-ss', '2', '-i', music_file,
            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', '-c:a', 'aac', '-b:a', '192k', '-shortest', output_path, '-y'], capture_output=True)
    else:
        subprocess.run(['ffmpeg', '-framerate', '30', '-i', 'frames/frame_%04d.png',
            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', output_path, '-y'], capture_output=True)
    shutil.rmtree("frames", ignore_errors=True)
    print(f"✅ Reel : {output_path}")
    return output_path


# ---------------------------------------------------
# SÉLECTION PAR HEURE UTC
# ---------------------------------------------------
def load_list(path):
    arr = load_json(path)
    if not arr:
        raise RuntimeError(f"Liste vide : {path}")
    return arr


def reshuffle_if_needed(path, index):
    arr = load_list(path)
    if index >= len(arr):
        random.shuffle(arr)
        save_json(path, arr)
        index = 0
    return arr, index


# Quand le vivier d'une serie est epuise (tous ses versets deja publies dans
# cette serie), on prend dans les listes des pages de theme du site, deja
# choisies verset par verset (data/versets_themes.json du depot labible.app).
THEMES_DE_SECOURS = {
    "protection": ["protection", "peur", "confiance", "force", "combat"],
    "promise": ["promesses", "esperance", "encouragement", "benediction", "foi", "grace", "paix"],
    "psaume": ["psaumes", "soir", "matin"],
    "jesus": ["paroles-de-jesus", "salut", "vie-eternelle"],
    "proverbe": ["sagesse", "patience", "humilite", "travail"],
    "prophetie": ["propheties", "naissance-de-jesus", "resurrection"],
}


def _trouver_verset(cat_name, progress):
    """Premier verset jamais publie dans la serie : vivier, puis secours.
    Renvoie (livre, chap, debut, fin, texte brut) ou None."""
    import deja_publie
    cat = CATEGORIES[cat_name]
    for attempt in range(len(load_list(cat["file"])) + 5):
        book, ch, vstart, vend = pick_from_category(cat, progress)
        # Regle de BC (9 dec. 2026) : jamais un verset isole sans sens (contexte.py)
        import contexte
        etendu = contexte.etendre(book, ch, vstart, vend)
        if etendu is None:
            print(f"⏭️  Sans contexte court, ignoré : {book} {ch}:{vstart}")
            continue
        if etendu != (vstart, vend):
            print(f"📎 Contexte ajouté : {book} {ch}:{vstart}-{vend} -> {etendu[0]}-{etendu[1]}")
        vstart, vend = etendu
        r = f"{'Psaumes' if book == 'Psaume' else book} {ch}:{vstart}" + (f"-{vend}" if vend != vstart else "")
        if deja_publie.deja(cat_name, r):
            continue
        raw_text = contexte.joindre_brut(book, ch, vstart, vend)
        if not is_rubric(raw_text):
            return book, ch, vstart, vend, raw_text
        print(f"⏭️  Rubrique ignorée : {book} {ch}:{vstart}")
    try:
        book, ch, vstart, vend = verset_de_secours(cat_name)
    except RuntimeError as e:
        print(f"⚠️  {e}")
        return None
    import contexte
    etendu = contexte.etendre(book, ch, vstart, vend, pronoms=True) or (vstart, vend)
    vstart, vend = etendu
    return book, ch, vstart, vend, contexte.joindre_brut(book, ch, vstart, vend)


def verset_de_secours(cat_name):
    import deja_publie
    import yt_themes
    themes = yt_themes.themes()
    for th in THEMES_DE_SECOURS.get(cat_name, []):
        for b, c, v in themes.get(th, {}).get("refs", []):
            r = f"{b} {c}:{v}"
            if deja_publie.deja(cat_name, r):
                continue
            livre = "Psaume" if b == "Psaumes" else b
            try:
                if is_rubric(load_verse(livre, c, v)):
                    continue
            except Exception:
                continue
            print(f"📚 Vivier « {cat_name} » épuisé : verset pris dans le thème « {th} » du site")
            return livre, int(c), int(v), int(v)
    raise RuntimeError(f"Aucun verset jamais publié dans la série « {cat_name} » : "
                       f"ajouter des versets à {CATEGORIES[cat_name]['file']}")


def noter_publication(cat_name, ref):
    """Inscrit le verset dans le registre de sa serie (deja_publie.py) des
    qu'il est sorti quelque part. Une ecriture ratee ne bloque rien."""
    try:
        import deja_publie
        deja_publie.noter(cat_name, ref)
    except Exception as e:
        print(f"⚠️  Registre des versets non mis à jour : {e}")


def pick_from_category(cat, progress):
    index = progress.get(cat["key"], 0)
    arr, index = reshuffle_if_needed(cat["file"], index)
    entry = arr[index]
    book, ch = entry[0], entry[1]
    if len(entry) >= 4:
        vstart, vend = entry[2], entry[3]   # intervalle : [livre, chap, début, fin]
    else:
        vstart = vend = entry[2]            # verset unique : [livre, chap, verset]
    progress[cat["key"]] = index + 1
    return book, ch, vstart, vend


# « Jean 3:16 », « Romains 8:38-39 », « 1 Corinthiens 13:4-7 ».
_REF = re.compile(r"^\s*(.+?)\s+(\d+)\s*[:.]\s*(\d+)\s*(?:[-\u2013]\s*(\d+))?\s*$")

# Categorie deduite du livre quand BOT_CATEGORY n'est pas donne. Elle commande
# la palette, l'emoji, la hashtag et la phrase de cloture — pas le texte.
_LIVRE_CATEGORIE = {
    "psaume": "psaume", "psaumes": "psaume",
    "proverbes": "proverbe", "ecclesiaste": "proverbe",
    "matthieu": "jesus", "marc": "jesus", "luc": "jesus", "jean": "jesus",
    "esaie": "prophetie", "jeremie": "prophetie", "ezechiel": "prophetie",
    "daniel": "prophetie", "osee": "prophetie", "joel": "prophetie",
    "amos": "prophetie", "abdias": "prophetie", "jonas": "prophetie",
    "michee": "prophetie", "nahum": "prophetie", "habacuc": "prophetie",
    "sophonie": "prophetie", "aggee": "prophetie", "zacharie": "prophetie",
    "malachie": "prophetie", "apocalypse": "prophetie",
}


def categorie_du_livre(livre):
    cle = unicodedata.normalize("NFKD", livre.lower())
    cle = "".join(c for c in cle if not unicodedata.combining(c))
    return _LIVRE_CATEGORIE.get(cle.strip(), "promise")


def _sans_accent(t):
    t = unicodedata.normalize("NFKD", (t or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c)).strip()


def resoudre_livre(nom):
    """Nom tape a la main -> nom exact de lsg1910.json, ou None.

    load_verse() exige l'orthographe exacte du fichier. Ici le nom vient d'une
    case de formulaire : il faut accepter « psaumes », « PSAUMES », « Esaie »,
    « cantique des cantiques ». Le fichier du bot ecrit « Psaume » au singulier
    et tronque « Cantique Des Cantiqu » — voir le cahier, §3.2.
    """
    nom = (nom or "").strip()
    if not nom:
        return None
    index = get_bible_index()
    if nom in index:
        return nom
    direct = BOOK_NAME_MAP.get(nom)
    if direct and direct in index:
        return direct
    cible = _sans_accent(nom)
    plat = {_sans_accent(k): k for k in index}
    for variante in (cible, cible.rstrip("s"), cible + "s"):
        if variante in plat:
            return plat[variante]
    # « Cantique des cantiques » -> « Cantique Des Cantiqu » (tronque a 20)
    for aplati, reel in plat.items():
        if aplati.startswith(cible[:12]) or cible.startswith(aplati[:12]):
            return reel
    return None


def verset_force(reference):
    """Resout FORCE_REF en (texte, ref affichee, cat, cat_name).

    Echoue bruyamment : une reference mal ecrite doit arreter le run, pas
    publier autre chose. Le texte vient toujours de lsg1910.json, jamais de
    la main — meme regle que partout ailleurs dans le projet.
    """
    m = _REF.match(reference)
    if not m:
        raise SystemExit(f"FORCE_REF illisible : {reference!r}. "
                         "Format attendu : « Jean 3:16 » ou « Romains 8:38-39 ».")
    livre, ch = m.group(1).strip(), int(m.group(2))
    v1 = int(m.group(3))
    v2 = int(m.group(4)) if m.group(4) else v1
    if v2 < v1:
        raise SystemExit(f"FORCE_REF : {v1}-{v2} est a l'envers.")

    canon = resoudre_livre(livre)
    if canon is None:
        raise SystemExit(
            f"FORCE_REF : livre inconnu {livre!r}.\nLivres : "
            + ", ".join(sorted(get_bible_index().keys())))
    try:
        morceaux = [load_verse(canon, ch, v) for v in range(v1, v2 + 1)]
    except KeyError:
        raise SystemExit(
            f"FORCE_REF : {canon} {ch}:{v1}" + (f"-{v2}" if v2 > v1 else "")
            + " n'existe pas dans lsg1910.json.")

    texte = clean_text(strip_rubric(" ".join(morceaux)))
    if not texte.strip():
        raise SystemExit(f"FORCE_REF : {reference} ne donne aucun texte.")

    cat_name = os.environ.get("BOT_CATEGORY", "").strip().lower()  # noqa
    if cat_name not in CATEGORIES:
        cat_name = categorie_du_livre(canon)
        print(f"📌 Categorie deduite du livre : {cat_name}")
    else:
        print(f"📌 Categorie forcee : {cat_name}")

    # Le nom affiche vient de la Bible, pas de ce qui a ete tape : « jean 3:16 »
    # doit produire « Jean 3:16 » sur l'image.
    #
    # Deux noms du fichier du bot ne peuvent PAS sortir tels quels : « Psaume »
    # est au singulier, et « Cantique Des Cantiqu » est tronque a 20 caracteres.
    # Ils iraient sur l'image ET dans l'URL du chapitre, qui serait cassee
    # (cahier §3.2). Le nom affiche est donc corrige ici.
    AFFICHAGE = {"Psaume": "Psaumes",
                 "Cantique Des Cantiqu": "Cantique des Cantiques"}
    affiche = AFFICHAGE.get(canon, canon)
    ref = f"{affiche} {ch}:{v1}" + (f"-{v2}" if v2 > v1 else "")
    return texte, ref, CATEGORIES[cat_name], cat_name


def telegram_du_creneau():
    """Le verset du soir (publish.yml, creneau=soir) ne va plus sur Telegram :
    BC (4 dec. 2026) veut 4 messages par jour sur le canal (verset du matin,
    priere du matin, Apprendre a lire la Bible, priere du soir). Les autres
    reseaux gardent tout."""
    if os.environ.get("CRENEAU", "").strip() == "soir":
        print("ℹ️  Telegram : pas de verset du soir (4 messages par jour)")
        return False
    return True


def verset_du_calendrier():
    """Reference prevue pour aujourd'hui (date UTC) et ce creneau (CRENEAU),
    ou None. Fichier absent ou illisible : None, la rotation continue."""
    creneau = os.environ.get("CRENEAU", "").strip()
    if not creneau or not os.path.exists("versets_calendrier.json"):
        return None
    try:
        cal = load_json("versets_calendrier.json")
    except Exception as e:
        print(f"⚠️  versets_calendrier.json illisible ({e}) : rotation habituelle")
        return None
    jour = datetime.datetime.utcnow().strftime("%Y-%m-%d")
    return (cal.get(jour) or {}).get(creneau)


def pick_verse(progress):
    hour_utc = datetime.datetime.utcnow().hour
    if FORCE_REF:
        # Publication manuelle : le vivier n'avance pas, la rotation reste
        # intacte pour les publications automatiques.
        texte, ref, cat, cat_name = verset_force(FORCE_REF)
        print(f"✋ Reference forcee : {ref}")
        return texte, ref, cat, cat_name, hour_utc
    # Versets des temps de l'annee (versets_calendrier.json, BC 4 dec. 2026) :
    # ce jour-la, ce creneau-la, le verset du calendrier remplace la rotation,
    # qui n'avance pas (meme regle que FORCE_REF).
    special = verset_du_calendrier()
    if special:
        texte, ref, cat, cat_name = verset_force(special)
        print(f"📅 Verset du calendrier : {ref}")
        return texte, ref, cat, cat_name, hour_utc
    # Usar categoria definida pelo publish.yml se disponível
    cat_name = os.environ.get("BOT_CATEGORY", "").strip()
    if cat_name and cat_name in CATEGORIES:
        print(f"📌 Catégorie forcée : {cat_name}")
    else:
        cat_name = HOUR_SCHEDULE.get(hour_utc)
        if cat_name is None:
            cat_name = HOUR_FALLBACK.get(hour_utc, "promise")
            print(f"⚠️  {hour_utc}h UTC hors créneau — fallback : {cat_name}")
        else:
            print(f"🕐 {hour_utc}h UTC → {cat_name}")
    # Regle de BC (14 nov. 2026) : jamais deux fois le meme verset dans la meme
    # serie (voir deja_publie.py). On avance dans le vivier jusqu'a un verset
    # jamais publie dans cette serie ; vivier epuise : listes des pages de theme
    # du site (THEMES_DE_SECOURS) ; plus rien : une autre serie qui a encore des
    # versets prend la place (decision de BC, meme jour).
    trouve = _trouver_verset(cat_name, progress)
    if trouve is None:
        for autre in CATEGORIES:
            if autre == cat_name:
                continue
            trouve = _trouver_verset(autre, progress)
            if trouve is not None:
                print(f"🔁 Série « {cat_name} » terminée : la série « {autre} » prend la place")
                print(f"::warning::Série {cat_name} : plus aucun verset jamais publié, remplacée par {autre}")
                cat_name = autre
                break
    if trouve is None:
        raise RuntimeError("Plus aucun verset jamais publié dans aucune série")
    cat = CATEGORIES[cat_name]
    book, ch, vstart, vend, raw_text = trouve
    raw_text = strip_rubric(raw_text)
    text = clean_text(raw_text)
    display_book = "Psaumes" if book == "Psaume" else book
    if vstart == vend:
        ref = f"{display_book} {ch}:{vstart}"
    else:
        ref = f"{display_book} {ch}:{vstart}-{vend}"
    return text, ref, cat, cat_name, hour_utc


# ---------------------------------------------------
# YOUTUBE
# ---------------------------------------------------
def post_to_youtube(video_path, ref, text, cat, cat_name, hour_utc):
    if not should_post("youtube"):
        print("⏭️  YouTube skip (filtro)")
        return
    if not YT_CLIENT_ID or not YT_CLIENT_SECRET or not YT_REFRESH_TOKEN:
        print("⚠️  Credentials YouTube manquants.")
        return
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        from google.auth.transport.requests import Request
        creds = Credentials(token=None, refresh_token=YT_REFRESH_TOKEN, client_id=YT_CLIENT_ID,
            client_secret=YT_CLIENT_SECRET, token_uri="https://oauth2.googleapis.com/token",
            scopes=None)
        creds.refresh(Request())
        youtube = build("youtube", "v3", credentials=creds)
        from youtube_garde import verifier_chaine
        verifier_chaine(youtube)
        title = build_yt_title(cat_name, cat, ref, hour_utc, text)
        chapter_url = parse_ref_to_chapter_url(ref)
        description = (f"« {text} »\n"
            f"— {ref} (LSG 1910)\n\n"
            f"{ref} en français — texte de la Bible Louis Segond 1910, domaine public.\n\n"
            f"📖 Lire le chapitre entier, gratuitement et sans compte :\n{chapter_url}\n"
            f"🔔 Un verset chaque jour.\n\n"
            f"🔗 {APP_URL}/liens\n\n"
            f"#LaBibleApp #Bible #VersetDuJour #ParoleDeDieu #LSG1910 #Shorts #{cat['tag'].lstrip('#')}")
        body = {"snippet": {"title": title, "description": description,
            "tags": ["Bible", "LaBible", "VersetDuJour", "LSG1910", "Shorts", "BibleFrancaise"], "categoryId": "22"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
        media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
        request = youtube.videos().insert(part="snippet,status", body=__import__("youtube_garde").hashtags_youtube(body), media_body=media)
        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                print(f"  ⏳ YouTube : {int(status.progress()*100)}%")
        video_id = response.get("id")
        print(f"✅ YouTube Short — https://youtube.com/shorts/{video_id}")
        import yt_playlists
        yt_playlists.ranger(youtube, video_id, yt_playlists.cle_pour_categorie(cat_name, hour_utc))
        import yt_themes
        yt_themes.ranger_reference(youtube, video_id, ref)
        import yt_commentaire
        yt_commentaire.commenter(youtube, video_id, chapter_url, ref=ref)

        # Vignette : le cadre choisi par YouTube est illisible a la taille
        # d'un resultat de recherche. On impose une vignette lisible.
        # Echec sans consequence : la video reste publiee.
        try:
            thumb = make_thumbnail(ref, cat_name, cat)
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(thumb, mimetype="image/png"),
            ).execute()
            print("✅ Vignette YouTube definie")
        except Exception as e:
            print(f"⚠️  Vignette non definie : {str(e)[:200]}")
    except Exception as e:
        signaler_echec("YouTube", f"{type(e).__name__} : {e}")


# ---------------------------------------------------
# PARABOLE VIDEO — vídeo longo 60-90s avec texte complet
# ---------------------------------------------------
def make_parabole_video(title, verses, progress=None):
    """
    verses = liste de tuples (ref, text)
    ex: [("Luc 15:11", "Un homme avait deux fils."), ("Luc 15:12", "...")]
    """
    W, H = 1080, 1920
    FPS = 30
    SECS_TITLE = 4      # secondes pour le titre
    SECS_FINAL = 4      # secondes pour le final
    # Temps de lecture selon la longueur du verset (25 nov. 2026, BC : laisser le
    # temps de lire) : 6 s au moins, ~2,8 mots par seconde au-dela.
    import bisect
    DURS = [max(6.0, 2.5 + len(t.split()) / 2.8) for _, t in verses]
    # Un Short YouTube ne depasse pas 3 min : on resserre si besoin (5 s au moins).
    if SECS_TITLE + sum(DURS) + SECS_FINAL > 170:
        k = (170 - SECS_TITLE - SECS_FINAL) / sum(DURS)
        DURS = [max(5.0, d * k) for d in DURS]
    DEBUTS = [sum(DURS[:i]) for i in range(len(DURS))]
    SOMME = sum(DURS)
    TOTAL = int(FPS * (SECS_TITLE + SOMME + SECS_FINAL))

    fp  = FONT_SERIF
    fpb = FONT_SERIF_BOLD
    BORDER, CARD_PAD = 100, 100
    MAX_TW = W - BORDER*2 - CARD_PAD*2

    REEL_PALETTES = [
        ((10, 14, 38),  (180, 148, 72),  (192, 158, 80),  (230, 228, 220), (160, 160, 175)),
        ((30,  8, 12),  (210, 155, 75),  (220, 168, 85),  (255, 245, 225), (170, 145, 115)),
        (( 8, 24, 16),  (130, 190, 110), (145, 205, 125), (235, 255, 235), (110, 155, 100)),
        ((22,  8, 40),  (195, 160, 75),  (210, 175, 88),  (250, 245, 255), (155, 135, 180)),
        ((10, 10, 10),  (195, 172,  95), (210, 187, 108), (250, 248, 235), (145, 135,  95)),
    ]
    seed = int(hashlib.md5(title.encode("utf-8")).hexdigest(), 16) % (2**31)
    BG, GOLD, GR, WHITE, SIL = REEL_PALETTES[seed % len(REEL_PALETTES)]

    def ease(t): t = max(0, min(1, t)); return t*t*(3-2*t)
    def blend(base, a, bg=BG):
        a = max(0, min(1, a))
        return tuple(int(bg[i] + (base[i]-bg[i])*a) for i in range(3))

    def draw_bg(draw):
        for y in range(0, H, 4):
            t2 = y/H
            draw.rectangle([(0, y), (W, min(y+4, H))],
                fill=tuple(max(0, int(BG[i]*(1-t2*0.25))) for i in range(3)))

    def wrap(draw, text, font, max_w):
        words = text.split()
        if not words: return [""]
        lines, current = [], words[0]
        for w in words[1:]:
            if w == '»' or (w and w[0] in '?!:;'):
                sep = '\u00a0' if (w == '»' or w[0] == ':') else '\u202f'
                current += sep + w
                continue
            test = current + " " + w
            if draw.textlength(test, font=font) <= max_w:
                current = test
            else:
                lines.append(current)
                current = w
        lines.append(current)
        # S'assurer que » est collé à la dernière ligne et non seul
        if len(lines) > 1 and lines[-1].strip() == '»':
            lines[-2] = lines[-2] + '\u00a0»'
            lines.pop()
        return lines

    def autosize_font(draw, text, max_w, max_h):
        for size in range(88, 32, -2):
            fv = ImageFont.truetype(fp, size)
            lines = wrap(draw, text, fv, max_w)
            lh = size + 20
            max_line_w = max(draw.textbbox((0,0), l, font=fv)[2] for l in lines)
            if max_line_w <= max_w and lh * len(lines) <= max_h:
                return fv, lines, lh
        fv = ImageFont.truetype(fp, 32)
        lines = wrap(draw, text, fv, max_w)
        return fv, lines, 52

    f_title_big = ImageFont.truetype(fpb, 96)
    f_sub       = ImageFont.truetype(fp,  36)
    f_ref       = ImageFont.truetype(fpb, 36)
    f_wm        = ImageFont.truetype(FONT_SANS, 28)
    max_text_h  = int((H - BORDER*2) * 0.65)

    os.makedirs("frames", exist_ok=True)

    for f in range(TOTAL):
        s = f / FPS
        img = Image.new("RGB", (W, H), BG)
        draw = ImageDraw.Draw(img)
        draw_bg(draw)

        draw.rounded_rectangle([BORDER, BORDER, W-BORDER, H-BORDER], radius=40, outline=blend(GOLD, 0.8), width=5)
        draw.rounded_rectangle([BORDER+10, BORDER+10, W-BORDER-10, H-BORDER-10], radius=34, outline=blend(GOLD, 0.25), width=1)

        title_end = SECS_TITLE

        if s < title_end:
            a = ease(s/0.8) if s < 0.8 else (ease((title_end-s)/0.5) if s > title_end-0.5 else 1.0)
            # Autosize titre
            for t_size in range(96, 48, -4):
                ft = ImageFont.truetype(fpb, t_size)
                t_lines = wrap(draw, title, ft, MAX_TW)
                t_lh = t_size + 18
                max_tw = max(draw.textbbox((0,0), l, font=ft)[2] for l in t_lines)
                if max_tw <= MAX_TW and t_lh * len(t_lines) <= 320:
                    break
            t_total = t_lh * len(t_lines)
            ty = H//2 - t_total//2 - 60
            for line in t_lines:
                bbox = draw.textbbox((0,0), line, font=ft)
                tw = bbox[2]-bbox[0]
                x = (W-tw)//2
                draw.text((x+2, ty+2), line, font=ft, fill=blend((0,0,0), a*0.5))
                draw.text((x, ty), line, font=ft, fill=blend(GOLD, a))
                ty += t_lh
            sub = "Les Paraboles de Jésus · LSG 1910"
            bbox2 = draw.textbbox((0,0), sub, font=f_sub)
            sw = bbox2[2]-bbox2[0]
            draw.line([((W-300)//2, H//2+90), ((W+300)//2, H//2+90)], fill=blend(GOLD, a*0.5), width=1)
            draw.text(((W-sw)//2, H//2+105), sub, font=f_sub, fill=blend(SIL, a*0.7))

        elif s < title_end + SOMME:
            verse_s = s - title_end
            verse_idx = min(bisect.bisect_right(DEBUTS, verse_s) - 1, len(verses)-1)
            local_s = verse_s - DEBUTS[verse_idx]
            D = DURS[verse_idx]
            a = ease(local_s/0.5) if local_s < 0.5 else (ease((D-local_s)/0.5) if local_s > D-0.5 else 1.0)

            ref_v, text_v = verses[verse_idx]
            num = f"{verse_idx+1}/{len(verses)}"
            draw.text((BORDER+CARD_PAD, BORDER+50), num, font=f_wm, fill=blend(SIL, a*0.5))

            text_q = f"« {text_v.rstrip('.')} »"
            fv, lines, lh = autosize_font(draw, text_q, MAX_TW, max_text_h)
            total_h = lh * len(lines)
            ty = BORDER + (H - BORDER*2)//2 - total_h//2 - 40

            for line in lines:
                bbox = draw.textbbox((0,0), line, font=fv)
                tw = bbox[2]-bbox[0]
                x = (W-tw)//2
                draw.text((x+2, ty+2), line, font=fv, fill=blend((0,0,0), a*0.6))
                draw.text((x, ty), line, font=fv, fill=blend(WHITE, a))
                ty += lh

            lx1, lx2 = BORDER+CARD_PAD, W-BORDER-CARD_PAD
            draw.line([(lx1, H-250), (lx2, H-250)], fill=blend(GOLD, a*0.8), width=2)
            draw.text((lx1, H-230), ref_v, font=f_ref, fill=blend(GR, a))
            draw.text((lx1, H-185), "LSG 1910", font=f_wm, fill=blend(SIL, a*0.85))
            wbbox = draw.textbbox((0,0), WATERMARK, font=f_wm)
            draw.text((lx2-(wbbox[2]-wbbox[0]), H-185), WATERMARK, font=f_wm, fill=blend(SIL, a*0.85))

        else:
            final_s = s - title_end - SOMME
            a = ease(final_s/0.8) if final_s < 0.8 else 1.0
            msg = "Lisez la Bible complète"
            bbox3 = draw.textbbox((0,0), msg, font=f_sub)
            tw3 = bbox3[2]-bbox3[0]
            draw.text(((W-tw3)//2, H//2-100), msg, font=f_sub, fill=blend(SIL, a*0.8))
            app = "LaBible.app"
            bbox4 = draw.textbbox((0,0), app, font=f_title_big)
            tw4 = bbox4[2]-bbox4[0]
            draw.text(((W-tw4)//2+2, H//2+2), app, font=f_title_big, fill=blend((0,0,0), a*0.5))
            draw.text(((W-tw4)//2, H//2), app, font=f_title_big, fill=blend(GOLD, a))
            sub2 = "Gratuit · Sans publicité · LSG 1910"
            bbox5 = draw.textbbox((0,0), sub2, font=f_wm)
            sw2 = bbox5[2]-bbox5[0]
            draw.text(((W-sw2)//2, H//2+120), sub2, font=f_wm, fill=blend(SIL, a*0.6))

        img.save(f"frames/frame_{f:04d}.png")

    output_path = "parabole.mp4"
    import glob, shutil
    music_file = pick_music(progress)
    if music_file:
        print(f"🎵 {music_file}")
        subprocess.run(['ffmpeg', '-framerate', '30', '-i', 'frames/frame_%04d.png',
            '-ss', '2', '-i', music_file,
            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20',
            '-c:a', 'aac', '-b:a', '192k', '-shortest', output_path, '-y'], capture_output=True)
    else:
        subprocess.run(['ffmpeg', '-framerate', '30', '-i', 'frames/frame_%04d.png',
            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20',
            output_path, '-y'], capture_output=True)
    shutil.rmtree("frames", ignore_errors=True)
    print(f"✅ Parabole vidéo : {output_path}")
    return output_path


def pick_parabole(progress):
    """Charge la prochaine parabole depuis paraboles_curated.json"""
    paraboles_file = "paraboles_curated.json"
    arr = load_json(paraboles_file)
    index = progress.get("i_parabole", 0)
    if index >= len(arr):
        # Serie terminee (25 nov. 2026) : jamais deux fois la meme parabole.
        print("::notice::Toutes les paraboles sont publiées : rien à faire")
        sys.exit(0)
    parabole = arr[index]
    progress["i_parabole"] = index + 1
    return parabole


def main_parabole():
    progress = load_json(PROGRESS_FILE)
    parabole = pick_parabole(progress)
    title = parabole["title"]
    # Le texte est TOUJOURS lu dans bible/lsg1910.json, jamais celui recopie dans
    # paraboles_curated.json (regle du cahier, §3.2).
    # Toute la plage « ref_range », sans verset saute : une parabole se lit entiere.
    verses = []
    m = re.match(r"^(.+?)\s+(\d+):(\d+)(?:-(\d+))?$", parabole.get("ref_range", ""))
    if m:
        livre, ch = m.group(1), int(m.group(2))
        for n in range(int(m.group(3)), int(m.group(4) or m.group(3)) + 1):
            verses.append((f"{livre} {ch}:{n}", clean_text(strip_rubric(load_verse(livre, ch, n)))))
    else:
        for v in parabole["verses"]:
            mv = re.match(r"^(.+?)\s+(\d+):(\d+)$", v["ref"])
            verses.append((v["ref"], clean_text(strip_rubric(load_verse(mv.group(1), int(mv.group(2)), int(mv.group(3)))))))
    print(f"📖 Parabole — {title} ({len(verses)} versets)")

    video = make_parabole_video(title, verses, progress)

    # Caption court pour Telegram/Instagram
    first_ref = verses[0][0] if verses else ""
    parabole_url = parse_ref_to_chapter_url(first_ref)
    caption = (f"✝️ <b>{title}</b>\n{first_ref}\n\n"
               f"{_rotate(TG_CLOSERS, first_ref + title)}\n📖 {parabole_url}\n\n"
               f"#LaBibleApp #LSG1910 #ParaboleDeJésus")
    publier("Telegram", send_video, video, caption, first_ref)

    # Publier sur les plateformes
    cat = CATEGORIES["jesus"]
    # Les Reels Facebook s'arretent a 90 s : une parabole plus longue y part en
    # lien vers la video YouTube (comme la Bible audio), apres l'envoi YouTube.
    longue = duree_media(video) > 90
    if not longue:
        publier("Facebook reel", post_reel_to_facebook, video, title, verses[0][1] if verses else "", cat, "jesus")
    publier("Instagram reel", post_reel_to_instagram, video, title, verses[0][1] if verses else "", cat, "jesus")

    # YouTube — titre avec référence
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        from google.auth.transport.requests import Request
        if not should_post("youtube"):
            print("⏭️  YouTube parabole skip (filtro)")
        elif not (YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN):
            signaler_echec("YouTube parabole", "identifiants OAuth YouTube vides ou absents")
        else:
            creds = Credentials(token=None, refresh_token=YT_REFRESH_TOKEN, client_id=YT_CLIENT_ID,
                client_secret=YT_CLIENT_SECRET, token_uri="https://oauth2.googleapis.com/token",
                scopes=None)
            creds.refresh(Request())
            youtube = build("youtube", "v3", credentials=creds)
            from youtube_garde import verifier_chaine
            verifier_chaine(youtube)
            ref_range = parabole.get("ref_range", verses[0][0] if verses else "")
            yt_title = f"✝️ {title} | {ref_range} | Bible LSG1910"[:100]
            _ref0 = verses[0][0] if verses else ""
            _txt0 = verses[0][1] if verses else ""
            description = (f"✝️ {title}\n\n"
                + "\n".join([f"{r} : {t}" for r, t in verses])
                + f"\n\n📖 Lire le passage complet : {parabole_url}\n"
                + f"🔔 Abonnez-vous pour plus de paraboles 🙏\n\n"
                + f"🔗 {APP_URL}/liens\n\n"
                + f"#LaBibleApp #Bible #ParaboleDeJésus #Jésus #LSG1910")
            body = {"snippet": {"title": yt_title, "description": description,
                "tags": ["Bible", "Parabole", "Jésus", "LSG1910", "BibleFrancaise"], "categoryId": "22"},
                "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
            media = MediaFileUpload(video, mimetype="video/mp4", resumable=True)
            request = youtube.videos().insert(part="snippet,status", body=__import__("youtube_garde").hashtags_youtube(body), media_body=media)
            response = None
            while response is None:
                status, response = request.next_chunk()
                if status:
                    print(f"  ⏳ YouTube : {int(status.progress()*100)}%")
            print(f"✅ YouTube publié — https://youtube.com/watch?v={response.get('id')}")
            import yt_playlists
            yt_playlists.ranger(youtube, response.get('id'), "parabole")
            if longue:
                publier("Facebook parabole", post_lien_facebook,
                        f"✝️ {title}\n{ref_range}\n\nLa parabole lue dans la Bible Louis Segond 1910.\n"
                        f"📖 {parabole_url}", f"https://youtube.com/watch?v={response.get('id')}")
    except Exception as e:
        signaler_echec("YouTube parabole", f"{type(e).__name__} : {e}")

    save_json(PROGRESS_FILE, progress)
    print("✅ Terminé (parabole).")
    finaliser("parabole")


# ---------------------------------------------------
# MAIN
# ---------------------------------------------------
def envoyer_dailymotion_verset(video, ref, text, cat, cat_name, hour_utc):
    """Verset du matin seulement sur Dailymotion (BC, 21 dec. 2026)."""
    if os.environ.get("CRENEAU") != "matin":
        return
    import dailymotion
    if not dailymotion.actif():
        return
    chapter_url = parse_ref_to_chapter_url(ref)
    description = (f"« {text} »\n{ref}, Bible Louis Segond 1910.\n\n"
                   f"📖 Lire le chapitre entier, gratuitement et sans compte : {chapter_url}\n"
                   f"📱 La Bible gratuite, sans publicité : {APP_URL}")
    import yt_playlists
    nom = yt_playlists.PLAYLISTS.get(yt_playlists.cle_pour_categorie(cat_name, hour_utc))
    publier("Dailymotion", dailymotion.envoyer, video, build_yt_title(cat_name, cat, ref, hour_utc, text),
            description, ["Bible", "verset du jour", "Parole de Dieu", "Louis Segond", "LSG1910",
                          cat["tag"].lstrip("#")], nom)


def main():
    progress = load_json(PROGRESS_FILE)
    text, ref, cat, cat_name, hour_utc = pick_verse(progress)
    print(f"📖 Image — {ref} [{cat_name}]")
    img = make_image(text, ref, cat_name)
    chapter_url = parse_ref_to_chapter_url(ref)
    caption = telegram_caption(ref, text, cat, cat_name, chapter_url)
    if telegram_du_creneau():
        publier("Telegram", send_photo, img, caption, ref)
    publier("Facebook", post_to_facebook, img, ref, text, cat, cat_name)
    # Instagram : toujours un reel — les images fixes n'ont quasiment aucune portée sur IG,
    # alors que les reels sont distribués bien plus largement.
    #
    # YouTube recoit LE MEME reel. Auparavant la video etait produite ici puis
    # jetee apres Instagram : les jours ou la categorie sortait en image,
    # YouTube ne recevait rien du tout. La video est deja calculee, l'envoi ne
    # coute donc qu'un upload.
    if should_post("instagram") or should_post("youtube"):
        if not os.path.exists("logo.png"):
            try:
                r = requests.get("https://labible.app/icons/icon-512x512.png", timeout=10)
                if r.status_code == 200:
                    with open("logo.png", "wb") as f:
                        f.write(r.content)
            except Exception as e:
                print(f"⚠️ Logo : {e}")
        video_ig = make_reel_video(text, ref, progress, cat_name)
        # test TikTok (BC, 15 dec. 2026) : version courte, canal prive seulement
        __import__("tiktok_court").envoyer(text, ref, cat_name)
        publier("Instagram reel", post_reel_to_instagram, video_ig, ref, text, cat, cat_name)
        publier("YouTube", post_to_youtube, video_ig, ref, text, cat, cat_name, hour_utc)
        envoyer_dailymotion_verset(video_ig, ref, text, cat, cat_name, hour_utc)
    publier("Pinterest", post_to_pinterest, img, ref, text, cat, cat_name)
    publier("Threads", post_to_threads, img, ref, text, cat, cat_name)
    # La progression avance des lors que le verset est sorti quelque part.
    # Elle etait la derniere ligne : une plateforme qui tombait laissait le
    # verset "non utilise", et il ressortait sur celles qui l'avaient deja eu.
    save_json(PROGRESS_FILE, progress)
    noter_publication(cat_name, ref)
    print("✅ Terminé (image).")
    finaliser("image")


def main_reel():
    progress = load_json(PROGRESS_FILE)
    text, ref, cat, cat_name, hour_utc = pick_verse(progress)
    print(f"🎬 Reel — {ref} [{cat_name}]")
    if not os.path.exists("logo.png"):
        try:
            r = requests.get("https://labible.app/icons/icon-512x512.png", timeout=10)
            if r.status_code == 200:
                with open("logo.png", "wb") as f:
                    f.write(r.content)
        except Exception as e:
            print(f"⚠️ Logo : {e}")
    video = make_reel_video(text, ref, progress, cat_name)
    # test TikTok (BC, 15 dec. 2026) : version courte, canal prive seulement
    __import__("tiktok_court").envoyer(text, ref, cat_name)
    chapter_url = parse_ref_to_chapter_url(ref)
    caption = telegram_caption(ref, text, cat, cat_name, chapter_url)
    if telegram_du_creneau():
        publier("Telegram", send_video, video, caption, ref)
    publier("Facebook reel", post_reel_to_facebook, video, ref, text, cat, cat_name)
    publier("Instagram reel", post_reel_to_instagram, video, ref, text, cat, cat_name)
    publier("YouTube", post_to_youtube, video, ref, text, cat, cat_name, hour_utc)
    envoyer_dailymotion_verset(video, ref, text, cat, cat_name, hour_utc)
    publier("Threads reel", post_reel_to_threads, video, ref, text, cat, cat_name)
    save_json(PROGRESS_FILE, progress)
    noter_publication(cat_name, ref)
    print("✅ Terminé (reel).")
    finaliser("reel")


if __name__ == "__main__":
    import sys
    _mode = sys.argv[1] if len(sys.argv) > 1 else "image"
    try:
        if _mode == "reel":
            main_reel()
        elif _mode == "parabole":
            main_parabole()
        else:
            main()
    except SystemExit:
        # finaliser() : l'alerte est deja partie, on laisse le code 1 sortir.
        raise
    except Exception as _e:
        # Panne franche a mi-parcours. On note l'echec et on laisse
        # l'exception monter : le run devient rouge et le
        # traceback complet reste dans le journal GitHub.
        traceback.print_exc()
        signaler_echec(f"Run interrompu ({_mode})", f"{type(_e).__name__} : {_e}")
        raise

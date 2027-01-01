"""
priere_short.py : Shorts « Prière du matin » et « Prière du soir ».

Decision de BC (4 dec. 2026) : des prieres de la Bible seulement, lues telles
qu'elles sont dans la LSG 1910, rien d'invente. Deux Shorts par jour : un au
lever du jour, un avant de dormir. Meme ambiance que les longues prieres :
lever du soleil, oiseaux et vent, riviere le matin ; soir et nuit, grillons et
riviere le soir. Tout tres doux sous la voix.

Usage :
  python priere_short.py matin            -> prochaine priere du matin, publiee
  python priere_short.py soir --essai     -> rendu seul (echantillons/), rien publie
  python priere_short.py theme            -> priere du jour par theme (protection, delivrance...)

La liste est dans prieres_courtes.json ; la progression (progress_prieres_courtes.json)
n'avance qu'apres la publication. Aucune priere ne se repete : arrivee au bout, la
liste ne recommence pas (alerte par e-mail, il faut l'allonger).
"""
import hashlib
import json
import os
import re
import subprocess
import sys

from PIL import Image, ImageDraw

import lire_comprendre as lc
import compilation_audio as ca

W, H = 1080, 1920
LISTE = "prieres_courtes.json"
PROGRES = "progress_prieres_courtes.json"
REGISTRE = "prieres_courtes_publies.json"
SORTIE = "echantillons"
# pluie sous une priere : plus loin et plus douce que celle des Shorts « pour dormir »
PLUIE_PRIERE = "lowpass=f=3000,volume=0.15"

MOMENTS = {
    "matin": {
        "titre": "PRIÈRE DU MATIN", "nom": "Prière du matin", "emoji": "🙏",
        # fonds verifies en 9:16 (BC, 4 dec.) : sans la foret (tronc au centre)
        # BC, 9 dec. 2026 : plus de fonds et de sons selon le moment du jour, jamais
        # agressifs ; chaque fond a ses sons (oiseaux le matin, eau, pluie le soir)
        "fonds": [("aube-plage", ["oiseaux-vent", "riviere"]), ("ruisseau-rayons", ["oiseaux", "riviere"]),
                  ("aube-brouillard", ["oiseaux-vent"]), ("perce-neige", ["oiseaux", "riviere"]),
                  ("aube-nuages", ["oiseaux-vent"]), ("ruisseau-foret", ["oiseaux", "foret"]),
                  ("aube-montagnes", ["oiseaux-vent"]), ("brume-matin", ["oiseaux"])],
        "ambiance": ["oiseaux-vent", "riviere"], "voile": 95,
        "hashtags": "#PrièreDuMatin #Prière #Bible #LouisSegond #ParoleDeDieu",
        "tags": ["prière du matin", "prière", "prière biblique", "psaumes"],
    },
    "soir": {
        "titre": "PRIÈRE DU SOIR", "nom": "Prière du soir", "emoji": "🌙",
        # sans le lac a la lune (lune coupee en 9:16) ni le ciel du soir (lumieres de ville)
        "fonds": [("soir-reflet", ["grillons", "riviere"]), ("pluie-sombre", ["pluie"]),
                  ("soir-nuages", ["grillons"]), ("soir-lac-arbres", ["grillons", "riviere"]),
                  ("pluie-lierre", ["pluie"])],
        "ambiance": ["grillons", "riviere"], "voile": 135,
        "hashtags": "#PrièreDuSoir #Prière #Bible #LouisSegond #ParoleDeDieu",
        "tags": ["prière du soir", "prière avant de dormir", "prière", "prière biblique"],
    },
}

# Prieres par theme (BC, 4 dec. 2026 : « esses é para shorts ») : un Short par jour
# a midi, les themes tournent ; chacun a sa liste dans prieres_courtes.json["themes"].
THEMES = {
    "protection": ("PRIÈRE DE PROTECTION", "Prière de protection", "🛡️", "#PrièreDeProtection"),
    "delivrance": ("PRIÈRE DE DÉLIVRANCE", "Prière de délivrance", "🙏", "#PrièreDeDélivrance"),
    "paix": ("PRIÈRE POUR LA PAIX", "Prière pour la paix", "🕊️", "#PrièrePourLaPaix"),
    "louange": ("PRIÈRE DE LOUANGE", "Prière de louange", "🙌", "#Louange"),
    "confiance": ("PRIÈRE DE CONFIANCE", "Prière de confiance", "🙏", "#Confiance"),
    # BC, 21 dec. 2026 : « separa sempre os temas de prière » ; l'intercession
    # (prier pour d'autres) et la benediction ont leur propre theme.
    "intercession": ("PRIÈRE D'INTERCESSION", "Prière d'intercession", "🙏", "#Intercession"),
    "benediction": ("BÉNÉDICTION", "Bénédiction", "✨", "#Bénédiction"),
}
ORDRE_THEMES = ["protection", "delivrance", "paix", "louange", "confiance"]
ANCRE_PROTECTION = 6        # progress_prieres_courtes.json["theme"] le 11 dec. 2026
# Rang a partir duquel intercession et benediction s'intercalent (une apres deux
# prieres des autres themes) ; les rangs deja publies ne bougent pas.
ANCRE_NOUVEAUX = 17
ANCRE_QUOTIDIEN = 22        # rang du 27 dec. 2026 : la protection chaque jour
NOUVEAUX_THEMES = ["intercession", "benediction"]
# Rang deja publie dont le theme a ete corrige (Jean 17:11-13, publie le 21 dec.
# comme « protection », supprime et republie comme intercession a la demande de BC).
THEME_CORRIGE = {16: "intercession"}


def moment_theme(theme):
    titre, nom, emoji, tag = THEMES[theme]
    return {
        "titre": titre, "nom": nom, "emoji": emoji, "theme": theme,
        "fonds": [("ruisseau-vert", ["riviere", "oiseaux"]), ("pluie-feuille", ["pluie"]),
                  ("ruisseau-calme", ["riviere"]), ("etang-automne", ["foret"]),
                  ("cascade-douce", ["riviere"]), ("pluie-branches", ["pluie"]),
                  ("ruisseau-mousse", ["riviere", "foret"]), ("eau-feuilles", ["riviere"]),
                  ("aube-brouillard", ["oiseaux-vent"])],
        "ambiance": ["oiseaux-vent", "riviere"], "voile": 110,
        "hashtags": f"{tag} #Prière #Bible #LouisSegond #ParoleDeDieu",
        "tags": [nom.lower(), "prière", "prière biblique", "psaumes"],
    }


def charger(chemin, defaut):
    return json.load(open(chemin, encoding="utf-8")) if os.path.exists(chemin) else defaut


def calque(m, ref, texte, debut=True, fin=True):
    """Voile, « PRIÈRE DU MATIN » en haut, la priere au centre, la reference et
    LaBible.app dessous. Rien dans les 380 px du bas ni dans les 150 px de droite."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, m["voile"]))
    d = ImageDraw.Draw(im)
    # marges egales a gauche et a droite (150 px, la colonne des boutons) :
    # le texte est centre sur l'ecran (BC, 4 dec. 2026)
    gauche, larg = 150, W - 300
    centre = W // 2
    f_titre = lc.police(lc.SANS_GRAS, 40)
    # titre long (une question « Comment prier ? ») : deux lignes equilibrees
    mots = m["titre"].split()
    if d.textlength(m["titre"], font=f_titre) <= larg or len(mots) < 2:
        lignes_titre = [m["titre"]]
    else:
        coupe = min(range(1, len(mots)), key=lambda i: abs(
            d.textlength(" ".join(mots[:i]), font=f_titre)
            - d.textlength(" ".join(mots[i:]), font=f_titre)))
        lignes_titre = [" ".join(mots[:coupe]), " ".join(mots[coupe:])]
    yt = 300 - 50 * (len(lignes_titre) - 1)
    for lt in lignes_titre:
        tw = d.textlength(lt, font=f_titre)
        lc.ombre(d, (centre - tw / 2, yt), lt, f_titre, lc.OR)
        yt += 50
    d.line([(centre - 60, 365), (centre + 60, 365)], fill=lc.OR, width=3)
    # la priere : la plus grande taille qui tient entre 440 et 1380 px
    # espaces insecables avant ; : ! ? » et apres « : la ponctuation ne commence
    # jamais une ligne (affichage seulement, le texte LSG ne change pas)
    import re
    # (« ¤ » colle les mots pendant la coupe : split() coupe aussi les insecables)
    entoure = ("« " if debut else "") + texte + (" »" if fin else "")
    affiche = re.sub(r"\s([;:!?»…])", "¤\\1", entoure).replace("« ", "«¤")
    for taille in range(84, 38, -2):
        f = lc.police(lc.SERIF, taille)
        lignes = [l.replace("¤", " ") for l in lc.lignes_simples(d, affiche, f, larg)]
        haut = len(lignes) * int(taille * 1.32)
        if haut <= 900:
            break
    y = 440 + (940 - haut) // 2
    for l in lignes:
        lw = d.textlength(l, font=f)
        lc.ombre(d, (centre - lw / 2, y), l, f, lc.BLANC)
        y += int(taille * 1.32)
    f_ref = lc.police(lc.SERIF_IT, 46)
    rw = d.textlength(ref, font=f_ref)
    lc.ombre(d, (centre - rw / 2, y + 30), ref, f_ref, lc.OR)
    f_app = lc.police(lc.SANS, 30)
    marque = "LaBible.app · Bible Louis Segond 1910"
    aw = d.textlength(marque, font=f_app)
    lc.ombre(d, (centre - aw / 2, H - lc.ZONE_BAS - 70), marque, f_app, lc.BLANC, 2)
    return im


# Couleur du ciel etoile (les palettes des Shorts de versets) : moment ou theme.
CIEL = {
    "matin": "proverbe", "soir": "psaume", "dormir": "psaume",
    "comment-prier": "jesus", "royaume": "prophetie",
    "protection": "protection", "delivrance": "prophetie", "paix": "jesus", "louange": "proverbe",
    "confiance": "promise", "intercession": "jesus", "benediction": "promise",
}


def fond_etoile(rang, dossier, ciel="soir"):
    """Visuel 2027 (BC, 31 dec. 2026 et 1er janv. 2027 : « aplica para todos os outros ») :
    toutes les prieres sous le ciel etoile. Un ciel different a chaque priere."""
    import reel_scene as rs
    import thematic_meditation as tm
    pal = tm.THEMES[rs.PALETTE_DOUCE[CIEL.get(ciel, "psaume")]]["palette"]
    seed = 1000 + rang + 100000 * sorted(CIEL).index(ciel if ciel in CIEL else "soir")
    image, brill = rs.ciel_etoile(pal[0], pal[1], pal[2], seed, zone=(130, W - 130, 270, 1560))
    return rs.boucle_etoiles(image, brill, os.path.join(dossier, "fond_etoile.mp4"))


def telecharger(url, chemin):
    import requests
    r = requests.get(url, timeout=180, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    open(chemin, "wb").write(r.content)
    return chemin


def pages(texte, maxi=230):
    """Decoupe la priere (texte LSG deja mis en forme) en pages lisibles d'un
    coup, aux fins de phrase ou de membre de phrase ; chaque page est lue a part,
    pour que l'ecran suive exactement la voix."""
    import re
    bruts = re.split(r"(?<=[.!?;:])\s+", texte.strip())
    # 10 dec. 2026 (BC : « le Père est separe de la priere et crie tres fort ») :
    # un morceau qui annonce une parole (« dites : ») ou un mot seul (« Père ! »)
    # reste colle a ce qui suit : jamais en fin de page, la voix le dit dans la phrase
    morceaux, dernier = [], ""
    for mo in bruts:
        if morceaux and (dernier.endswith(":") or len(dernier.split()) < 3):
            morceaux[-1] += " " + mo
        else:
            morceaux.append(mo)
        dernier = mo
    out, cur = [], ""
    for mo in morceaux:
        if cur and len(cur) + 1 + len(mo) > maxi:
            out.append(cur)
            cur = mo
        else:
            cur = f"{cur} {mo}".strip()
    if cur:
        out.append(cur)
    # une derniere page de quelques mots rejoint la precedente si elle tient encore
    if len(out) > 1 and len(out[-1]) < 60 and len(out[-2]) + len(out[-1]) < maxi * 1.3:
        out[-2:] = [out[-2] + " " + out[-1]]
    return out


# BC, 15 dec. 2026 : pour les prieres de prieres_contexte.json, la video commence
# aux premiers mots de la priere ; le recit qui l'introduit (« Asa invoqua
# l'Eternel, son Dieu, et dit : ») n'est pas lu. La legende dit qui prie et a
# quel moment, puis quand la prier. Le texte LSG n'est pas change : on lit la
# meme priere, a partir de ses premiers mots.
CONTEXTE = "prieres_contexte.json"
_INTRO = re.compile(r"\b(dit|dirent|disant|disait|disaient|répondit|pria|devez prier|fit cette prière)\b[^:]{0,60}:\s*")


def contexte(ref):
    """[qui et quand, quand la prier] ou None."""
    c = charger(CONTEXTE, {}).get(ref)
    return c if isinstance(c, list) and len(c) == 2 else None


def separer(texte, ref):
    """(debut narratif, priere). Hors de prieres_contexte.json : ("", texte)."""
    if not contexte(ref) or ref.startswith(("Psaume", "Psaumes")):
        return "", texte                         # un Psaume se lit en entier
    m = _INTRO.search(texte)
    if m and m.start() < 220 and m.end() < len(texte) - 20:
        return texte[:m.end()].strip(), texte[m.end():].strip()
    return "", texte                             # pas de recit : legende seule


def produire(moment, rang, ref, m=None, tiktok=False):
    m = m or MOMENTS[moment]
    dossier = os.path.join("travail_prieres", f"{moment}_{rang}")
    os.makedirs(dossier, exist_ok=True)
    texte = lc.verset(ref)                       # LSG 1910, mis en forme par clean_text
    intro, texte = separer(texte, ref)
    lc.choisir_voix(dossier)
    ca.HEYGEN_VITESSE = 0.85                     # une priere se dit lentement
    avant, entre, apres = 1.5, 0.6, m.get("apres", 3.5)
    if tiktok:                                   # TikTok : la voix des la premiere seconde,
        avant, apres = 0.3, 0.8                  # fin sur le dernier mot (BC, 15 dec. 2026)
    morceaux = pages(texte)
    import numpy as np
    sons, debuts, t = [], [], avant
    for k, page in enumerate(morceaux):
        # nom tire du texte : la version TikTok reprend les memes pages sans
        # nouvelle synthese (HeyGen garde le fichier deja fait)
        sig = lc.voix(page, os.path.join(dossier, "voix_" + hashlib.md5(page.encode("utf-8")).hexdigest()[:10]))
        debuts.append(t)
        sons.append(sig)
        t += len(sig) / lc.pm.SR + entre
    silence = np.zeros(int(lc.pm.SR * entre), dtype=np.float32)
    voix = np.concatenate([x for sig in sons for x in (sig, silence)])
    wav = os.path.join(dossier, "voix_tiktok.wav" if tiktok else "voix.wav")
    lc.ecrire_wav(voix, wav)
    total = avant + len(voix) / lc.pm.SR + apres
    # Au-dela de 90 s, Facebook recoit le lien YouTube (publier_episode, 25 dec.
    # 2026) ; un Short YouTube dure 3 minutes au plus.
    if total > 175:
        raise ValueError(f"{ref} : {total:.0f} s, trop long pour un Short (video longue)")

    cle = m["fonds"][rang % len(m["fonds"])]
    sons_fond = m["ambiance"]
    if isinstance(cle, tuple):                   # (fond, sons de ce fond)
        cle, sons_fond = cle
    fond = None
    try:
        fond = fond_etoile(rang, dossier, moment if moment in CIEL else m.get("theme", "soir"))
        # les sons de la nature restent ; pas de pluie sous un ciel degage (sauf « pour dormir »)
        cle, m = "ciel étoilé", dict(m, voile=0)
        sons_fond = ["grillons", "riviere"] if moment == "soir" else (
            [x for x in sons_fond if x != "pluie"] or ([] if m.get("pluie") else ["riviere"]))
    except Exception as e:
        print(f"::warning::{m.get('nom', moment)} : ciel étoilé en panne ({type(e).__name__} : {e}), fond nature")
    if fond is None:
        fond = telecharger(ca.NATURE_VIDEOS[cle], os.path.join(dossier, "fond.mp4"))
    pngs = []
    for k, page in enumerate(morceaux):
        png = os.path.join(dossier, f"calque_{k}.png")
        # derniere page : la reference ; avant : la reference avec « … » de suite
        calque(m, ref, page, debut=(k == 0), fin=(k == len(morceaux) - 1)).save(png)
        pngs.append(png)
    musique = lc.musique({"musique": "013_Another_August.mp3", "volume_musique": 0.10},
                         dossier, total)
    sons_nature = ca.ambiances([x for x in sons_fond if x != "pluie"], dossier)
    if m.get("pluie") or "pluie" in sons_fond:        # « pour dormir » (shorts_dormir.py) ou fond de pluie
        pluie = ca.pluie_enregistree(dossier)
        if pluie:
            sons_nature.append((pluie, ca.PLUIE_FILTRE if m.get("pluie") else PLUIE_PRIERE))
    fin_png = None
    if m.get("fin") and not tiktok:              # carton de fin, pendant les dernieres secondes
        fin_png = os.path.join(dossier, "fin.png")
        m["fin"]().save(fin_png)

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-stream_loop", "-1", "-i", fond]
    for png in pngs:
        cmd += ["-i", png]
    if fin_png:                                  # image en boucle : le fondu a besoin d'images
        cmd += ["-loop", "1", "-t", f"{total:.3f}", "-i", fin_png]
    cmd += ["-i", wav]
    iw = 1 + len(pngs) + (1 if fin_png else 0)
    t_fin = total - apres + 0.4                  # le carton de fin remplace la derniere page
    fc = f"[0:v]scale=-2:{H},crop={W}:{H},setsar=1,fps=30,trim=duration={total:.3f}[v0]"
    for k in range(len(pngs)):
        de = 0 if k == 0 else debuts[k] - entre / 2
        a = (t_fin if fin_png else total) if k == len(pngs) - 1 else debuts[k + 1] - entre / 2
        fc += f";[v{k}][{k + 1}:v]overlay=0:0:enable='between(t,{de:.3f},{a:.3f})'[v{k + 1}]"
    dernier = f"v{len(pngs)}"
    if fin_png:
        fc += (f";[{len(pngs) + 1}:v]format=rgba,fade=t=in:st={t_fin:.3f}:d=0.8:alpha=1[fin]"
               f";[{dernier}][fin]overlay=0:0:enable='gte(t,{t_fin:.3f})'[vf]")
        dernier = "vf"
    fondus = "null" if tiktok else f"fade=t=in:d=1,fade=t=out:st={total - 1.2:.3f}:d=1.2"
    fc += (f";[{dernier}]{fondus}[v]"
           f";[{iw}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
           f"adelay={int(avant * 1000)}:all=1,apad=whole_dur={total:.3f}[voix]")
    mix = ["[voix]"]
    if musique:
        cmd += ["-i", musique]
        fc += f";[{cmd.count('-i') - 1}:a]anull[mus]"
        mix.append("[mus]")
    for k, (f, filtre) in enumerate(sons_nature):
        cmd += ["-stream_loop", "-1", "-i", f]
        fc += (f";[{cmd.count('-i') - 1}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
               f"{filtre},atrim=duration={total:.3f},"
               + (f"afade=t=out:st={total - 0.5:.3f}:d=0.5[amb{k}]" if tiktok else
                f"afade=t=in:d=2,afade=t=out:st={total - 2.5:.3f}:d=2.5[amb{k}]"))
        mix.append(f"[amb{k}]")
    fc += f";{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0[a]"
    os.makedirs(SORTIE, exist_ok=True)
    sortie = os.path.join(SORTIE, f"priere_{moment}_{rang:03d}" + ("_tiktok" if tiktok else "") + ".mp4")
    cmd += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            # 11 dec. 2026 : un fond d'eau tres detaille a donne 50 Mo et Telegram
            # (bot : 50 Mo maximum) a refuse ; plafond de debit = moins de 40 Mo
            "-maxrate", "6M", "-bufsize", "12M", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", sortie]
    subprocess.run(cmd, check=True)
    print(f"✅ {sortie} ({total:.1f} s, {len(morceaux)} page(s), fond {cle})")
    return sortie, texte


def tete_legende(ref):
    """Les deux lignes de contexte en tete de legende, ou ""."""
    c = contexte(ref)
    return "\n".join(x for x in c if x) + "\n\n" if c else ""


def envoyer_tiktok(moment, rang, ref, m=None, envoyer=True, hashtags=None):
    """Version TikTok vers le canal prive (test, BC 15 dec. 2026). Jamais bloquant."""
    m = m or MOMENTS[moment]
    try:
        video, _ = produire(moment, rang, ref, m, tiktok=True)
        if not envoyer:
            return video
        import tiktok_court
        leg = tete_legende(ref) + f"{ref} (LSG 1910)\n\n" + (hashtags or m["hashtags"])   # prete a coller
        tiktok_court.envoyer_fichier(video, leg)
        return video
    except Exception as e:
        print(f"::warning::Version TikTok de la prière en panne ({type(e).__name__} : {e})")


def episode(moment, rang, ref, texte, m=None):
    """La meme forme qu'un episode de lire_comprendre, pour publier pareil."""
    m = m or MOMENTS[moment]
    return {
        # la reference dans l'identifiant : un rang ne designe pas toujours la meme
        # priere quand une liste change (4 dec. 2026)
        "id": f"priere-{moment}-{rang:03d}-" + "".join(c if c.isalnum() else "-" for c in ref.lower()),
        "nom_serie": m["nom"], "reference_finale": ref,
        "playlist": "prieres", "registre": REGISTRE,
        # Telegram : la priere du matin et celle du soir, pas celle du theme (BC,
        # 4 dec. 2026 : 4 messages par jour ; les autres reseaux gardent tout)
        # BC, 11 dec. 2026 : la priere de protection aussi, pour la reprendre a la
        # main sur TikTok
        "telegram": False,      # BC, 31 dec. 2026 : le canal ne garde que le verset du matin et une information par semaine (reprise_reseau reste possible)
        "tiktok": moment not in ("matin", "soir", "theme-protection"),   # version TikTok propre
        "publication": {
            "titre_youtube": f"{m['nom']} {m['emoji']} | {ref} | Bible LSG 1910",
            "texte": tete_legende(ref) + f"« {texte} »\n\n{ref}, Bible Louis Segond 1910.",
            "hashtags": m["hashtags"], "tags": m["tags"],
        },
    }


def main():
    moment = sys.argv[1] if len(sys.argv) > 1 else "matin"
    essai = "--essai" in sys.argv
    progres = charger(PROGRES, {})
    rang = progres.get(moment, 0)
    reprise = os.environ.get("REPRISE_RANG", "").strip()
    if reprise:                                  # envoi YouTube rate : YouTube seul
        rang = int(reprise)
        reseau = os.environ.get("REPRISE_RESEAU", "youtube").strip() or "youtube"
        if reseau != "tiktok":
            os.environ[{"telegram": "SEULEMENT_TELEGRAM", "dailymotion": "SEULEMENT_DAILYMOTION",
                        "youtube": "SEULEMENT_YOUTUBE"}[reseau]] = "1"
    m = None
    listes = charger(LISTE, {})
    if moment == "theme":
        # themes en alternance (protection, delivrance, paix, louange, confiance),
        # chacun avancant dans sa liste ; un theme epuise laisse sa place aux autres
        suite, k = [], 0
        while any(k < len(listes["themes"][t]) for t in ORDRE_THEMES):
            suite += [(t, listes["themes"][t][k]) for t in ORDRE_THEMES
                      if k < len(listes["themes"][t])]
            k += 1
        # BC, 11 dec. 2026 (« vamos fazer mais protection ») : apres les 6 deja
        # publiees, la protection revient un jour sur deux, les autres themes
        # tournent entre-temps ; le debut deja publie ne bouge pas.
        tete = suite[:ANCRE_PROTECTION]
        reste = {t: [r for (tt, r) in suite[ANCRE_PROTECTION:] if tt == t] for t in ORDRE_THEMES}
        autres = [t for t in ORDRE_THEMES if t != "protection"]
        suite, j = list(tete), 0
        while any(reste.values()):
            if reste["protection"]:
                suite.append(("protection", reste["protection"].pop(0)))
            for _ in range(len(autres)):
                t = autres[j % len(autres)]
                j += 1
                if reste[t]:
                    suite.append((t, reste[t].pop(0)))
                    break
        for i, t in THEME_CORRIGE.items():
            if i < len(suite):
                suite[i] = (t, suite[i][1])
        nouveaux, n = [], 0
        while any(n < len(listes["themes"].get(t, [])) for t in NOUVEAUX_THEMES):
            nouveaux += [(t, listes["themes"][t][n]) for t in NOUVEAUX_THEMES
                         if n < len(listes["themes"].get(t, []))]
            n += 1
        apres, fusion = suite[ANCRE_NOUVEAUX:], []
        while apres or nouveaux:
            fusion += apres[:2]
            apres = apres[2:]
            if nouveaux:
                fusion.append(nouveaux.pop(0))
        suite = suite[:ANCRE_NOUVEAUX] + fusion
        # BC, 26 dec. 2026 (« Sim ») : protection tous les jours (mediane YouTube 808
        # contre 330), jusqu'a la fin de la liste ; les autres themes reprennent apres.
        apres = suite[ANCRE_QUOTIDIEN:]
        suite = (suite[:ANCRE_QUOTIDIEN] + [x for x in apres if x[0] == "protection"]
                 + [x for x in apres if x[0] != "protection"])
    else:
        suite = [(None, r) for r in listes[moment]]
    # Aucune priere ne se repete (BC, 4 dec. 2026) : une liste finie ne recommence pas.
    if rang >= len(suite):
        from bot import signaler_echec, finaliser
        signaler_echec(f"Prières ({moment})", "liste terminée, rien publié : ajouter de "
                       "nouvelles prières de la Bible dans prieres_courtes.json")
        finaliser(f"priere {moment}")
        return
    if len(suite) - rang <= 5:
        print(f"::warning::Prières ({moment}) : plus que {len(suite) - rang} dans la liste")
    theme, ref = suite[rang]
    if theme:
        m = moment_theme(theme)
        cle = f"theme-{theme}"
    else:
        cle = moment
    print(f"🙏 {(m or MOMENTS[moment])['nom']} n.º {rang + 1} : {ref}")
    if reprise and reseau == "tiktok":           # version TikTok seule, canal prive
        envoyer_tiktok(cle, rang, ref, m)
        return
    if not reprise and not essai and episode(cle, rang, ref, "", m)["id"] in charger(REGISTRE, {}):
        # publiee lors d'un run coupe avant la progression : on passe a la suivante
        print("ℹ️  Deja publiee : priere suivante")
        progres[moment] = rang + 1
        json.dump(progres, open(PROGRES, "w"), ensure_ascii=False, indent=1)
        return main()
    video, texte = produire(cle, rang, ref, m)
    tiktok = cle in ("matin", "soir", "theme-protection")
    if essai:
        if tiktok:
            envoyer_tiktok(cle, rang, ref, m, envoyer=False)
        return
    lc.publier_episode(episode(cle, rang, ref, texte, m), video)
    if tiktok and not reprise:                   # test TikTok (BC, 15 dec. 2026)
        envoyer_tiktok(cle, rang, ref, m)
    if reprise:
        from bot import finaliser
        finaliser(f"priere {moment} (reprise YouTube)")
        return
    progres[moment] = rang + 1                   # apres la publication seulement
    json.dump(progres, open(PROGRES, "w"), ensure_ascii=False, indent=1)
    from bot import finaliser
    finaliser(f"priere {moment}")


if __name__ == "__main__":
    main()

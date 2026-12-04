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

La liste est dans prieres_courtes.json ; la progression (progress_prieres_courtes.json)
n'avance qu'apres la publication. Arrivee au bout, la liste recommence.
"""
import json
import os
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

MOMENTS = {
    "matin": {
        "titre": "PRIÈRE DU MATIN", "nom": "Prière du matin", "emoji": "🙏",
        "fonds": ["aube-plage", "aube-foret", "aube-brouillard", "aube-nuages", "aube-montagnes"],
        "ambiance": ["oiseaux-vent", "riviere"], "voile": 95,
        "hashtags": "#PrièreDuMatin #Prière #Bible #LouisSegond #ParoleDeDieu",
        "tags": ["prière du matin", "prière", "prière biblique", "psaumes"],
    },
    "soir": {
        "titre": "PRIÈRE DU SOIR", "nom": "Prière du soir", "emoji": "🌙",
        "fonds": ["nuit-lac-lune", "soir-reflet", "soir-nuages", "soir-ciel"],
        "ambiance": ["grillons", "riviere"], "voile": 135,
        "hashtags": "#PrièreDuSoir #Prière #Bible #LouisSegond #ParoleDeDieu",
        "tags": ["prière du soir", "prière avant de dormir", "prière", "prière biblique"],
    },
}


def charger(chemin, defaut):
    return json.load(open(chemin, encoding="utf-8")) if os.path.exists(chemin) else defaut


def calque(m, ref, texte):
    """Voile, « PRIÈRE DU MATIN » en haut, la priere au centre, la reference et
    LaBible.app dessous. Rien dans les 380 px du bas ni dans les 150 px de droite."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, m["voile"]))
    d = ImageDraw.Draw(im)
    gauche, larg = lc.MARGE, W - lc.MARGE - 150
    centre = gauche + larg // 2
    f_titre = lc.police(lc.SANS_GRAS, 40)
    tw = d.textlength(m["titre"], font=f_titre)
    d.text((centre - tw / 2, 300), m["titre"], font=f_titre, fill=lc.OR)
    d.line([(centre - 60, 365), (centre + 60, 365)], fill=lc.OR, width=3)
    # la priere : la plus grande taille qui tient entre 440 et 1380 px
    # espaces insecables avant ; : ! ? » et apres « : la ponctuation ne commence
    # jamais une ligne (affichage seulement, le texte LSG ne change pas)
    import re
    # (« ¤ » colle les mots pendant la coupe : split() coupe aussi les insecables)
    affiche = re.sub(r"\s([;:!?»])", "¤\\1", f"« {texte} »").replace("« ", "«¤")
    for taille in range(84, 38, -2):
        f = lc.police(lc.SERIF, taille)
        lignes = [l.replace("¤", " ") for l in lc.lignes_simples(d, affiche, f, larg)]
        haut = len(lignes) * int(taille * 1.32)
        if haut <= 900:
            break
    y = 440 + (940 - haut) // 2
    for l in lignes:
        lw = d.textlength(l, font=f)
        d.text((centre - lw / 2, y), l, font=f, fill=lc.BLANC)
        y += int(taille * 1.32)
    f_ref = lc.police(lc.SERIF_IT, 46)
    rw = d.textlength(ref, font=f_ref)
    d.text((centre - rw / 2, y + 30), ref, font=f_ref, fill=lc.OR)
    f_app = lc.police(lc.SANS, 30)
    marque = "LaBible.app · Bible Louis Segond 1910"
    aw = d.textlength(marque, font=f_app)
    d.text((centre - aw / 2, H - lc.ZONE_BAS - 70), marque, font=f_app, fill=lc.GRIS)
    return im


def telecharger(url, chemin):
    import requests
    r = requests.get(url, timeout=180, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    open(chemin, "wb").write(r.content)
    return chemin


def produire(moment, rang, ref):
    m = MOMENTS[moment]
    dossier = os.path.join("travail_prieres", f"{moment}_{rang}")
    os.makedirs(dossier, exist_ok=True)
    texte = lc.verset(ref)                       # LSG 1910, mis en forme par clean_text
    lc.choisir_voix(dossier)
    ca.HEYGEN_VITESSE = 0.85                     # une priere se dit lentement
    sig = lc.voix(texte, os.path.join(dossier, "voix"))
    wav = os.path.join(dossier, "voix.wav")
    lc.ecrire_wav(sig, wav)
    avant, apres = 1.5, 3.5
    total = avant + len(sig) / lc.pm.SR + apres

    cle = m["fonds"][rang % len(m["fonds"])]
    fond = telecharger(ca.NATURE_VIDEOS[cle], os.path.join(dossier, "fond.mp4"))
    png = os.path.join(dossier, "calque.png")
    calque(m, ref, texte).save(png)
    musique = lc.musique({"musique": "013_Another_August.mp3", "volume_musique": 0.10},
                         dossier, total)
    sons = ca.ambiances(m["ambiance"], dossier)

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-nostdin",
           "-stream_loop", "-1", "-i", fond, "-i", png, "-i", wav]
    fc = (f"[0:v]scale=-2:{H},crop={W}:{H},setsar=1,fps=30,trim=duration={total:.3f}[bg];"
          f"[bg][1:v]overlay=0:0,fade=t=in:d=1,fade=t=out:st={total - 1.2:.3f}:d=1.2[v];"
          f"[2:a]aformat=sample_rates=48000:channel_layouts=stereo,"
          f"adelay={int(avant * 1000)}:all=1,apad=whole_dur={total:.3f}[voix]")
    mix = ["[voix]"]
    if musique:
        cmd += ["-i", musique]
        fc += f";[{cmd.count('-i') - 1}:a]anull[mus]"
        mix.append("[mus]")
    for k, (f, filtre) in enumerate(sons):
        cmd += ["-stream_loop", "-1", "-i", f]
        fc += (f";[{cmd.count('-i') - 1}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
               f"{filtre},atrim=duration={total:.3f},"
               f"afade=t=in:d=2,afade=t=out:st={total - 2.5:.3f}:d=2.5[amb{k}]")
        mix.append(f"[amb{k}]")
    fc += f";{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0[a]"
    os.makedirs(SORTIE, exist_ok=True)
    sortie = os.path.join(SORTIE, f"priere_{moment}_{rang:03d}.mp4")
    cmd += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", sortie]
    subprocess.run(cmd, check=True)
    print(f"✅ {sortie} ({total:.1f} s, fond {cle})")
    return sortie, texte


def episode(moment, rang, ref, texte):
    """La meme forme qu'un episode de lire_comprendre, pour publier pareil."""
    m = MOMENTS[moment]
    return {
        "id": f"priere-{moment}-{rang:03d}", "nom_serie": m["nom"], "reference_finale": ref,
        "playlist": "prieres", "registre": REGISTRE,
        "publication": {
            "titre_youtube": f"{m['nom']} {m['emoji']} | {ref} | Bible LSG 1910",
            "texte": f"« {texte} »\n\n{ref}, Bible Louis Segond 1910.",
            "hashtags": m["hashtags"], "tags": m["tags"],
        },
    }


def main():
    moment = sys.argv[1] if len(sys.argv) > 1 else "matin"
    essai = "--essai" in sys.argv
    liste = charger(LISTE, {})[moment]
    progres = charger(PROGRES, {})
    rang = progres.get(moment, 0)
    ref = liste[rang % len(liste)]
    print(f"🙏 {MOMENTS[moment]['nom']} n.º {rang + 1} : {ref}")
    video, texte = produire(moment, rang, ref)
    if essai:
        return
    lc.publier_episode(episode(moment, rang, ref, texte), video)
    progres[moment] = rang + 1                   # apres la publication seulement
    json.dump(progres, open(PROGRES, "w"), ensure_ascii=False, indent=1)
    from bot import finaliser
    finaliser(f"priere {moment}")


if __name__ == "__main__":
    main()

"""listes_bible.py : listes de la Bible qui avancent a l'ecran pendant la lecture.

BC, 25 dec. 2026 : meme forme que la genealogie (102 « j'aime » en une demi-journee,
mediane 13). Uniquement le texte LSG 1910 lu ; chaque nom s'allume quand il est
lu (instants de la voix HeyGen). Titre dans la zone 3:4 de la grille Instagram
(y >= 240), image sans visage, logo en bas a gauche. Fin : un verset en grand.

  python listes_bible.py --essai douze-apotres [--planche]   -> echantillons/
  python listes_bible.py --publier douze-apotres video.mp4   -> video approuvee
"""
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw

import lire_comprendre as lc

ICI = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
REGISTRE = "listes_bible_publiees.json"
GRIS = (165, 160, 150, 150)


def config(cle):
    return json.load(open(os.path.join(ICI, "listes_bible.json")))[cle]


def centre(d, y, texte, police, couleur, ombre=2):
    lc.ombre(d, (W / 2 - d.textlength(texte, font=police) / 2, y), texte, police, couleur, ombre)


def bloc(d, texte, taille, haut, hauteur, marge=130, noms=()):
    """Verset centre ; les mots de noms (les apotres) en or."""
    mots = f"« {texte} »".replace("\u202f", "\u00a0").replace("« ", "«\u00a0").replace(" »", "\u00a0»")
    for p in ";:!?":
        mots = mots.replace(f" {p}", f"\u00a0{p}")
    mots = mots.split(" ")
    for t in range(taille, 28, -2):
        f = lc.police(lc.SERIF, t)
        lignes, cur = [], []
        for m in mots:
            if cur and d.textlength(" ".join(cur + [m]), font=f) > W - 2 * marge:
                lignes.append(cur)
                cur = []
            cur.append(m)
        lignes.append(cur)
        if len(lignes) * int(t * 1.32) <= hauteur:
            break
    y, esp = haut, d.textlength(" ", font=f)
    for l in lignes:
        x = W / 2 - d.textlength(" ".join(l), font=f) / 2
        for m in l:
            nu = m.strip("«»\u00a0,.;:")
            lc.ombre(d, (x, y), m, f, lc.OR if nu in noms else lc.BLANC, 2)
            x += d.textlength(m, font=f) + esp
        y += int(t * 1.32)
    return y


def base(c, voile):
    im = Image.new("RGBA", (W, H), (0, 0, 0, voile))
    d = ImageDraw.Draw(im)
    logo = Image.open(os.path.join(ICI, "assets", "logo-labible.png")).convert("RGBA")
    logo.thumbnail((48, 48))
    im.paste(logo, (64, 1600), logo)
    lc.ombre(d, (122, 1606), "LaBible.app", lc.police(lc.SANS, 26), lc.BLANC, 2)
    return im, d


def entete(c, d):
    centre(d, 285, c["titre"], lc.police(lc.SANS_GRAS, 46), lc.OR, 3)
    centre(d, 352, c["reference"], lc.police(lc.SERIF_IT, 42), lc.BLANC)
    d.line([(W / 2 - 60, 424), (W / 2 + 60, 424)], fill=lc.OR, width=3)


def page_verset(c, ref, noms):
    """Un verset entier, sa reference en or."""
    im, d = base(c, 85)
    y = bloc(d, lc.verset(ref), 70, 400, 800, 110, noms)
    centre(d, y + 34, ref, lc.police(lc.SANS_GRAS, 40), lc.OR, 3)
    return im


def page_liste(c, n):
    """Les noms seuls, en grand ; n deja lus, le dernier en or."""
    im, d = base(c, 95)
    entete(c, d)
    pas = min(90, 1060 // len(c["liste"]))
    for r, x in enumerate(c["liste"]):
        y = 470 + r * pas
        if r == n - 1:
            centre(d, y - 6, x[2], lc.police(lc.SERIF, 66), lc.OR, 3)
        else:
            centre(d, y, x[2], lc.police(lc.SERIF, 54), lc.BLANC if r < n else GRIS)
    return im


def page_fin(c, ref):
    im, d = base(c, 60)
    y = bloc(d, lc.verset(ref), 84, 420, 800, 90)
    centre(d, y + 40, ref, lc.police(lc.SANS_GRAS, 44), lc.OR, 3)
    return im


def plans(c, debut_fin, duree_voix):
    t0 = c["debut_voix"]
    out = [(0.0 if k == 0 else t0 + t - 0.15, page_verset(c, ref, noms))
           for k, (t, ref, noms) in enumerate(c["ouverture"])]
    out.append((t0 + c["debut_liste"] - 0.15, page_liste(c, 0)))
    out += [(t0 + x[1] - 0.08, page_liste(c, k)) for k, x in enumerate(c["liste"], 1)]
    out.append((t0 + debut_fin - 0.1, page_fin(c, c["fin"][0])))
    return out, t0 + duree_voix + c["fin_tenue"]


def verifier(c):
    """Les noms de la liste sont tels quels dans le texte LSG."""
    source = " ".join(lc.verset(v) for v in c["publication"]["versets"])
    for x in c["liste"]:
        assert x[2] in source, x


def duree(f):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                 "csv=p=0", f], capture_output=True, text=True, check=True).stdout)


def rendre(cle, planche=False):
    c = config(cle)
    verifier(c)
    dossier = f"/tmp/liste_{cle}"
    os.makedirs(dossier, exist_ok=True)
    os.makedirs("echantillons", exist_ok=True)
    premiere = os.path.join(ICI, c["voix"])
    fin, coupe = c["voix_fin"]                 # dernier verset, meme voix, autre fichier
    voix = f"{dossier}/voix.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", premiere, "-ss", str(coupe),
                    "-i", os.path.join(ICI, fin), "-filter_complex",
                    "[0:a]aresample=48000[a];[1:a]aresample=48000,afade=t=in:d=0.05[b];[a][b]concat=n=2:v=0:a=1[o]",
                    "-map", "[o]", voix], check=True)
    pl, total = plans(c, duree(premiere), duree(voix))
    lignes = []
    for i, (t, im) in enumerate(pl):
        p = f"{dossier}/p{i:02d}.png"
        im.save(p)
        fin = pl[i + 1][0] if i + 1 < len(pl) else total
        lignes.append(f"file '{p}'\nduration {fin - t:.3f}\n")
    open(f"{dossier}/plans.txt", "w").write("".join(lignes) + f"file '{p}'\n")
    fond = Image.open(os.path.join(ICI, c["image"])).convert("RGB")
    if planche:
        choix = [0, 1, 3, 5, 6, 10, len(pl) - 2, len(pl) - 1]
        o = Image.new("RGB", (360 * len(choix), 640))
        for k, i in enumerate(choix):
            a = fond.resize((W, H)).convert("RGBA")
            a.alpha_composite(pl[i][1])
            o.paste(a.convert("RGB").resize((360, 640)), (360 * k, 0))
        o.save(f"{dossier}/planche.jpg")
        return f"{dossier}/planche.jpg"
    fond.resize((W * 2, H * 2), Image.LANCZOS).save(f"{dossier}/fond.png")
    n = int(total * FPS) + 2
    sortie = f"echantillons/liste_{cle}.mp4"
    fc = (f"[0:v]zoompan=z='1+0.10*on/{n}':x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*0.7':d={n}:s={W}x{H}:fps={FPS},"
          f"setsar=1[f];[1:v]fps={FPS},format=rgba[p];[f][p]overlay=0:0,"
          f"fade=t=out:st={total - 1:.2f}:d=1,format=yuv420p[v];"
          f"[2:a]aresample=48000,adelay={int(c['debut_voix'] * 1000)}:all=1,apad[a1];"
          f"[3:a]aresample=48000,volume=0.10,afade=t=in:d=1.5,afade=t=out:st={total - 2.5:.2f}:d=2.5[a2];"
          f"[a1][a2]amix=inputs=2:duration=longest:normalize=0[a]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", f"{dossier}/fond.png",
                    "-f", "concat", "-safe", "0", "-i", f"{dossier}/plans.txt", "-i", voix,
                    "-stream_loop", "-1", "-i", os.path.join(ICI, c["musique"]),
                    "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-maxrate", "6M", "-bufsize", "12M",
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", sortie], check=True)
    print(f"✅ {sortie} ({total:.1f} s)")
    return sortie


def couverture(cle):
    """Couverture Instagram : la liste entiere, le dernier nom en or."""
    c = config(cle)
    a = Image.open(os.path.join(ICI, c["image"])).convert("RGB").resize((W, H), Image.LANCZOS).convert("RGBA")
    a.alpha_composite(page_liste(c, len(c["liste"])))
    chemin = f"/tmp/couverture_{cle}.jpg"
    a.convert("RGB").save(chemin, quality=92)
    return chemin


def episode(cle):
    c = config(cle)
    p = c["publication"]
    texte = " ".join(lc.verset(v) for v in p["versets"])
    return {"id": f"liste-{cle}", "nom_serie": "Lire et comprendre la Bible",
            "reference_finale": c["reference"], "playlist": "lire_comprendre",
            "registre": REGISTRE, "telegram": False,
            "publication": {"titre_youtube": p["titre_youtube"],
                            "texte": f"« {texte} »\n{p['reference']}, Bible Louis Segond 1910.",
                            "hashtags": p["hashtags"], "tags": p["tags"]}}


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("--essai", "--publier"):
        sys.exit("usage : listes_bible.py --essai CLE [--planche] | --publier CLE video.mp4")
    cle = sys.argv[2]
    if sys.argv[1] == "--essai":
        print(rendre(cle, "--planche" in sys.argv))
        return
    if os.path.exists(REGISTRE) and json.load(open(REGISTRE)).get(f"liste-{cle}"):
        print("✅ Deja publie")
        return
    ep = episode(cle)
    ep["couverture_fichier"] = couverture(cle)
    lc.publier_episode(ep, sys.argv[3])
    from bot import finaliser
    finaliser("listes_bible")


if __name__ == "__main__":
    main()

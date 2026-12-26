"""listes_bible.py : listes de la Bible, chaque nom s'allume en or quand il est lu.

Consigne de BC (25 dec. 2026) : fond de Galilee cinematographique en mouvement
lent, noms qui apparaissent un a un en or, narration uniquement biblique (LSG
1910), musique douce, 9:16. La question d'ouverture est le texte donne par BC
(exception a la regle « pas de question au debut »). Fin : la liste entiere reste.
Titre et noms dans la zone 3:4 de la grille Instagram (y de 240 a 1680).

  python listes_bible.py --essai douze-apotres [instagram|youtube] [--images 1,12,30 | --son]
  python listes_bible.py --du-jour                          -> « cle video » ou rien
  python listes_bible.py --publier douze-apotres instagram.mp4 [youtube.mp4]   -> video approuvee
"""
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import lire_comprendre as lc

ICI = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
REGISTRE = "listes_bible_publiees.json"
OR_VIF, OR_DOUX = (255, 214, 120), (232, 200, 138)
SERIF_TITRE = os.path.join(ICI, "fonts", "DMSerifDisplay-Regular.ttf")
SIGNATURE = "LaBible.app · Bible Louis Segond 1910"
# contour de l'eau dans l'image d'origine (756 x 1344) : ni barque ni rivage
EAU = [(0, 776), (756, 776), (756, 1200), (650, 1165), (560, 1150), (600, 1090), (640, 1040),
       (655, 965), (690, 930), (630, 882), (550, 892), (340, 948), (240, 962), (170, 975),
       (130, 968), (60, 962), (0, 950)]


def config(cle, version=None):
    """version : « instagram » (liste visible des la premiere image, court) ou
    « youtube » (question, recit complet) ; regle de BC du 26 dec. 2026."""
    c = json.load(open(os.path.join(ICI, "listes_bible.json")))[cle]
    if version:
        c.update(c["versions"][version])
    if c.get("lecture"):          # versets seuls, sans liste : voix et instants de voix_listes.py
        base = f"assets/listes/{cle}"
        v = json.load(open(os.path.join(ICI, base + ".json")))
        c.update(voix=base + ".mp3", voix_coupe=round(v["duree"], 2), debut_liste=1e6,
                 recit=[[t, ref, ""] for t, ref in zip(v["instants"], c["lecture"])])
    return c


def texte_ref(ref):
    """Texte LSG d'un verset ou d'une suite (« Nombres 6:24-26 »)."""
    livre, _, v = ref.rpartition(":")
    a, _, z = v.partition("-")
    return " ".join(lc.verset(f"{livre}:{n}") for n in range(int(a), int(z or a) + 1))


def duree(f):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                 "csv=p=0", f], capture_output=True, text=True, check=True).stdout)


# ---------------------------------------------------------------- textes
def vide():
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def centre(d, y, texte, police, couleur, ombre=2):
    lc.ombre(d, (W / 2 - d.textlength(texte, font=police) / 2, y), texte, police, couleur, ombre)


def lueur(im, force=1.0, rayon=16):
    """Halo dore derriere le texte."""
    a = im.getchannel("A").filter(ImageFilter.GaussianBlur(rayon)).point(lambda v: min(255, int(v * force)))
    halo = Image.new("RGBA", (W, H), (255, 180, 70, 0))
    halo.putalpha(a)
    halo.alpha_composite(im)
    return halo


def calque_entete(c):
    im, d = vide()
    t = 50
    while d.textlength(c["titre"], font=lc.police(lc.SANS_GRAS, t)) > W - 150:
        t -= 1
    centre(d, 270 + (50 - t) // 2, c["titre"], lc.police(lc.SANS_GRAS, t), lc.OR, 3)
    centre(d, 342, c["reference"], lc.police(lc.SERIF_IT, 44), lc.BLANC)
    d.line([(W / 2 - 60, 416), (W / 2 + 60, 416)], fill=lc.OR, width=3)
    logo = Image.open(os.path.join(ICI, "assets", "logo-labible.png")).convert("RGBA")
    logo.thumbnail((48, 48))
    im.paste(logo, (64, 1600), logo)
    lc.ombre(d, (122, 1606), "LaBible.app", lc.police(lc.SANS, 26), lc.BLANC, 2)
    return im


def calque_verset(ref, nom="", montrer_ref=False):
    """Un verset entier ; le nom de la personne en or, la reference dessous."""
    im, d = vide()
    texte = texte_ref(ref).replace("\u202f", "\u00a0")
    mots = f"«\u00a0{texte}\u00a0»".split(" ")
    for taille in range(66, 40, -2):
        f = lc.police(lc.SERIF, taille)
        lignes, cur = [], []
        for m in mots:
            if cur and d.textlength(" ".join(cur + [m]), font=f) > W - 200:
                lignes.append(cur)
                cur = []
            cur.append(m)
        lignes.append(cur)
        if len(lignes) * taille * 1.33 <= 800:
            break
    y, esp = 480, d.textlength(" ", font=f)
    noms = [x for x in nom.split("|") if x]          # chacun en or une seule fois
    for l in lignes:
        x = W / 2 - d.textlength(" ".join(l), font=f) / 2
        for m in l:
            n = next((x for x in noms if x in m), "")
            avant, trouve, apres = m.partition(n) if n else (m, "", "")
            if n:
                noms.remove(n)
            for bout, coul in ((avant, lc.BLANC), (trouve, OR_VIF), (apres, lc.BLANC)):
                if bout:
                    lc.ombre(d, (x, y), bout, f, coul, 2)
                    x += d.textlength(bout, font=f)
            x += esp
        y += int(taille * 1.33)
    if montrer_ref:
        centre(d, y + 24, ref, lc.police(lc.SANS_GRAS, 36), lc.OR, 3)
    return im


def calque_nom(c, r, vif, gris=False):
    im, d = vide()
    pas = min(61, 860 // len(c["liste"]))
    f = lc.police(lc.SERIF, min(56, pas - 3))
    centre(d, 446 + r * pas, c["liste"][r][1], f, OR_VIF if vif else (196, 192, 182, 215) if gris else OR_DOUX)
    return lueur(im, 1.5) if vif else im


def calque_question(c):
    im, d = vide()
    t = 112
    while max(d.textlength(l, font=lc.police(SERIF_TITRE, t)) for l in c["question"]) > W - 130:
        t -= 2
    f = lc.police(SERIF_TITRE, t)
    for k, l in enumerate(c["question"]):
        centre(d, 560 + k * int(t * 1.25), l, f, OR_VIF, 3)
    y = 560 + len(c["question"]) * int(t * 1.25) + 40
    d.line([(W / 2 - 70, y), (W / 2 + 70, y)], fill=lc.OR, width=3)
    return lueur(im, 0.7, 22)


def calque_signature(c):
    im, d = vide()
    n = len(c["liste"])
    y = 446 + n * min(61, 860 // n) + 26 if n else c.get("y_signature", 1180)
    d.line([(W / 2 - 60, y), (W / 2 + 60, y)], fill=lc.OR, width=3)
    centre(d, y + 18, SIGNATURE, lc.police(lc.SANS_GRAS, 33), lc.BLANC, 3)
    return im


# ---------------------------------------------------------------- fond anime
class Fond:
    """La photo prend vie : eau qui ondule, nuages et brume qui glissent,
    reflet qui scintille, avancee tres lente."""

    def __init__(self, c, total):
        import cv2
        self.cv2, self.total = cv2, total
        im = cv2.imread(os.path.join(ICI, c["image"]))
        self.zoom, self.force_brume = c.get("zoom", 0.07), c.get("brume", 0.26)
        self.ech = W / 756
        self.im = cv2.resize(im, (W, H), interpolation=cv2.INTER_LANCZOS4)
        m = np.zeros((H, W), np.uint8)
        eau = c.get("eau", EAU)
        if eau:
            cv2.fillPoly(m, [np.int32(np.array(eau) * self.ech)], 255)
        self.eau = cv2.GaussianBlur(m, (0, 0), 9).astype(np.float32) / 255
        self.gy, self.gx = np.mgrid[0:H, 0:W].astype(np.float32)
        horizon = self.horizon = c.get("horizon", 774) * self.ech
        self.prof = np.clip((self.gy - horizon) / 450, 0, 1)            # l'eau proche bouge plus
        self.ciel = np.clip((horizon - 90 - self.gy) / 260, 0, 1)     # les collines ne bougent pas
        g = np.random.default_rng(7)
        b = cv2.resize(g.random((40, 60), np.float32), (W * 2, H // 4), interpolation=cv2.INTER_CUBIC)
        b = cv2.GaussianBlur(b, (0, 0), 30)
        self.brume = np.clip((b - b.min()) / (b.max() - b.min()), 0, 1)
        y = np.arange(H, dtype=np.float32)[:, None]
        self.bande = np.exp(-((y - horizon - 10) / 70) ** 2)
        grille = np.clip((y - 200) / 200, 0, 1) * np.clip((1400 - y) / 250, 0, 1)
        # etoiles : chaque point brillant du ciel scintille a son rythme
        self.derive = 0.5 if c.get("etoiles") else 1.9
        self.etoiles = None
        if c.get("etoiles"):
            gris = cv2.cvtColor(self.im, cv2.COLOR_BGR2GRAY).astype(np.float32)
            pts = np.clip((gris - cv2.GaussianBlur(gris, (0, 0), 6) - 10) / 40, 0, 1) * self.ciel
            self.etoiles = cv2.GaussianBlur(pts, (0, 0), 1.2)
            self.phase = cv2.resize(g.random((96, 54), np.float32) * 6.28, (W, H), interpolation=cv2.INTER_NEAREST)
        self.halo = None
        if c.get("lampe"):
            lx, ly = [v * self.ech for v in c["lampe"]]
            self.halo = np.exp(-(((self.gx - lx) / 150) ** 2 + ((self.gy - ly) / 130) ** 2))[..., None]
        self.voile = 1 - 0.36 * grille                                  # texte lisible

    def image(self, t):
        cv2 = self.cv2
        z = 1 + self.zoom * t / self.total
        sx = W / 2 + (self.gx - W / 2) / z
        sy = H * 0.6 + (self.gy - H * 0.6) / z
        amp = self.eau * (0.8 + 5.0 * self.prof)
        freq = 0.16 - 0.10 * self.prof
        dy = amp * (np.sin(self.gy * freq - t * 1.7 + self.gx * 0.006) * 0.6
                    + np.sin(self.gy * freq * 0.6 + t * 1.1 - self.gx * 0.011) * 0.4)
        dx = amp * 0.7 * np.sin(self.gy * freq * 0.8 + t * 0.9)
        dx = dx - self.ciel * self.derive * t                                   # nuages : environ 2 px par seconde
        src = self.im
        if self.etoiles is not None:
            sc = self.etoiles * (0.5 + 0.5 * np.sin(self.phase * 3 + t * (1.2 + self.phase * 0.35)))
            src = np.clip(src * (1 - 0.55 * self.etoiles)[..., None] + (sc * 190)[..., None], 0, 255).astype(np.float32)
        if self.halo is not None:                                       # la flamme vacille
            v = 0.55 + 0.22 * np.sin(t * 7.3) * np.sin(t * 3.1) + 0.12 * np.sin(t * 12.7 + 1)
            src = src + self.halo * v * np.array([12, 38, 70], np.float32)
        f = cv2.remap(src, sx + dx, sy + dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        f = f.astype(np.float32)
        scint = 1 + 0.10 * self.eau * np.sin(self.gy * 0.09 + self.gx * 0.013 - t * 2.1) \
            * np.sin(self.gx * 0.021 + t * 0.8)
        f *= (scint * self.voile)[..., None]
        d = int(t * 14) % W
        br = np.zeros((H, W), np.float32)
        h0 = int(self.horizon) - self.brume.shape[0] // 2
        br[h0:h0 + self.brume.shape[0]] = self.brume[:, d:d + W]
        a = (br * self.bande * self.force_brume)[..., None]
        f = f * (1 - a) + np.array([150, 175, 200], np.float32) * a     # brume tiede (BGR)
        return np.clip(f, 0, 255)


def rampe(t, debut, d=0.45):
    return float(np.clip((t - debut) / d, 0, 1))


def premul(im):
    a = np.asarray(im, np.float32)
    al = a[..., 3:] / 255
    ys = np.where(al.max(axis=(1, 2)) > 0)[0]
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    return y0, y1, a[y0:y1, :, 2::-1] * al[y0:y1], al[y0:y1]


def poser(f, calque, force):
    if force <= 0:
        return
    y0, y1, rgb, al = calque
    f[y0:y1] = f[y0:y1] * (1 - al * force) + rgb * force


def verifier(c):
    source = " ".join(lc.verset(v) for v in c["publication"].get("source", c["publication"]["versets"]))
    for _, nom in c["liste"]:
        assert nom in source, nom


def preparer(c):
    t0 = c["debut_voix"] - c.get("voix_debut", 0)           # origine des instants de la voix
    visible = bool(c.get("liste_visible"))                  # tous les noms en gris des le debut
    recit = c["recit"] if "recit" in c else [] if visible else [[0, c["ouverture"], ""]]
    n = range(len(c["liste"]))
    # les noms deja lus dans le recit (instant nul) sont dans la liste des le debut
    return {"entete": premul(calque_entete(c)), "debut": 0 if visible else c["debut_voix"],
            "versets": [premul(calque_verset(ref, nom, bool(c.get("recit")))) for _, ref, nom in recit],
            "t_versets": [t0 - 0.1 if k == 0 else t0 + x[0] - 0.3 for k, x in enumerate(recit)],
            "vifs": [premul(calque_nom(c, r, True)) for r in n],
            "doux": [premul(calque_nom(c, r, False)) for r in n],
            "gris": [premul(calque_nom(c, r, False, True)) for r in n] if visible else [],
            "question": premul(calque_question(c)) if c.get("question") else None,
            "signature": premul(calque_signature(c)), "t_liste": t0 + c["debut_liste"],
            "t_noms": [t0 + (c["debut_liste"] if x[0] is None else x[0]) - 0.12 for x in c["liste"]],
            "lus": [x[0] is None for x in c["liste"]], "t_fin": t0 + c["voix_coupe"]}


def composer(fond, k, t):
    f = fond.image(t)
    if k["question"]:
        poser(f, k["question"], 1 - rampe(t, k["debut"] - 0.5, 0.4))
    poser(f, k["entete"], rampe(t, k["debut"] - 0.1) if k["debut"] else 1)
    for r, g in enumerate(k["gris"]):
        poser(f, g, 1 - rampe(t, k["t_noms"][r]))
    for v, tv in enumerate(k["t_versets"]):
        fin = k["t_versets"][v + 1] if v + 1 < len(k["t_versets"]) else k["t_liste"] - 0.05
        if t < tv or t > fin:
            continue
        poser(f, k["versets"][v], rampe(t, tv, 0.35) * (1 - rampe(t, fin - 0.3, 0.3)))
    for r, tn in enumerate(k["t_noms"]):
        entree = rampe(t, tn)
        if not entree:
            break
        if k["lus"][r]:
            poser(f, k["doux"][r], entree)
            continue
        suivant = k["t_noms"][r + 1] if r + 1 < len(k["t_noms"]) else k["t_fin"]
        eteint = rampe(t, suivant, 0.6)
        poser(f, k["vifs"][r], entree * (1 - eteint))
        poser(f, k["doux"][r], eteint)
    poser(f, k["signature"], rampe(t, k["t_fin"] + 0.3, 0.8))
    return np.clip(f, 0, 255).astype(np.uint8)


def rendre(cle, version=None, instants=None, son_seul=False):
    import cv2
    c = config(cle, version)
    verifier(c)
    k = preparer(c)
    total = k["t_fin"] + c["fin_tenue"]
    fond = Fond(c, total)
    if instants:
        vues = [cv2.resize(composer(fond, k, t), (360, 640), interpolation=cv2.INTER_AREA) for t in instants]
        cv2.imwrite("/tmp/planche.jpg", np.hstack(vues))
        return "/tmp/planche.jpg"
    os.makedirs("echantillons", exist_ok=True)
    sortie = f"echantillons/liste_{cle}{'_' + version if version else ''}.mp4"
    # Le son d'abord, dans un fichier : melange dans la meme commande que l'image
    # envoyee par un tube, il sortait muet quand la voix etait coupee au debut.
    vd = c.get("voix_debut", 0)
    son = sortie[:-4] + ".wav"
    fc = (f"[0:a]aresample=48000,atrim={vd}:{c['voix_coupe']},asetpts=PTS-STARTPTS,"
          f"afade=t=out:st={c['voix_coupe'] - vd - 0.3:.2f}:d=0.3,"
          f"adelay={int(c['debut_voix'] * 1000)}:all=1,apad[a1];"
          f"[1:a]aresample=48000,volume=0.13,afade=t=in:d=1.5,afade=t=out:st={total - 2.5:.2f}:d=2.5[a2];"
          f"[a1][a2]amix=inputs=2:duration=longest:normalize=0[a]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", os.path.join(ICI, c["voix"]),
                    "-stream_loop", "-1", "-i", os.path.join(ICI, c["musique"]), "-filter_complex", fc,
                    "-map", "[a]", "-t", f"{total:.3f}", son], check=True)
    if son_seul:                  # l'image existe deja : seul le son est refait
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", sortie, "-i", son,
                        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                        "-movflags", "+faststart", sortie + ".tmp.mp4"], check=True)
        os.replace(sortie + ".tmp.mp4", sortie)
        os.remove(son)
        return sortie
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", son,
                          "-map", "0:v", "-map", "1:a", "-t", f"{total:.3f}",
                          "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-maxrate", "8M",
                          "-bufsize", "16M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                          "-movflags", "+faststart", sortie], stdin=subprocess.PIPE)
    n = int(total * FPS)
    for i in range(n):
        t = i / FPS
        f = composer(fond, k, t)
        noir = 1 - rampe(t, total - 0.8, 0.8)
        if noir < 1:
            f = (f * noir).astype(np.uint8)
        p.stdin.write(f.tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg")
    os.remove(son)
    print(f"✅ {sortie} ({total:.1f} s)")
    return sortie


def couverture(cle, version=None):
    """Couverture Instagram : la liste entiere, ou le titre s'il n'y a pas de liste."""
    import cv2
    c = config(cle, version)
    k = preparer(c)
    chemin = f"/tmp/couverture_{cle}.jpg"
    cv2.imwrite(chemin, composer(Fond(c, 60), k, k["t_fin"] + 0.1 if c["liste"] else 1.0))
    return chemin


def episode(cle):
    c = config(cle)
    p = c["publication"]
    texte = " ".join(lc.verset(v) for v in p["versets"])
    return {"id": f"liste-{cle}", "nom_serie": "Lire et comprendre la Bible",
            "reference_finale": c["reference"] if ":" in c["reference"] else p["reference"], "playlist": "lire_comprendre",
            "registre": REGISTRE, "telegram": False,
            "publication": {"titre_youtube": p["titre_youtube"],
                            "texte": f"« {texte} »\n{p['reference']}, Bible Louis Segond 1910.",
                            "hashtags": p["hashtags"], "tags": p["tags"]}}


def du_jour():
    """Cle et video approuvees pour aujourd'hui (heure de Paris), non publiees."""
    import datetime
    from zoneinfo import ZoneInfo
    la = datetime.datetime.now(ZoneInfo("Europe/Paris"))
    jour = os.environ.get("JOUR") or la.date().isoformat()
    # « heure » (21:30 par defaut) : pas avant, avec 10 minutes de marge
    maintenant = os.environ.get("HEURE") or (la + datetime.timedelta(minutes=10)).strftime("%H:%M")
    faits = json.load(open(REGISTRE)) if os.path.exists(REGISTRE) else {}
    for cle, c in json.load(open(os.path.join(ICI, "listes_bible.json"))).items():
        if c.get("date") == jour and maintenant >= c.get("heure", "21:30") and f"liste-{cle}" not in faits:
            print(f"{cle} {c['video']} {c.get('video_youtube', '')}".strip())
            return


def main():
    if sys.argv[1:] == ["--du-jour"]:
        return du_jour()
    if len(sys.argv) < 3 or sys.argv[1] not in ("--essai", "--publier"):
        sys.exit("usage : listes_bible.py --essai CLE [--images t1,t2] | --publier CLE video.mp4")
    cle = sys.argv[2]
    if sys.argv[1] == "--essai":
        t = [float(x) for x in sys.argv[sys.argv.index("--images") + 1].split(",")] if "--images" in sys.argv else None
        version = sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else None
        print(rendre(cle, version, t, "--son" in sys.argv))
        return
    if os.path.exists(REGISTRE) and json.load(open(REGISTRE)).get(f"liste-{cle}"):
        print("✅ Deja publie")
        return
    ep = episode(cle)
    # deux versions (regle de BC, 26 dec. 2026) : la premiere video va sur Instagram,
    # Facebook, Threads, Pinterest et TikTok ; la seconde sur YouTube et Dailymotion
    double = len(sys.argv) > 4
    if double:
        ep["video_youtube"] = sys.argv[4]
    try:
        ep["couverture_fichier"] = couverture(cle, "instagram" if double else None)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Couverture : {type(e).__name__} : {e}")
    lc.publier_episode(ep, sys.argv[3])
    from bot import finaliser
    finaliser("listes_bible")


if __name__ == "__main__":
    main()

"""listes_bible.py : listes de la Bible, chaque nom s'allume en or quand il est lu.

Consigne de BC (25 dec. 2026) : fond de Galilee cinematographique en mouvement
lent, noms qui apparaissent un a un en or, narration uniquement biblique (LSG
1910), musique douce, 9:16. La question d'ouverture est le texte donne par BC
(exception a la regle « pas de question au debut »). Fin : la liste entiere reste.
Titre et noms dans la zone 3:4 de la grille Instagram (y de 240 a 1680).

  python listes_bible.py --essai douze-apotres [--images 1,12,30]
  python listes_bible.py --du-jour                          -> « cle video » ou rien
  python listes_bible.py --publier douze-apotres video.mp4   -> video approuvee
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


def config(cle):
    return json.load(open(os.path.join(ICI, "listes_bible.json")))[cle]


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
    centre(d, 270, c["titre"], lc.police(lc.SANS_GRAS, 50), lc.OR, 3)
    centre(d, 342, c["reference"], lc.police(lc.SERIF_IT, 44), lc.BLANC)
    d.line([(W / 2 - 60, 416), (W / 2 + 60, 416)], fill=lc.OR, width=3)
    logo = Image.open(os.path.join(ICI, "assets", "logo-labible.png")).convert("RGBA")
    logo.thumbnail((48, 48))
    im.paste(logo, (64, 1600), logo)
    lc.ombre(d, (122, 1606), "LaBible.app", lc.police(lc.SANS, 26), lc.BLANC, 2)
    return im


def calque_verset(ref):
    im, d = vide()
    mots = f"«\u00a0{lc.verset(ref)}\u00a0»".split(" ")
    f = lc.police(lc.SERIF, 66)
    lignes, cur = [], ""
    for m in mots:
        if cur and d.textlength(f"{cur} {m}", font=f) > W - 200:
            lignes.append(cur)
            cur = m
        else:
            cur = f"{cur} {m}".strip(" ")
    lignes.append(cur)
    for k, l in enumerate(lignes):
        centre(d, 480 + k * 88, l, f, lc.BLANC)
    return im


def calque_nom(c, r, vif):
    im, d = vide()
    pas = min(61, 860 // len(c["liste"]))
    f = lc.police(lc.SERIF, 56)
    centre(d, 446 + r * pas, c["liste"][r][1], f, OR_VIF if vif else OR_DOUX)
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
    y = 446 + len(c["liste"]) * min(61, 860 // len(c["liste"])) + 26
    d.line([(W / 2 - 60, y), (W / 2 + 60, y)], fill=lc.OR, width=3)
    centre(d, y + 18, SIGNATURE, lc.police(lc.SANS_GRAS, 33), lc.BLANC, 3)
    return im


# ---------------------------------------------------------------- fond anime
class Fond:
    """La photo prend vie : eau qui ondule, nuages et brume qui glissent,
    reflet qui scintille, avancee tres lente."""

    def __init__(self, chemin, total):
        import cv2
        self.cv2, self.total = cv2, total
        im = cv2.imread(chemin)
        self.ech = W / 756
        self.im = cv2.resize(im, (W, H), interpolation=cv2.INTER_LANCZOS4)
        m = np.zeros((H, W), np.uint8)
        cv2.fillPoly(m, [np.int32(np.array(EAU) * self.ech)], 255)
        self.eau = cv2.GaussianBlur(m, (0, 0), 9).astype(np.float32) / 255
        self.gy, self.gx = np.mgrid[0:H, 0:W].astype(np.float32)
        horizon = 774 * self.ech
        self.prof = np.clip((self.gy - horizon) / 450, 0, 1)            # l'eau proche bouge plus
        self.ciel = np.clip((690 * self.ech - self.gy) / 260, 0, 1)     # les collines ne bougent pas
        g = np.random.default_rng(7)
        b = cv2.resize(g.random((40, 60), np.float32), (W * 2, H // 4), interpolation=cv2.INTER_CUBIC)
        b = cv2.GaussianBlur(b, (0, 0), 30)
        self.brume = np.clip((b - b.min()) / (b.max() - b.min()), 0, 1)
        y = np.arange(H, dtype=np.float32)[:, None]
        self.bande = np.exp(-((y - horizon - 10) / 70) ** 2)
        grille = np.clip((y - 200) / 200, 0, 1) * np.clip((1400 - y) / 250, 0, 1)
        self.voile = 1 - 0.36 * grille                                  # texte lisible

    def image(self, t):
        cv2 = self.cv2
        z = 1 + 0.07 * t / self.total
        sx = W / 2 + (self.gx - W / 2) / z
        sy = H * 0.6 + (self.gy - H * 0.6) / z
        amp = self.eau * (0.8 + 5.0 * self.prof)
        freq = 0.16 - 0.10 * self.prof
        dy = amp * (np.sin(self.gy * freq - t * 1.7 + self.gx * 0.006) * 0.6
                    + np.sin(self.gy * freq * 0.6 + t * 1.1 - self.gx * 0.011) * 0.4)
        dx = amp * 0.7 * np.sin(self.gy * freq * 0.8 + t * 0.9)
        dx = dx - self.ciel * 1.9 * t                                   # nuages : environ 2 px par seconde
        f = cv2.remap(self.im, sx + dx, sy + dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        f = f.astype(np.float32)
        scint = 1 + 0.10 * self.eau * np.sin(self.gy * 0.09 + self.gx * 0.013 - t * 2.1) \
            * np.sin(self.gx * 0.021 + t * 0.8)
        f *= (scint * self.voile)[..., None]
        d = int(t * 14) % W
        br = np.zeros((H, W), np.float32)
        h0 = int(774 * self.ech) - self.brume.shape[0] // 2
        br[h0:h0 + self.brume.shape[0]] = self.brume[:, d:d + W]
        a = (br * self.bande * 0.26)[..., None]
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
    source = " ".join(lc.verset(v) for v in c["publication"]["versets"])
    for _, nom in c["liste"]:
        assert nom in source, nom


def preparer(c):
    t0 = c["debut_voix"]
    return {"entete": premul(calque_entete(c)), "verset": premul(calque_verset(c["ouverture"])),
            "vifs": [premul(calque_nom(c, r, True)) for r in range(len(c["liste"]))],
            "doux": [premul(calque_nom(c, r, False)) for r in range(len(c["liste"]))],
            "question": premul(calque_question(c)), "signature": premul(calque_signature(c)), "t0": t0, "t_liste": t0 + c["debut_liste"],
            "t_noms": [t0 + x[0] - 0.12 for x in c["liste"]], "t_fin": t0 + c["voix_coupe"]}


def composer(fond, k, t):
    f = fond.image(t)
    poser(f, k["question"], 1 - rampe(t, k["t0"] - 0.5, 0.4))
    poser(f, k["entete"], rampe(t, k["t0"] - 0.1))
    poser(f, k["verset"], rampe(t, k["t0"] - 0.1) * (1 - rampe(t, k["t_liste"] - 0.35, 0.4)))
    for r, tn in enumerate(k["t_noms"]):
        entree = rampe(t, tn)
        if not entree:
            break
        suivant = k["t_noms"][r + 1] if r + 1 < len(k["t_noms"]) else k["t_fin"]
        eteint = rampe(t, suivant, 0.6)
        poser(f, k["vifs"][r], entree * (1 - eteint))
        poser(f, k["doux"][r], eteint)
    poser(f, k["signature"], rampe(t, k["t_fin"] + 0.3, 0.8))
    return np.clip(f, 0, 255).astype(np.uint8)


def rendre(cle, instants=None):
    import cv2
    c = config(cle)
    verifier(c)
    k = preparer(c)
    total = k["t_fin"] + c["fin_tenue"]
    fond = Fond(os.path.join(ICI, c["image"]), total)
    if instants:
        vues = [cv2.resize(composer(fond, k, t), (360, 640), interpolation=cv2.INTER_AREA) for t in instants]
        cv2.imwrite("/tmp/planche.jpg", np.hstack(vues))
        return "/tmp/planche.jpg"
    os.makedirs("echantillons", exist_ok=True)
    sortie = f"echantillons/liste_{cle}.mp4"
    fc = (f"[1:a]atrim=0:{c['voix_coupe']},afade=t=out:st={c['voix_coupe'] - 0.3}:d=0.3,aresample=48000,"
          f"adelay={int(c['debut_voix'] * 1000)}:all=1,apad[a1];"
          f"[2:a]aresample=48000,volume=0.13,afade=t=in:d=1.5,afade=t=out:st={total - 2.5:.2f}:d=2.5[a2];"
          f"[a1][a2]amix=inputs=2:duration=longest:normalize=0[a]")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", os.path.join(ICI, c["voix"]),
                          "-stream_loop", "-1", "-i", os.path.join(ICI, c["musique"]),
                          "-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-t", f"{total:.3f}",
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
    print(f"✅ {sortie} ({total:.1f} s)")
    return sortie


def couverture(cle):
    """Couverture Instagram : la liste entiere, tiree de la video."""
    import cv2
    c = config(cle)
    k = preparer(c)
    chemin = f"/tmp/couverture_{cle}.jpg"
    cv2.imwrite(chemin, composer(Fond(os.path.join(ICI, c["image"]), 60), k, k["t_fin"] + 0.1))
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


def du_jour():
    """Cle et video approuvees pour aujourd'hui (heure de Paris), non publiees."""
    import datetime
    from zoneinfo import ZoneInfo
    jour = datetime.datetime.now(ZoneInfo("Europe/Paris")).date().isoformat()
    jour = os.environ.get("JOUR") or jour
    faits = json.load(open(REGISTRE)) if os.path.exists(REGISTRE) else {}
    for cle, c in json.load(open(os.path.join(ICI, "listes_bible.json"))).items():
        if c.get("date") == jour and f"liste-{cle}" not in faits:
            print(f"{cle} {c['video']}")
            return


def main():
    if sys.argv[1:] == ["--du-jour"]:
        return du_jour()
    if len(sys.argv) < 3 or sys.argv[1] not in ("--essai", "--publier"):
        sys.exit("usage : listes_bible.py --essai CLE [--images t1,t2] | --publier CLE video.mp4")
    cle = sys.argv[2]
    if sys.argv[1] == "--essai":
        t = [float(x) for x in sys.argv[4].split(",")] if "--images" in sys.argv else None
        print(rendre(cle, t))
        return
    if os.path.exists(REGISTRE) and json.load(open(REGISTRE)).get(f"liste-{cle}"):
        print("✅ Deja publie")
        return
    ep = episode(cle)
    try:
        ep["couverture_fichier"] = couverture(cle)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️  Couverture : {type(e).__name__} : {e}")
    lc.publier_episode(ep, sys.argv[3])
    from bot import finaliser
    finaliser("listes_bible")


if __name__ == "__main__":
    main()

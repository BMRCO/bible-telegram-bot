"""Anime le feu d'une image fixe (gratuit, sans service exterieur) : les flammes
ondulent et montent, la lumiere de la piece respire. Boucle sans raccord.

  python scripts/animer_feu.py image.png sortie.mp4 x0,y0,x1,y1 [secondes]
La zone (fractions 0-1 de l'image) entoure les flammes, buches comprises.
"""
import subprocess
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates

W, H, FPS = 1920, 1080, 24


def bruit(rng, h, w, sy, sx):
    """Bruit lisse, periodique en hauteur (defilement sans raccord), entre -1 et 1."""
    b = gaussian_filter(rng.standard_normal((h, w)), (sy, sx), mode=("wrap", "nearest"))
    return (b / (np.abs(b).max() + 1e-9)).astype(np.float32)


def animer(image, sortie, zone, duree=20):
    im = Image.open(image).convert("RGB")
    r = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
    g, h_ = (im.width - W) // 2, (im.height - H) // 2
    a = np.asarray(im.crop((g, h_, g + W, h_ + H)), dtype=np.float32)
    x0, y0, x1, y1 = (int(v * d) for v, d in zip(zone, (W, H, W, H)))
    z = a[y0:y1, x0:x1]
    zh, zw = z.shape[:2]
    e = zh / 400.0                                  # echelle des mouvements
    # flammes : clair et chaud ; la brique eclairee (terne) reste immobile
    chaud = np.clip((z[..., 0] - 150) / 70, 0, 1) * np.clip((z[..., 0] - z[..., 2] - 60) / 60, 0, 1)
    chaud *= np.clip((z[..., 1] - 75) / 60, 0, 1)
    m = np.clip(gaussian_filter(chaud, 6 * e) * 2.0, 0, 1)
    yy, xx = np.mgrid[0:zh, 0:zw].astype(np.float32)
    bord = np.minimum.reduce([xx, zw - 1 - xx, yy, zh - 1 - yy]) / (14 * e)
    m *= np.clip(bord, 0, 1)
    haut = np.clip(1.15 - yy / zh, 0.12, 1)          # le bas des flammes bouge moins
    rng = np.random.default_rng(7)
    n = int(duree * FPS)
    tours = 3
    P = int(170 * e * duree / tours)                 # hauteur du bruit : vitesse ~170 px/s
    champs = [bruit(rng, P, zw, 26 * e, 22 * e), bruit(rng, P, zw, 11 * e, 9 * e), bruit(rng, P, zw, 34 * e, 26 * e)]
    lueur = np.zeros(n)
    t = np.arange(n) / n
    for f in range(3, 60):
        lueur += rng.standard_normal() / f ** 0.75 * np.sin(2 * np.pi * (f * t + rng.random()))
    lueur /= np.abs(lueur).max()
    # lumiere chaude du reste de l'image, plus forte pres du foyer
    Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
    dist = np.hypot((X - (x0 + x1) / 2) / W, (Y - (y0 + y1) / 2) / H)
    eclat = np.exp(-(dist / 0.42) ** 2) * np.clip((a[..., 0] - a[..., 2]) / 90, 0, 1)
    eclat = gaussian_filter(eclat, 12)[..., None]
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "21",
                          "-pix_fmt", "yuv420p", "-movflags", "+faststart", sortie], stdin=subprocess.PIPE)
    lignes = np.arange(zh)
    for i in range(n):
        d1, d2, d3 = (c[(lignes + int(k * P * i / n)) % P] for c, k in zip(champs, (tours, tours + 1, tours)))
        dx = m * haut * e * (38 * d1 + 13 * d2)
        dy = m * haut * e * (56 * d3 + 12 * d2)
        sig = 1 + 0.10 * lueur[i] * m
        zone_i = np.stack([map_coordinates(z[..., c], [yy + dy, xx + dx], order=1, mode="nearest") for c in range(3)], -1)
        cadre = a * (1 + 0.075 * lueur[i] * eclat)
        cadre[y0:y1, x0:x1] = zone_i * sig[..., None] * (1 + 0.04 * lueur[i])* m[..., None] + cadre[y0:y1, x0:x1] * (1 - m[..., None])
        p.stdin.write(np.clip(cadre, 0, 255).astype(np.uint8).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("ffmpeg a échoué")


if __name__ == "__main__":
    animer(sys.argv[1], sys.argv[2], [float(v) for v in sys.argv[3].split(",")],
           float(sys.argv[4]) if len(sys.argv) > 4 else 20)

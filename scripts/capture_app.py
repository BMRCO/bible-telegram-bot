#!/usr/bin/env python3
"""Capture d'une page de la LaBible.app dans un telephone, pour les videos.

Lit captures_a_faire.json :
  { "assets/.../app.png": {"url": "https://labible.app/lsg/marc/1",
                           "fond": "assets/.../image.png",
                           "verset": 16} }      (verset : facultatif)
Ouvre la page dans Chromium (format telephone), la pose dans un cadre de
telephone au centre d'une image 1080 x 1000 (le fond flou et assombri),
puis supprime la liste."""
import json
import os

from PIL import Image, ImageDraw, ImageFilter
from playwright.sync_api import sync_playwright

LISTE = "captures_a_faire.json"
W, H = 1080, 1000
captures = json.load(open(LISTE))
with sync_playwright() as p:
    nav = p.chromium.launch()
    for chemin, c in captures.items():
        page = nav.new_page(viewport={"width": 390, "height": 760}, device_scale_factor=2)
        # « load » et non « networkidle » : le service worker et le precache
        # gardent le reseau occupe et la page n'est jamais « idle »
        # https://labible.app/lsg/marc/1 -> page locale /lsg/marc/1.html
        url = c["url"].replace("https://labible.app", "http://localhost:8080")
        if "/lsg/" in url and not url.endswith(".html"):
            url += ".html"
        page.goto(url, wait_until="load", timeout=60000)
        page.wait_for_timeout(3000)
        if c.get("verset"):
            # « verset »: N -> le verset N au centre de l'ecran, legerement surligne
            # (comme une selection), pour montrer ou il se trouve dans le chapitre
            page.evaluate("""n => {
                const v = [...document.querySelectorAll('p.verse')].find(
                    p => (p.querySelector('.vnum') || {}).textContent === String(n));
                if (!v) return;
                v.scrollIntoView({block: 'center'});
                v.style.background = 'rgba(214, 178, 106, 0.28)';
                v.style.borderRadius = '6px';
            }""", int(c["verset"]))
            page.wait_for_timeout(800)
        brut = chemin + ".brut.png"
        page.screenshot(path=brut)
        page.close()
        ecran = Image.open(brut).convert("RGB")
        if c.get("fond") and os.path.exists(c["fond"]):
            fond = Image.open(c["fond"]).convert("RGB")
            r = max(W / fond.width, H / fond.height)
            fond = fond.resize((int(fond.width * r) + 1, int(fond.height * r) + 1))
            fond = fond.crop((0, 0, W, H)).filter(ImageFilter.GaussianBlur(18))
            fond = Image.blend(fond, Image.new("RGB", (W, H), (8, 12, 10)), 0.55)
        else:
            fond = Image.new("RGB", (W, H), (11, 17, 15))
        h = 900
        w = int(ecran.width * h / ecran.height)
        ecran = ecran.resize((w, h), Image.LANCZOS)
        bord = 16
        cadre = Image.new("RGBA", (w + 2 * bord, h + 2 * bord), (0, 0, 0, 0))
        d = ImageDraw.Draw(cadre)
        d.rounded_rectangle([0, 0, w + 2 * bord - 1, h + 2 * bord - 1], radius=58, fill=(20, 20, 22, 255))
        masque = Image.new("L", (w, h), 0)
        ImageDraw.Draw(masque).rounded_rectangle([0, 0, w - 1, h - 1], radius=44, fill=255)
        cadre.paste(ecran, (bord, bord), masque)
        x, y = (W - cadre.width) // 2, (H - cadre.height) // 2
        ombre = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(ombre).rounded_rectangle([x + 10, y + 16, x + cadre.width + 10, y + cadre.height + 16],
                                                 radius=60, fill=(0, 0, 0, 150))
        ombre = ombre.filter(ImageFilter.GaussianBlur(20))
        out = fond.convert("RGBA")
        out.alpha_composite(ombre)
        out.alpha_composite(cadre, (x, y))
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        out.convert("RGB").save(chemin)
        os.remove(brut)
        print(f"✅ {chemin}")
    nav.close()
os.remove(LISTE)

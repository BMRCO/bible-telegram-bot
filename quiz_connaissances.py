"""quiz_connaissances.py : quiz de connaissance biblique (BC, 2 janv. 2027 :
« o quiz tinha que ser mais conhecimento biblico »).

Une question sur un fait, une personne ou un lieu de la Bible, trois reponses,
puis la bonne reponse et le verset LSG 1910 qui la prouve. Les questions reprennent
les mots et les temps de la LSG (BC). Liste : data/quiz_connaissances.json (n : niveau 1 a 3, p : question,
o : reponses, a : indice de la bonne, r : reference). Le verset est lu dans
bible/lsg1910.json au moment du rendu. Le dessin commun vient de quiz_post.py.
"""
import json
import os
import sys

from PIL import ImageDraw, ImageFont

import lire_comprendre as lc
import quiz_post as qp

ICI = os.path.dirname(os.path.abspath(__file__))
LISTE = os.path.join(ICI, "data", "quiz_connaissances.json")
NIVEAUX = {1: "Facile", 2: "Moyen", 3: "Difficile"}
THEMES = ["psaumes", "promesses", "jesus", "propheties", "protection", "proverbes"]   # couleurs
PROGRES = os.path.join(ICI, "progress_quiz_connaissances.json")
SEC_QUESTION, SEC_COUNT, SEC_REVEAL = 7, 6, 10
W, H = qp.W, qp.H


def questions():
    return json.load(open(LISTE, encoding="utf-8"))


def preparer(q):
    v = lc.verset(q["r"]).strip()
    return dict(q, t="connaissance", p=qp.typographie(q["p"]), o=[qp.typographie(o) for o in q["o"]],
                q=qp.typographie(v))


def centre(d, y, txt, f, col, larg=W):
    d.text(((larg - d.textlength(txt, font=f)) / 2, y), txt, font=f, fill=col)


def dessiner(theme, q, phase, count_left=None, n_opts=None, bar=None):
    BG, GOLD, REF, TXT, SIL = qp.palette_quiz(theme)
    ciel = qp.ciel_quiz(theme, q)
    img = ciel[0].copy() if ciel else qp.gradient(BG, tuple(max(0, c - 6) for c in BG))
    d = ImageDraw.Draw(img)
    M = 60
    d.rounded_rectangle([M, M, W - M, H - M], radius=28, outline=GOLD, width=4)
    f_k = ImageFont.truetype(qp.FONT_SERIF_BOLD, 62)
    kw = qp._tracked(d, "QUIZ", f_k, 150, GOLD, tracking=16)
    ly, ecart = 150 + 62 * 0.40, kw / 2 + 44
    d.line([(W / 2 - ecart - 92, ly), (W / 2 - ecart, ly)], fill=GOLD, width=3)
    d.line([(W / 2 + ecart, ly), (W / 2 + ecart + 92, ly)], fill=GOLD, width=3)
    centre(d, 250, f"Connaissance de la Bible · {NIVEAUX[q['n']]}", ImageFont.truetype(qp.FONT_SANS, 34), SIL)

    larg, x0, x1 = W - 2 * M - 180, 170, W - 170      # hors de la colonne des boutons
    revele = phase == "reveal"
    # la question
    f_q, lignes = qp.fit_font(d, q["p"], qp.FONT_SERIF, larg, 200 if revele else 420, 50 if revele else 78, 34, 18)
    hq = len(lignes) * (f_q.size + 18)
    y = 350 if revele else 360 + max(0, (440 - hq) // 2)
    for ln in lignes:
        centre(d, y, ln, f_q, SIL if revele else TXT)
        y += f_q.size + 18

    if not revele:
        y = 840
        f_o = ImageFont.truetype(qp.FONT_SERIF, 50)
        while max(d.textlength(o, font=f_o) for o in q["o"]) > x1 - x0 - 150:
            f_o = ImageFont.truetype(qp.FONT_SERIF, f_o.size - 2)
        f_key = ImageFont.truetype(qp.FONT_SERIF_BOLD, 42)
        for i, o in enumerate(q["o"] if n_opts is None else q["o"][:n_opts]):
            d.rounded_rectangle([x0, y, x1, y + 126], radius=18, outline=tuple(int(c * 0.6) for c in GOLD), width=2)
            d.text((x0 + 56, y + 63), chr(65 + i), font=f_key, fill=GOLD, anchor="mm")
            d.text((x0 + 112, y + 63), o, font=f_o, fill=TXT, anchor="lm")
            y += 126 + 28
        y = 840 + 3 * 154
        if phase == "count":
            centre(d, y + 10, str(count_left), ImageFont.truetype(qp.FONT_SERIF_BOLD, 104), GOLD)
            bx0, bx1, by = x0 + 60, x1 - 60, y + 152
            d.rounded_rectangle([bx0, by, bx1, by + 12], radius=6, fill=tuple(int(c * 0.28) for c in GOLD))
            plein = bx0 + int((bx1 - bx0) * max(0.0, min(1.0, bar or 0)))
            if plein > bx0 + 8:
                d.rounded_rectangle([bx0, by, plein, by + 12], radius=6, fill=GOLD)
        elif n_opts is None:
            centre(d, y + 40, "A, B ou C ?", ImageFont.truetype(qp.FONT_SANS, 40), SIL)
    else:
        bonne = q["o"][q["a"]]
        f_b = ImageFont.truetype(qp.FONT_SERIF_BOLD, 72)
        while d.textlength(bonne, font=f_b) > x1 - x0 - 90:
            f_b = ImageFont.truetype(qp.FONT_SERIF_BOLD, f_b.size - 2)
        d.rounded_rectangle([x0, 620, x1, 780], radius=20, outline=GOLD, width=5)
        d.text((W / 2, 700), bonne, font=f_b, fill=GOLD, anchor="mm")
        f_v, lv = qp.fit_font(d, f"«\u00a0{q['q']}\u00a0»", qp.FONT_SERIF, larg, 520, 54, 32, 16)
        hv = len(lv) * (f_v.size + 16)
        y = 850 + max(0, (520 - hv) // 2)
        for ln in lv:
            centre(d, y, ln, f_v, TXT)
            y += f_v.size + 16
        centre(d, y + 34, q["r"], ImageFont.truetype(qp.FONT_SERIF_BOLD, 46), GOLD)
    f_p = ImageFont.truetype(qp.FONT_SANS, 30)
    d.text((M + 40, H - M - 62), "LSG 1910", font=f_p, fill=SIL)
    d.text((W - M - 40 - d.textlength("LaBible.app", font=f_p), H - M - 62), "LaBible.app", font=f_p, fill=GOLD)
    return img


def video(theme, q, sortie, musique=None):
    """Le montage de quiz_post.build_video (etoiles, zoom, musique), avec ce dessin
    et ces durees : la question est courte, la reponse porte un verset a lire."""
    qp.draw_frame = dessiner
    qp.SEC_QUESTION, qp.SEC_COUNT, qp.SEC_REVEAL = SEC_QUESTION, SEC_COUNT, SEC_REVEAL
    qp.TOTAL_SEC = SEC_QUESTION + SEC_COUNT + SEC_REVEAL
    qp.build_video(theme, q, sortie, musique)
    return sortie


HASHTAGS = "#QuizBiblique #Bible #ParoleDeDieu #LouisSegond #LaBibleApp"


def legendes(q):
    """La question et les trois reponses ; la bonne reponse n'est pas dans la
    legende (sauf tout en bas de la description YouTube et sur Pinterest)."""
    choix = "\n".join(f"{chr(65 + i)}. {o}" for i, o in enumerate(q["o"]))
    tete = f"Quiz biblique : {q['p']}\n\n{choix}\n\nLa réponse, avec le verset, à la fin de la vidéo."
    bonne = f"Réponse : {q['o'][q['a']]}\n« {q['q']} »\n{q['r']} (LSG 1910)"
    return {
        "fb": f"{tete}\n\n📖 Lisez la Bible sur https://labible.app\n\n{HASHTAGS}",
        "ig": f"{tete}\n\n📖 LaBible.app : lien en bio.\n\n{HASHTAGS}",
        "threads": f"{tete}\n\n📖 labible.app",
        "yt": f"{tete}\n\n📖 Lisez la Bible Louis Segond 1910, gratuite : https://labible.app\n\n"
              f"{bonne}\n\n{HASHTAGS}",
        "pin": f"{q['p']}\n\n{bonne}\n\nLaBible.app, la Bible Louis Segond 1910, gratuite.",
    }


def main():
    from bot import finaliser, publier, signaler_echec
    essai = "--essai" in sys.argv
    liste = questions()
    prog = json.load(open(PROGRES, encoding="utf-8")) if os.path.exists(PROGRES) else {"rang": 0}
    rang = prog["rang"]
    if rang >= len(liste):
        signaler_echec("Quiz", "liste de questions terminée, rien publié : en ajouter dans data/quiz_connaissances.json")
        finaliser("quiz")
        return
    qp.bank = qp.load_json(qp.QUIZ_FILE)
    qp.QUIZ_URL = "https://labible.app"          # lien de l'epingle
    q, theme = preparer(liste[rang]), THEMES[rang % len(THEMES)]
    txt = legendes(q)
    q.update(titre_yt=f"Quiz biblique : {q['p']} | Bible LSG 1910", desc_yt=txt["yt"],
             sous_titre=f"Connaissance de la Bible · {NIVEAUX[q['n']]}")
    if len(q["titre_yt"]) > 100:
        q["titre_yt"] = f"Quiz biblique : {q['p']}"
    print(f"🎯 Question {rang + 1}/{len(liste)} : {q['p']}\n   {q['o'][q['a']]} ({q['r']})")
    fichier = video(theme, q, "/tmp/quiz_du_jour.mp4", qp.pick_music(rang))
    if essai:
        print(q["titre_yt"], "\n", txt["yt"])
        return
    publier("Facebook quiz", qp.fb_reel, fichier, txt["fb"])
    lien = publier("Hébergement vidéo quiz", qp.upload_video_public, fichier)
    publier("Instagram quiz", qp.ig_reel, lien, txt["ig"])
    publier("Threads quiz", qp.threads_reel, lien, txt["threads"])
    publier("YouTube quiz", qp.yt_upload, fichier, theme, q, rang)
    image = "/tmp/quiz_reponse.png"
    dessiner(theme, q, "reveal").save(image)
    publier("Pinterest quiz", qp.pinterest_pin, image, f"Quiz biblique : {q['p']}", txt["pin"])
    json.dump({"rang": rang + 1}, open(PROGRES, "w", encoding="utf-8"))      # apres publication
    finaliser("quiz")


if __name__ == "__main__":
    main()

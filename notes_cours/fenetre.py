"""Amphi — fenêtre principale.

Lancement : pythonw -m notes_cours.fenetre [enregistrement…]
Le traitement tourne dans un processus séparé (python -m notes_cours --evenements …) :
la fenêtre reste fluide, on peut annuler, et la RAM est rendue à la fin.
"""
from __future__ import annotations

import ctypes
import functools
import datetime as dt
import json
import os
import queue
import random
import re
import subprocess
import sys
import threading
import time
import math
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox
from tkinter import font as tkfont

from .config import RACINE_OUTIL, Config
from .i18n import t
from . import lisse
from .mascotte import Bande
from .texte import hms

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    Base = TkinterDnD.Tk
except Exception:  # glisser-déposer indisponible : la fenêtre marche quand même
    DND_FILES, Base = None, tk.Tk

# --- Thème -----------------------------------------------------------------
# Palette sombre inspirée des couleurs système d'Apple (fond, surfaces, bleu système).
FOND = "#161618"
CARTE = "#232326"
CARTE2 = "#2f2f33"
BORD = "#3a3a3f"
TEXTE = "#f5f5f7"
DISCRET = "#98989f"
ACCENT = "#0a84ff"
ACCENT2 = "#409cff"
VERT = "#30d158"
ROUGE = "#ff453a"
JAUNE = "#ffd60a"
POLICE = "Segoe UI Variable Text"
TITRE = "Segoe UI Variable Display"
RAYON = 12

AUDIO = (".m4a", ".mp3", ".wav", ".aac", ".ogg", ".opus", ".flac", ".wma", ".mp4", ".webm", ".amr", ".3gp")
LOG = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "notes-auto" / "dernier-traitement.log"
SPINNER = "◐◓◑◒"

ETAPE_DE = {"supports": "supports", "modele": "modele", "transcription": "transcription",
            "alignement": "alignement", "insistances": "insistances", "llm": "llm", "partie": "notes",
            "insistance": "points", "synthese": "synthese", "notion": "notion"}

ETAPES = [
    ("supports", t("Supports de cours")),
    ("modele", t("Modèle de transcription")),
    ("transcription", t("Transcription de l'audio")),
    ("alignement", t("Alignement sur le support")),
    ("insistances", t("Repérage des insistances")),
    ("llm", t("Réveil du rédacteur (LLM)")),
    ("notes", t("Rédaction des notes")),
    ("points", t("Points importants")),
    ("synthese", t("Synthèse finale")),
    ("notion", t("Envoi sur Notion")),
]

ASTUCES = [
    t("Tu peux réduire la fenêtre : le hibou continue de bosser."),
    t("Le PC ne se mettra pas en veille tant que le traitement tourne."),
    t("Ferme les jeux et le navigateur : le rédacteur a besoin de RAM."),
    t("Si le prof dépose le support plus tard : « Refaire » sur la séance."),
    t("Les horodatages des points importants renvoient au moment exact de l'audio."),
    t("🆕 dans les notes : dit seulement à l'oral, absent du support."),
    t("Chaque phrase des notes est vérifiée : ses mots-clés doivent figurer dans l'audio ou le support."),
    t("L'audio et la transcription restent sur ton PC. Seules les notes partent sur Notion."),
]

ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001


def onedrives() -> list[Path]:
    """Dossiers OneDrive du compte, celui de l'école d'abord."""
    return sorted((d for d in Path.home().glob("OneDrive*") if d.is_dir()), key=lambda d: " - " not in d.name)


def garder_eveille(oui: bool):
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if oui else 0))
    except Exception:
        pass


def duree_txt(s: float | None) -> str:
    if s is None:
        return "…"
    s = int(s)
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min"
    return f"{s // 3600} h {s % 3600 // 60:02d}"


# --- Petits composants -----------------------------------------------------

def _pilule(cv: tk.Canvas, x1, y1, x2, y2, r, couleur, tag):
    """Rectangle aux coins arrondis, lissé (image Pillow mise en cache)."""
    larg, haut = round(x2 - x1), round(y2 - y1)
    if larg < 1 or haut < 1:
        return
    img = lisse.pilule(larg, haut, round(min(r, larg / 2, haut / 2), 1), couleur)
    cv.create_image(round(x1), round(y1), image=img, anchor="nw", tags=tag)


class Bouton(tk.Canvas):
    """Bouton en forme de pilule, avec survol et appui."""

    def __init__(self, parent, texte, commande, principal=False, petit=False, **kw):
        police = tkfont.Font(family=POLICE, size=9 if petit else 11, weight="bold" if principal else "normal")
        padx, h = (12, 28) if petit else (20, 38)
        larg = police.measure(texte) + 2 * padx
        try:
            fond_parent = parent.cget("bg")
        except tk.TclError:
            fond_parent = FOND
        super().__init__(parent, width=larg, height=h, bg=fond_parent, highlightthickness=0,
                         cursor="hand2", **kw)
        self.couleurs = (ACCENT, ACCENT2, "#0071e3") if principal else (CARTE2, BORD, "#26262a")
        self.larg, self.h = larg, h
        self.create_text(larg / 2, h / 2, text=texte, fill=TEXTE, font=police, tags="txt")
        self._peindre(0)
        self.bind("<Enter>", lambda e: self._peindre(1))
        self.bind("<Leave>", lambda e: self._peindre(0))
        self.bind("<ButtonPress-1>", lambda e: self._peindre(2))
        self.bind("<ButtonRelease-1>", lambda e: (self._peindre(1), commande()))

    def _peindre(self, etat: int):
        if not self.winfo_exists():
            return
        self.delete("fond")
        _pilule(self, 0, 0, self.larg, self.h, self.h / 2, self.couleurs[etat], "fond")
        self.tag_lower("fond")


def carte(parent, **kw) -> tk.Frame:
    """Surface aux coins arrondis, sans bordure (les coins sont des masques posés par-dessus)."""
    f = tk.Frame(parent, bg=CARTE, **kw)
    try:
        fond = parent.cget("bg")
    except tk.TclError:
        fond = FOND
    r = RAYON
    for relx, rely, ancre, ox, oy in ((0, 0, "nw", 0, 0), (1, 0, "ne", -r, 0),
                                      (0, 1, "sw", 0, -r), (1, 1, "se", -r, -r)):
        coin = tk.Canvas(f, width=r, height=r, bg=fond, highlightthickness=0)
        coin.create_image(ox, oy, image=lisse.pilule(2 * r, 2 * r, r, CARTE, fond), anchor="nw")
        coin.place(relx=relx, rely=rely, anchor=ancre)
    return f


def _texte(lbl: tk.Label, txt: str):
    """Change le texte d'un label seulement s'il est différent (sinon Tk refait la mise en page)."""
    if lbl.cget("text") != txt:
        lbl.config(text=txt)


class Retenu(tk.Canvas):
    """Canvas redessiné à chaque image mais sans tout effacer : le n-ième élément dessiné réutilise
    le n-ième élément de l'image précédente, et Tk n'est sollicité que pour ce qui a changé."""

    def _debut(self):
        self._n = 0
        if not hasattr(self, "_elems"):
            self._elems = []

    def _el(self, genre: str, *coords, **opts):
        coords = tuple(round(c) for c in coords)
        i, self._n = self._n, self._n + 1
        if i < len(self._elems) and self._elems[i][0] == genre:
            _, iid, c0, o0 = self._elems[i]
            diff = {k: v for k, v in opts.items() if o0.get(k) is not v and o0.get(k) != v}
            if diff:
                self.itemconfig(iid, **diff)
            if coords != c0 or "image" in diff:  # Tk ne repeint pas toujours une image changée sur place
                self.coords(iid, *coords)
            self._elems[i] = (genre, iid, coords, opts)
            return
        for _, iid, _, _ in self._elems[i:]:  # la structure a changé : on recrée la suite
            self.delete(iid)
        del self._elems[i:]
        iid = getattr(self, "create_" + genre)(*coords, **opts)
        self._elems.append((genre, iid, coords, opts))

    def _fin(self):
        for _, iid, _, _ in self._elems[self._n:]:
            self.delete(iid)
        del self._elems[self._n:]

    def _pil(self, x1, y1, x2, y2, r, couleur):
        larg, haut = round(x2 - x1), round(y2 - y1)
        if larg >= 1 and haut >= 1:
            self._el("image", x1, y1, image=lisse.pilule(larg, haut, round(min(r, larg / 2, haut / 2), 1), couleur),
                     anchor="nw")


class Barre(Retenu):
    """Barre de progression arrondie avec reflet animé."""

    def __init__(self, parent, largeur=420, hauteur=10, couleur=ACCENT):
        super().__init__(parent, width=largeur, height=hauteur, bg=CARTE, highlightthickness=0)
        self.l, self.h, self.couleur = largeur, hauteur, couleur
        self.valeur = 0.0
        self.affiche = 0.0
        self.indetermine = False
        self.t = 0
        self._anim()

    def regler(self, v: float | None):
        if v is None:
            self.indetermine = True
        else:
            self.indetermine = False
            self.valeur = max(0.0, min(1.0, v))

    def _anim(self):
        if not self.winfo_exists():
            return
        if not _visible(self):
            self.after(400, self._anim)
            return
        self.t += 1
        self.affiche += (self.valeur - self.affiche) * 0.15
        self._debut()
        r = self.h / 2
        self._pil(0, 0, self.l, self.h, r, CARTE2)
        if self.indetermine:
            x = (self.t * 6) % (self.l + 120) - 120
            self._pil(max(x, 0), 0, min(x + 120, self.l), self.h, r, self.couleur)
        else:
            w = round(self.affiche * self.l)
            if w > self.h:
                self._pil(0, 0, w, self.h, r, self.couleur)
                sx = (self.t * 5) % (w + 80) - 40  # reflet qui glisse
                if min(sx + 40, w) - max(sx, 0) > self.h:
                    self._pil(max(sx, 0), 0, min(sx + 40, w), self.h, r, ACCENT2)
        self._fin()
        self.after(40, self._anim)


def _mix(c1: str, c2: str, t: float) -> str:
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    t = max(0.0, min(1.0, t))
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def _visible(w: tk.Misc) -> bool:
    """Faux si la fenêtre est réduite ou le widget caché : inutile d'animer ce qu'on ne voit pas."""
    try:
        return w.winfo_ismapped() and w.winfo_toplevel().state() != "iconic"
    except tk.TclError:
        return False


@functools.lru_cache(maxsize=48)
def _anneau(r: int, ep: int, p: float, ss: int = 3):
    """Anneau de progression lissé : dessiné 3× plus grand avec Pillow puis réduit (Tk ne lisse pas).

    Coûteux : appelé avec p arrondi au millième, il n'est recalculé que quand l'arc avance
    d'environ un demi-pixel (le point qui bat en tête est dessiné à part)."""
    from PIL import Image, ImageDraw, ImageTk
    taille = (2 * r + ep + 4) * ss
    img = Image.new("RGBA", (taille, taille), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = taille / 2
    R, E = r * ss, ep * ss
    boite = (c - R - E / 2, c - R - E / 2, c + R + E / 2, c + R + E / 2)
    d.ellipse(boite, outline=CARTE2, width=E)
    if p > 0.003:
        fin = -90 + min(p, 0.9999) * 360  # Pillow : 0° à droite, sens horaire
        d.arc(boite, start=-90, end=fin, fill=ACCENT, width=E)
        for ang in (-90, fin):  # bouts arrondis
            x, y = c + R * math.cos(math.radians(ang)), c + R * math.sin(math.radians(ang))
            d.ellipse((x - E / 2, y - E / 2, x + E / 2, y + E / 2), fill=ACCENT)
    img = img.resize((taille // ss, taille // ss), Image.LANCZOS)
    return ImageTk.PhotoImage(img)


class Decompte(Retenu):
    """Compte à rebours du cours : anneau de progression + frise où le hibou avance jusqu'à la fin.

    Sans cours connu (enregistrement libre), l'anneau fait un tour par heure enregistrée.
    """

    H = 214

    def __init__(self, parent, cours, duree, bande):
        super().__init__(parent, height=self.H, bg=FOND, highlightthickness=0)
        self.cours, self.duree, self.bande = cours, duree, bande
        self.affiche = 0.0       # progression affichée (animée vers la vraie)
        self.t = 0
        self.jalons: set = set()
        from .mascotte import Images, sprite, COULEURS
        self._images, self._sprite, self._coul = Images(), sprite, COULEURS
        self._anim()

    def progression(self) -> float:
        if self.cours:
            total = (self.cours.fin - self.cours.debut).total_seconds()
            fait = (dt.datetime.now() - self.cours.debut).total_seconds()
            return max(0.0, min(1.0, fait / total)) if total > 0 else 0.0
        return (self.duree() % 3600) / 3600

    def _jalons(self, p: float):
        if not self.cours:
            return
        reste = (self.cours.fin - dt.datetime.now()).total_seconds()
        messages = [(0.25, t("Un quart du cours déjà !")), (0.5, t("Mi-temps ! On tient le bon bout.")),
                    (0.75, t("Trois quarts, la fin approche."))]
        for seuil, txt in messages:
            if p >= seuil and seuil not in self.jalons:
                self.jalons.add(seuil)
                if p < seuil + 0.05:  # pas d'annonce en rafale si on ouvre l'écran en plein cours
                    self.bande.dire(txt, 5)
        if 0 < reste <= 600 and "10min" not in self.jalons:
            self.jalons.add("10min")
            self.bande.dire(t("Plus que 10 minutes !"), 5)
            for a in self.bande.amis:
                a.emote("★")

    def _anim(self):
        if not self.winfo_exists():
            return
        self.t += 1
        vraie = self.progression()
        self.affiche += (vraie - self.affiche) * (0.06 if self.t < 90 else 0.2)  # balayage d'ouverture
        self._jalons(vraie)
        if _visible(self):
            self._dessiner()
        self.after(66, self._anim)

    def _dessiner(self):
        self._debut()
        w = max(self.winfo_width(), 600)
        p = self.affiche
        # --- anneau ---
        cx, cy, r, ep = 120, self.H / 2, 92, 16
        self._el("image", cx, cy, image=_anneau(r, ep, round(p, 3)))
        if p > 0.003:  # point lumineux qui bat en tête de l'arc
            pouls = round(4 * (math.sin(self.t / 4) + 1)) / 8
            a = math.radians(-90 + min(p, 0.9999) * 360)
            g = round(4 + pouls * 3)
            img = lisse.pilule(2 * g, 2 * g, g, _mix(ACCENT, "#ffffff", 0.5 + pouls * 0.5))
            self._el("image", round(cx + r * math.cos(a)), round(cy + r * math.sin(a)), image=img)
        # texte au centre
        if self.cours:
            reste = max(0, (self.cours.fin - dt.datetime.now()).total_seconds())
            grand = hms(reste) if reste >= 3600 else f"{int(reste) // 60:02d}:{int(reste) % 60:02d}"
            petit = "restantes" if reste > 0 else "cours fini"
        else:
            grand, petit = hms(self.duree()), t("enregistré")
        self._el("text", cx, cy - 6, text=grand, fill=TEXTE, font=(TITRE, 26 if len(grand) > 5 else 30, "bold"))
        self._el("text", cx, cy + 26, text=petit, fill=DISCRET, font=(POLICE, 10))

        # --- colonne de droite ---
        x0 = 270
        enreg = hms(self.duree())
        clignote = (self.t // 10) % 2 == 0
        self._el("oval", x0, 34, x0 + 10, 44, fill=ROUGE if clignote else _mix(ROUGE, FOND, 0.6), outline="")
        self._el("text", x0 + 18, 39, text=f"Enregistrement  {enreg}", anchor="w", fill=TEXTE,
                         font=(POLICE, 12, "bold"))
        if self.cours:
            c = self.cours
            self._el("text", x0, 68, anchor="w", fill=DISCRET, font=(POLICE, 10),
                             text=t('{0:%H:%M} → {1:%H:%M}   ·   {2} % du cours', c.debut, c.fin, round(self.progression() * 100)))
            self._frise(x0, w - 24, 140, c)
        else:
            self._el("text", x0, 68, anchor="w", fill=DISCRET, font=(POLICE, 10),
                             text=t("Enregistrement libre : l'anneau fait un tour par heure."))
            self._frise(x0, w - 24, 140, None)
        self._fin()

    def _frise(self, x1, x2, y, c):
        """Piste horizontale : le hibou marche du début à la fin du cours."""
        p = self.affiche
        self._pil(x1, y - 4, x2, y + 4, 4, CARTE2)
        xp = x1 + (x2 - x1) * p
        if xp - x1 > 8:
            self._pil(x1, y - 4, xp, y + 4, 4, ACCENT)
        if c:  # graduations tous les quarts d'heure
            total = (c.fin - c.debut).total_seconds()
            self._el("text", x1, y + 30, text=f"{c.debut:%H:%M}", fill=DISCRET, font=(POLICE, 8), anchor="w")
            self._el("text", x2, y + 30, text=f"{c.fin:%H:%M}", fill=DISCRET, font=(POLICE, 8), anchor="e")
            heure = c.debut.replace(minute=c.debut.minute // 15 * 15, second=0, microsecond=0)
            while heure < c.fin and total > 0:
                if heure > c.debut:
                    xq = x1 + (x2 - x1) * (heure - c.debut).total_seconds() / total
                    plein = heure.minute == 0
                    self._el("line", xq, y + 9, xq, y + (17 if plein else 13), fill=BORD, width=1)
                    if plein and xq - x1 > 60 and x2 - xq > 60:
                        self._el("text", xq, y + 30, text=f"{heure:%H:%M}", fill=DISCRET, font=(POLICE, 8))
                heure += dt.timedelta(minutes=15)
        # drapeau d'arrivée
        for i in range(3):
            for j in range(2):
                coul = TEXTE if (i + j) % 2 == 0 else FOND
                self._el("rectangle", x2 - 12 + i * 4, y - 34 + j * 4, x2 - 8 + i * 4, y - 30 + j * 4,
                                      fill=coul, outline="")
        self._el("line", x2 - 12, y - 34, x2 - 12, y - 6, fill=DISCRET, width=2)
        # le hibou qui marche
        marche = (self.t // 4) % 2 == 0
        lignes = self._sprite("pas1" if marche else "pas2", yeux_fermes=(self.t % 70) < 3)
        img = self._images.get(lignes, self._coul, 3, False)
        self._el("image", xp - 21, y - 6 - (2 if marche else 0), image=img, anchor="sw")


def _pilule_canvas(cv, x1, y1, x2, y2, r, couleur):
    _pilule(cv, x1, y1, x2, y2, r, couleur, "")


# --- Application -----------------------------------------------------------

class Amphi(Base):
    def __init__(self, fichiers: list[str]):
        super().__init__()
        self.title("Amphi")
        self.configure(bg=FOND)
        self.geometry("860x920")
        self.minsize(760, 820)
        try:
            from .icone import ICONE, generer
            self.iconbitmap(default=str(ICONE if ICONE.exists() else generer()))
        except Exception:
            pass
        self.conf = Config()
        from .enregistrement import Enregistreur
        self.enreg = Enregistreur()
        self.cours_planning = []
        self.deja_auto: set = set()
        self.bandeau = None
        self.en_attente: Path | None = None
        self.ecran: str | None = None
        self.rejeu = False
        self.evts: dict[str, dict] = {}
        self.direct_txt = ""
        self.nom_traitement = ""
        self.etape_active = None
        self.cours_ecoute = None
        self.proc_direct: subprocess.Popen | None = None
        self.supports_ecoute: list | None = None
        self.alertes_supports: list = []
        self.supports_annonces: set = set()
        self.direct_info: dict = {}
        self.proc: subprocess.Popen | None = None
        self.file: queue.Queue = queue.Queue()
        self.t_spin = 0

        self.zone = tk.Frame(self, bg=FOND)
        self.zone.pack(fill="both", expand=True, padx=28, pady=(22, 0))

        self.sol = tk.Canvas(self, height=200, bg=FOND, highlightthickness=0)
        self.sol.pack(fill="x", side="bottom", before=self.zone)
        self.hibou = Bande(self.sol, sol=186, accent=ACCENT)  # le hibou et ses amis
        self.hibou.dire(t("Salut ! Donne-moi un enregistrement de cours."), 6)

        if DND_FILES:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._depose)

        self.protocol("WM_DELETE_WINDOW", self._fermer)
        self._spin()
        audios = [f for f in fichiers if f.lower().endswith(AUDIO)]
        if audios:
            self.preparation(Path(audios[0]))
        else:
            self.accueil()
        self.after(2000, self._ranger_auto)
        self.after(1000, self._charger_planning_fond)
        self.after(6000, self._surveiller_cours)

    # -- écoute : enregistrement du cours avec le micro ---------------------
    def _charger_planning_fond(self):
        def travail():
            from . import planning
            try:
                self.cours_planning = planning.charger(self.conf.planning_url) if self.conf.planning_url else []
            except Exception:
                pass
        threading.Thread(target=travail, daemon=True).start()
        self.after(60 * 60 * 1000, self._charger_planning_fond)

    def auto_actif(self) -> bool:
        return bool((self.conf.brut.get("enregistrement") or {}).get("auto", True))

    def cours_en_cours(self):
        now = dt.datetime.now()
        return next((c for c in self.cours_planning
                     if c.debut <= now < c.fin and self.conf.matiere_du_cours(c.titre)), None)

    def prochain_cours(self):
        now = dt.datetime.now()
        return next((c for c in self.cours_planning
                     if c.debut > now and self.conf.matiere_du_cours(c.titre)), None)

    def occupe(self) -> bool:
        return bool(self.proc and self.proc.poll() is None)

    def _surveiller_cours(self):
        self.after(20000, self._surveiller_cours)
        if not self.auto_actif() or self.enreg.actif or self.bandeau:
            return
        now = dt.datetime.now()
        for c in self.cours_planning:
            cle = (c.titre, c.debut)
            if cle in self.deja_auto or not self.conf.matiere_du_cours(c.titre):
                continue
            if c.debut <= now < min(c.fin, c.debut + dt.timedelta(minutes=20)):
                self.deja_auto.add(cle)
                self._compte_a_rebours(c)
                return

    def _compte_a_rebours(self, c, secondes=30):
        self.deiconify()
        self.lift()
        self._alerter()
        b = tk.Frame(self, bg=ACCENT)
        b.pack(fill="x", side="top", before=self.zone)
        self.bandeau = b
        lbl = tk.Label(b, bg=ACCENT, fg="white", font=(POLICE, 11, "bold"))
        lbl.pack(side="left", padx=16, pady=10)
        reste = {"s": secondes}

        def fermer():
            if b.winfo_exists():
                b.destroy()
            self.bandeau = None

        def annuler():
            fermer()
            self.hibou.dire(t("OK, pas d'enregistrement pour ce cours."))

        def go():
            fermer()
            self.ecoute(c)

        def tick():
            if self.bandeau is not b:
                return
            if reste["s"] <= 0:
                go()
                return
            lbl.config(text=t('{0} commence · enregistrement dans {1} s', c.code, reste['s']))
            reste["s"] -= 1
            self.after(1000, tick)

        Bouton(b, t("Pas cette fois"), annuler, petit=True).pack(side="right", padx=(6, 12))
        Bouton(b, t("Maintenant"), go, petit=True).pack(side="right")
        self.hibou.dire(t('{0} commence, je prépare mes oreilles.', c.code), 8)
        tick()

    def ecoute(self, cours=None):
        if self.enreg.actif:
            return
        cours = cours or self.cours_en_cours()
        code = cours.code if cours else "cours"
        chemin = self.conf.output_root / "_enregistrements" / f"{dt.datetime.now():%Y-%m-%d_%Hh%M}_{code}.wav"
        try:
            self.enreg.demarrer(chemin)
        except Exception as e:
            messagebox.showerror("Amphi", t("Impossible d'utiliser le micro :\n{0}\n\nVérifie Paramètres Windows > Confidentialité > Microphone (autoriser les applications de bureau).", e))
            return
        garder_eveille(True)
        self.cours_ecoute = cours
        self.auto_stop = tk.BooleanVar(value=cours is not None)
        self._lancer_direct(chemin, cours)
        self.supports_ecoute = None
        self._surveiller_supports_ecoute()
        self._veille_fin_cours()
        self.ecran_ecoute()

    # -- transcription en direct (pendant l'enregistrement) ----------------------
    def _lancer_direct(self, chemin: Path, cours):
        self.direct_info = {}
        if self.proc_direct and self.proc_direct.poll() is None:
            return  # la précédente finit encore sa transcription
        if self.conf.whisper.get("direct") is False:
            return
        m = self.conf.matiere_du_cours(cours.titre) if cours else None
        exe = Path(sys.executable)
        if exe.name.lower() == "pythonw.exe":
            exe = exe.with_name("python.exe")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1",
                   HF_HUB_DISABLE_SYMLINKS_WARNING="1", PYTHONPATH=str(RACINE_OUTIL))
        drapeaux = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
        self.chemin_direct = chemin
        self.direct_info = {"etat": "demarrage"}
        journal = open(LOG.with_name("direct.log"), "w", encoding="utf-8")
        self.proc_direct = subprocess.Popen(
            [str(exe), "-m", "notes_cours.direct", str(chemin), *(["--matiere", m.cle] if m else [])],
            cwd=str(RACINE_OUTIL), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", creationflags=drapeaux)
        proc, info = self.proc_direct, self.direct_info

        def lire():
            for ligne in proc.stdout:
                if ligne.startswith("@@DIRECT "):
                    try:
                        info.update(json.loads(ligne[9:]))
                    except json.JSONDecodeError:
                        pass
                else:
                    journal.write(ligne)
                    journal.flush()
            journal.close()
            if info.get("etat") != "fini":
                info["etat"] = "erreur"
        threading.Thread(target=lire, daemon=True).start()
        self._gerer_direct()

    def _gerer_direct(self):
        """Pause de la transcription en direct pendant qu'un autre cours passe dans Qwen (8 Go de RAM)."""
        p = self.proc_direct
        if not p or p.poll() is not None:
            return
        from .direct import chemins
        pause = chemins(self.chemin_direct)[1]
        if self.occupe():
            pause.touch()
        else:
            pause.unlink(missing_ok=True)
        self.after(2000, self._gerer_direct)

    def _texte_direct(self) -> str:
        i = getattr(self, "direct_info", {}) or {}
        et = i.get("etat")
        if not et:
            return ""
        if self.occupe() and et not in ("fini", "erreur"):
            return t("Transcription en direct en pause pendant la rédaction de l'autre cours")
        if et == "demarrage" or et == "modele":
            return t("Préparation de la transcription en direct…") + (
                "" if i.get("cache", True) else t(" (1er usage : téléchargement du modèle)"))
        if et == "pret":
            return t("Transcription en direct prête : elle démarre après 30 s de cours")
        if et == "texte":
            retard = i.get("retard") or 0
            r = t("à jour") if retard < 60 else t('{0} de retard', duree_txt(retard))
            texte = (i.get("texte") or "").strip()
            if len(texte) > 240:  # derniers mots, coupés au début d'un mot
                texte = "… " + texte[-240:].split(" ", 1)[-1]
            return t("Transcrit en direct jusqu'à {0} ({1})\n« {2} »", hms(i.get('pos') or 0), r, texte)
        if et == "erreur":
            return t("Transcription en direct arrêtée : elle sera faite après le cours")
        return ""

    def _apres_direct(self, suite):
        """Attend que la transcription en direct ait fini les dernières secondes, puis lance la suite."""
        p = self.proc_direct
        if not p or p.poll() is not None:
            return suite()
        self.vider()
        self.ecran = "attente_direct"
        self.titre(t("Encore un instant…"), t("Je transcris les dernières minutes du cours avant de rédiger."))
        lbl = tk.Label(self.zone, text="", bg=FOND, fg=TEXTE, font=(POLICE, 11), justify="left", wraplength=760)
        lbl.pack(anchor="w", pady=10)
        self.hibou.changer("ecrit", t("Je termine la transcription."))

        def attendre():
            if not lbl.winfo_exists():
                return
            if p.poll() is not None:
                return suite()
            lbl.config(text=self._texte_direct())
            self.after(1000, attendre)
        attendre()

    def _veille_fin_cours(self):
        """Arrêt automatique à la fin du cours, quel que soit l'écran affiché."""
        if not self.enreg.actif:
            return
        c = self.cours_ecoute
        if c and self.auto_stop.get() and dt.datetime.now() >= c.fin:
            self._fin_ecoute(True)
            return
        self.after(1000, self._veille_fin_cours)

    def _lien_autre(self, parent):
        """Petit encart pour passer de l'écoute au traitement (et inversement) quand les deux tournent."""
        support = tk.Frame(parent, bg=FOND)  # toujours en haut ; l'encart s'y affiche ou disparaît
        support.pack(fill="x")
        cadre = tk.Frame(support, bg=CARTE2, cursor="hand2")
        lbl = tk.Label(cadre, text="", bg=CARTE2, fg=TEXTE, font=(POLICE, 10), cursor="hand2")
        lbl.pack(side="left", padx=12, pady=8)
        voir = tk.Label(cadre, text=t("voir →"), bg=CARTE2, fg=ACCENT2, font=(POLICE, 10, "bold"), cursor="hand2")
        voir.pack(side="right", padx=12)
        dans_ecoute = self.ecran == "ecoute"
        aller = self.ecran_traitement if dans_ecoute else self.ecran_ecoute
        for w in (cadre, lbl, voir):
            w.bind("<Button-1>", lambda e: aller())

        def maj():
            if not lbl.winfo_exists():
                return
            actif = self.occupe() if dans_ecoute else self.enreg.actif
            if not actif:
                cadre.pack_forget()
            else:
                if not cadre.winfo_manager():
                    cadre.pack(fill="x", pady=(0, 10))
                if dans_ecoute:
                    et = dict(ETAPES).get(self.etape_active or "", "démarrage")
                    lbl.config(text=t('Notes de « {0} » en cours : {1}', self.nom_traitement, et.lower()))
                else:
                    lbl.config(text=t('●  Enregistrement en cours : {0}', hms(self.enreg.duree)))
            self.after(500, maj)
        maj()

    def ecran_ecoute(self):
        if not self.enreg.actif:
            return
        cours = self.cours_ecoute
        auto_stop = self.auto_stop
        self.vider()
        self.ecran = "ecoute"
        self._lien_autre(self.zone)
        self.titre(t("J'écoute"), cours.titre if cours else t("Enregistrement libre"))
        chrono = Decompte(self.zone, cours, lambda: self.enreg.duree, self.hibou)
        chrono.pack(fill="x")
        # transcription en direct : juste sous le compte à rebours, toujours visible
        carte_direct = carte(self.zone)
        carte_direct.pack(fill="x", pady=(2, 8))
        lbl_etat_direct = tk.Label(carte_direct, text=t("Transcription en direct"), bg=CARTE, fg=DISCRET,
                                   font=(POLICE, 9), anchor="w", justify="left")
        lbl_etat_direct.pack(fill="x", padx=16, pady=(10, 2))
        lbl_direct = tk.Label(carte_direct, text="", bg=CARTE, fg=TEXTE, font=(POLICE, 10), anchor="nw",
                              justify="left", wraplength=740, height=3)
        lbl_direct.pack(fill="x", padx=16, pady=(0, 10))
        onde = tk.Canvas(self.zone, height=56, bg=FOND, highlightthickness=0)
        onde.pack(fill="x")
        alerte = tk.Label(self.zone, text="", bg=FOND, fg=JAUNE, font=(POLICE, 10))
        alerte.pack()
        b = tk.Frame(self.zone, bg=FOND)
        b.pack(pady=(2, 8))
        Bouton(b, t("■  Arrêter et faire les notes"), lambda: self._fin_ecoute(True), principal=True).pack(side="left")
        Bouton(b, t("Arrêter sans traiter"), lambda: self._fin_ecoute(False)).pack(side="left", padx=8)
        info = tk.Label(self.zone, text="", bg=FOND, fg=JAUNE, font=(POLICE, 9))
        info.pack()
        lbl_support = tk.Label(self.zone, text="", bg=FOND, fg=DISCRET, font=(POLICE, 9), justify="center",
                               wraplength=760)
        lbl_support.pack()

        def maj_direct():
            if not lbl_direct.winfo_exists():
                return
            etat, _, citation = self._texte_direct().partition("\n")
            lbl_etat_direct.config(text=etat or t("Transcription en direct"))
            lbl_direct.config(text=citation.strip().strip("«»").strip())
            self.after(1500, maj_direct)
        maj_direct()

        def maj_support():
            if not lbl_support.winfo_exists():
                return
            s = self.supports_ecoute
            if s is None:
                txt, coul = t("Je cherche le support du prof…"), DISCRET
            elif s:
                txt, coul = "Support : " + ", ".join(p.name for p in s), DISCRET
            elif cours and self.conf.matiere_du_cours(cours.titre):
                txt, coul = (t("Pas encore de support pour {0} aujourd'hui : je revérifie toutes les 5 min, et à la fin du cours. (Dossier Teams bien synchronisé ?)", cours.code)), JAUNE
            else:
                txt, coul = "", DISCRET
            lbl_support.config(text=txt, fg=coul)
            self.after(2000, maj_support)
        maj_support()
        if cours:
            tk.Checkbutton(self.zone, text=t('Arrêter tout seul à {0:%H:%M} (fin du cours), puis faire les notes', cours.fin),
                           variable=auto_stop, bg=FOND, fg=TEXTE, selectcolor=CARTE2, activebackground=FOND,
                           activeforeground=TEXTE, font=(POLICE, 9)).pack(pady=(2, 0))
        tk.Label(self.zone, text=t('Micro : {0}  ·  garde le PC allumé et branché (écran rabattu = veille = enregistrement coupé)', self.enreg.micro()), justify="center",
                 bg=FOND, fg=DISCRET, font=(POLICE, 8), wraplength=760).pack(pady=(2, 0))
        self.hibou.changer("ecoute", t("J'écoute, je ne perds pas une miette !"))

        hist: list[float] = []
        silence = {"depuis": time.time(), "lisse": 0.0}
        phrases = [t("Toujours là, toujours à l'écoute."), t("Note les schémas du tableau, moi je ne les vois pas !"),
                   t("Je retiens tout, promis."), t("Ça a l'air important, ça…"), t("Pause ? Je continue d'enregistrer.")]

        geo = {"w": None}
        barres: list[int] = []
        H_ONDE = 56

        def barre(x: float, v: float, coul: str, pas: float) -> int:
            hh = round(max(2.0, v * (H_ONDE / 2 - 6)))
            larg = max(1, round(pas - 3))
            img = lisse.pilule(larg, 2 * hh, round(min(larg / 2, hh), 1), coul)
            return onde.create_image(round(x + 1.5), H_ONDE // 2 - hh, image=img, anchor="nw", tags="barre")

        def dessiner_onde():
            """L'onde défile : on décale toutes les barres d'un coup et on n'en crée qu'une par image."""
            w = max(onde.winfo_width(), 300)
            pas = w / 110
            if w != geo["w"]:  # premier affichage ou fenêtre redimensionnée : on reconstruit
                geo["w"] = w
                onde.delete("all")
                barres.clear()
                _pilule(onde, 0, 0, w, H_ONDE, 12, CARTE, "")
                for i, v in enumerate(hist[:-1]):
                    barres.append(barre(w - (len(hist) - i) * pas, v, ACCENT, pas))
            else:
                onde.move("barre", -pas, 0)
                if barres:  # l'ancienne barre de tête reprend la couleur normale
                    onde.delete(barres.pop())
                    barres.append(barre(w - 2 * pas, hist[-2], ACCENT, pas))
                while len(barres) > 109:
                    onde.delete(barres.pop(0))
            barres.append(barre(w - pas, hist[-1], ACCENT2, pas))

        def anim():
            if not self.enreg.actif or not chrono.winfo_exists():
                return
            silence["lisse"] = silence["lisse"] * 0.6 + self.enreg.niveau * 0.4
            n = silence["lisse"]
            hist.append(n)
            del hist[:-110]
            if self.enreg.niveau > 0.03:
                silence["depuis"] = time.time()
            muet = time.time() - silence["depuis"]
            _texte(alerte, t("Presque rien capté depuis plus d'une minute. Micro coupé ou trop loin ?")
                   if muet > 60 else "")
            if _visible(onde):
                dessiner_onde()
            else:
                geo["w"] = None  # tout sera reconstruit quand la fenêtre réapparaîtra
            if cours:
                _texte(info, "" if auto_stop.get() else t("Arrêt auto désactivé : pense à arrêter à la fin."))
            else:
                _texte(info, t("Clique sur Arrêter quand le cours est fini."))
            if random.random() < 0.003:
                self.hibou.dire(random.choice(phrases))
            self.after(80, anim)
        anim()

    def _fin_ecoute(self, traiter: bool):
        if not self.enreg.actif:
            return
        if not traiter and not messagebox.askyesno(
                "Amphi", t("Arrêter l'enregistrement sans faire les notes ?\n"
                         "(Le fichier est gardé dans cours\\_enregistrements.)")):
            return
        chemin = self.enreg.arreter()
        if chemin and self.proc_direct and self.proc_direct.poll() is None:
            from .direct import chemins
            chemins(chemin)[2].touch()  # la transcription en direct finit les dernières secondes
        if not self.occupe():
            garder_eveille(False)
        if traiter and chemin:
            if self.occupe():  # un autre cours est en traitement : on enchaînera après
                self.en_attente = chemin
                self.ecran_traitement()
                self.hibou.dire(t("Je finis les notes en cours, puis je traite celui-ci."), 8)
            else:
                self._apres_direct(lambda: self.preparation(chemin, auto=True))
        else:
            self.ecran_traitement() if self.occupe() else self.accueil()
            self.hibou.dire(t('Enregistrement gardé : {0}', chemin.name if chemin else ''), 6)

    # -- veille des supports (avant / pendant / après un cours) -----------------
    def _surveiller_supports_ecoute(self, premier=True):
        """Au début de l'écoute puis toutes les 5 min : le support du prof est-il arrivé ?"""
        if not self.enreg.actif:
            return
        c = self.cours_ecoute
        m = self.conf.matiere_du_cours(c.titre) if c else None
        if m is None:
            self.supports_ecoute = []
            return
        avant = list(self.supports_ecoute or [])

        def travail():
            from .veille import supports_du_jour
            try:
                trouves = supports_du_jour(Config(), Config().matiere(m.cle), c.debut.date())
            except Exception:
                trouves = avant
            self.after(0, lambda: fin(trouves))

        def fin(trouves):
            self.supports_ecoute = trouves
            neufs = [p for p in trouves if p not in avant]
            if neufs and not premier:
                self.hibou.dire(t("Le prof vient de déposer « {0} ». Je l'utiliserai.", neufs[0].name[:40]), 10)
            self.after(5 * 60 * 1000, lambda: self._surveiller_supports_ecoute(False))
        threading.Thread(target=travail, daemon=True).start()

    def _veille_supports(self):
        """Après coup : un support arrivé après la rédaction des notes d'une séance récente."""
        def travail():
            from .veille import nouveaux_supports
            try:
                alertes = nouveaux_supports(Config())
            except Exception:
                alertes = []
            self.after(0, lambda: self._annoncer_supports(alertes))
        threading.Thread(target=travail, daemon=True).start()

    def _annoncer_supports(self, alertes):
        self.alertes_supports = alertes
        neuves = [a for a in alertes if (a.cle, tuple(p.name for p in a.fichiers)) not in self.supports_annonces]
        if not neuves:
            return
        for a in neuves:
            self.supports_annonces.add((a.cle, tuple(p.name for p in a.fichiers)))
        a = neuves[0]
        code = a.meta.get("matiere_nom", a.meta["matiere"]).split()[0]
        self.hibou.dire(t('Nouveau support pour {0} du {1}.', code, a.meta.get('date_fr', a.meta['date'])), 10)
        self._alerter()
        if self.ecran == "accueil":
            self.accueil()  # la carte « nouveau support » s'affiche en haut de l'accueil

    def _carte_supports(self, parent):
        alertes = [a for a in self.alertes_supports if (a.dossier / "seance.json").exists()]
        if not alertes:
            return
        from .veille import ignorer, supports_pour_refaire
        a = alertes[0]
        cadre = tk.Frame(parent, bg=CARTE2)
        cadre.pack(fill="x", pady=(0, 14))
        noms = ", ".join(p.name for p in a.fichiers)
        tk.Label(cadre, text=t('Nouveau support pour {0} du {1} : {2}\nArrivé après tes notes : refaire les notes avec ?', a.meta.get('matiere_nom', a.meta['matiere']), a.meta.get('date_fr', a.meta['date']), noms),
                 bg=CARTE2, fg=TEXTE, font=(POLICE, 10), justify="left", wraplength=560).pack(side="left", padx=12, pady=8)

        def refaire():
            if self.occupe() or self.enreg.actif:
                self.hibou.dire(t("Je suis occupé, je te le reproposerai après."))
                return
            self.alertes_supports = [x for x in self.alertes_supports if x is not a]
            args = ["regenerer", a.meta["matiere"], a.dossier.name, "--supports", *supports_pour_refaire(a)]
            self.traitement(args, a.meta.get("matiere_nom", a.meta["matiere"]), 1800)

        def passer():
            ignorer(self.conf, a)
            self.alertes_supports = [x for x in self.alertes_supports if x is not a]
            self.accueil()
        Bouton(cadre, t("Ignorer"), passer, petit=True).pack(side="right", padx=(4, 10))
        Bouton(cadre, t("Refaire les notes"), refaire, petit=True).pack(side="right")

    # -- rangement automatique du dossier scolaire ---------------------------
    def _ranger_auto(self):
        if not (self.conf.brut.get("rangement") or {}).get("actif"):
            self.after(10 * 60 * 1000, self._ranger_auto)
            return
        def travail():
            from . import rangement
            try:
                faits = [d for d in rangement.ranger(Config()) if d.destination]
            except Exception:
                faits = []
            if faits:
                self.after(0, lambda: self._annoncer_rangement(faits))
        threading.Thread(target=travail, daemon=True).start()
        self._veille_supports()
        self.after(10 * 60 * 1000, self._ranger_auto)

    def _annoncer_rangement(self, faits):
        if len(faits) == 1:
            d = faits[0]
            self.hibou.dire(t("J'ai rangé « {0} » dans {1}.", d.fichier.name[:30], d.destination.parent.name), 8)
        else:
            self.hibou.dire(t("J'ai rangé {0} fichiers de cours dans COURS.", len(faits)), 8)

    # -- utilitaires --------------------------------------------------------
    def vider(self):
        self.ecran = None
        for w in self.zone.winfo_children():
            w.destroy()

    def titre(self, texte, sous=None):
        tk.Label(self.zone, text=texte, bg=FOND, fg=TEXTE, font=(TITRE, 24, "bold")).pack(anchor="w")
        if sous:
            tk.Label(self.zone, text=sous, bg=FOND, fg=DISCRET, font=(POLICE, 11)).pack(anchor="w", pady=(2, 14))

    def _spin(self):
        self.t_spin += 1
        self.after(120, self._spin)

    def _depose(self, e):
        fichiers = self.tk.splitlist(e.data)
        audios = [f for f in fichiers if f.lower().endswith(AUDIO)]
        if self.enreg.actif:
            self.hibou.dire(t("Chut, j'écoute le cours. Je le prendrai après."))
            return
        if self.proc and self.proc.poll() is None:
            self.hibou.dire(t("Je suis déjà occupé : un cours à la fois."))
            return
        if not audios:
            self.hibou.changer("oups", t("Ça ne ressemble pas à un enregistrement…"))
            self.after(2500, lambda: self.hibou.changer("repos"))
            return
        self.preparation(Path(audios[0]))

    def choisir_fichier(self):
        init = next((d / "Enregistrements" for d in onedrives() if (d / "Enregistrements").is_dir()), Path.home())
        f = filedialog.askopenfilename(
            title=t("Choisis l'enregistrement du cours"),
            initialdir=str(init) if init.exists() else str(Path.home()),
            filetypes=[("Enregistrements", " ".join("*" + e for e in AUDIO)), (t("Tous les fichiers"), "*.*")])
        if f:
            self.preparation(Path(f))

    def _demander_supports(self, m) -> list[Path]:
        """Fenêtre de choix des supports du prof (quand Amphi ne les trouve pas tout seul)."""
        dossiers = [p for p in getattr(m, "dossiers", []) if p.exists()]
        init = dossiers[0] if dossiers else next(iter(onedrives()), Path.home())
        fichiers = filedialog.askopenfilenames(
            title=t("Choisis le support du prof (PDF, PowerPoint ou Word)"),
            initialdir=str(init) if init.exists() else str(Path.home()),
            filetypes=[("Supports", "*.pdf *.pptx *.docx"), (t("Tous les fichiers"), "*.*")])
        ok = [Path(f) for f in fichiers if Path(f).suffix.lower() in (".pdf", ".pptx", ".docx")]
        if len(ok) < len(fichiers):
            self.hibou.dire(t("Je ne lis que les PDF, PowerPoint (.pptx) et Word (.docx)."))
        return ok

    def refaire_avec_support(self, d: dict):
        try:
            m = self.conf.matiere(d["matiere"])
        except Exception:
            m = None
        fichiers = self._demander_supports(m)
        if not fichiers:
            return
        args = ["regenerer", d["matiere"], d["_dir"].name, "--supports", *map(str, fichiers)]
        if not (d["_dir"] / "transcription.json").exists():
            args.insert(0, "--rapide")
        self.traitement(args, d.get("matiere_nom", d["matiere"]), (d.get("duree") or 3600) * 0.12 + 300)

    def _fermer(self):
        if self.enreg.actif:
            if not messagebox.askyesno("Amphi", t("J'enregistre le cours. Arrêter l'enregistrement et quitter ?\n"
                                                "(Ce qui a été enregistré est gardé.)")):
                return
            self.enreg.arreter()
        if self.proc and self.proc.poll() is None:
            if not messagebox.askyesno("Amphi", t("Un traitement est en cours. L'arrêter et quitter ?")):
                return
            self.proc.terminate()
        if self.proc_direct and self.proc_direct.poll() is None:
            self.proc_direct.terminate()  # le reste sera transcrit au moment de faire les notes
        garder_eveille(False)
        self.destroy()

    # -- écran d'accueil ----------------------------------------------------
    def accueil(self):
        self.vider()
        self.ecran = "accueil"
        self.hibou.changer("repos")
        self.titre("Amphi", t("Glisse un enregistrement de cours : je retrouve le support et je rédige tes notes."))
        self._carte_supports(self.zone)

        dz = tk.Canvas(self.zone, height=170, bg=FOND, highlightthickness=0, cursor="hand2")
        dz.pack(fill="x", pady=(0, 18))
        dz.bind("<Button-1>", lambda e: self.choisir_fichier())
        etat = {"t": 0, "survol": False}
        dz.bind("<Enter>", lambda e: etat.update(survol=True))
        dz.bind("<Leave>", lambda e: etat.update(survol=False))

        def anim():
            if not dz.winfo_exists():
                return
            if not _visible(dz):
                dz.after(400, anim)
                return
            etat["t"] += 1
            w = max(dz.winfo_width(), 300)
            if w != vu["w"]:
                vu["w"] = w
                dz.coords(fond_dz, 4, 4, w - 4, 166)
                dz.coords(cadre_dz, 4, 4, w - 4, 166)
                dz.coords(t1, w / 2, 112)
                dz.coords(t2, w / 2, 136)
                vu["y"] = None
            if etat["survol"] != vu["survol"]:
                vu["survol"] = etat["survol"]
                dz.itemconfig(fond_dz, fill=CARTE if etat["survol"] else FOND)
                dz.itemconfig(cadre_dz, outline=ACCENT2 if etat["survol"] else ACCENT)
            if etat["t"] % 2 == 0:  # pointillés qui défilent
                dz.itemconfig(cadre_dz, dashoffset=(etat["t"] // 2) % 18)
            y = round(62 + 4 * math.sin(etat["t"] / 10))
            if y != vu["y"]:
                vu["y"] = y
                dz.coords(micro, w / 2, y)
            dz.after(40, anim)

        # éléments créés une fois, puis seulement déplacés / recolorés (le texte n'est pas remis en page)
        fond_dz = dz.create_rectangle(0, 0, 0, 0, fill=FOND, outline="")
        cadre_dz = dz.create_rectangle(0, 0, 0, 0, outline=ACCENT, width=2, dash=(10, 8))
        micro = dz.create_text(0, 0, text="🎙", font=("Segoe UI Emoji", 28), fill=TEXTE)
        t1 = dz.create_text(0, 112, text=t("Glisse ton enregistrement ici"), font=(POLICE, 13, "bold"), fill=TEXTE)
        t2 = dz.create_text(0, 136, text=t("ou clique pour le choisir"), font=(POLICE, 10), fill=DISCRET)
        vu = {"w": None, "survol": None, "y": None}
        anim()

        ligne = tk.Frame(self.zone, bg=FOND)
        ligne.pack(fill="x", pady=(0, 16))
        Bouton(ligne, t("Écouter le cours"), lambda: self.ecoute(), principal=True).pack(side="left")
        etat_cours = tk.Label(ligne, text="", bg=FOND, fg=DISCRET, font=(POLICE, 10), justify="left")
        etat_cours.pack(side="left", padx=14)

        def maj_etat():
            if not etat_cours.winfo_exists():
                return
            c, p = self.cours_en_cours(), self.prochain_cours()
            auto = t("enregistrement auto activé") if self.auto_actif() else t("enregistrement auto désactivé")
            if c:
                txt = t("En ce moment : {0} jusqu'à {1:%H:%M}", c.code, c.fin)
            elif p:
                jour = "" if p.debut.date() == dt.date.today() else f"{p.debut:%d/%m} "
                txt = t('Prochain cours : {0} {1}à {2:%H:%M}', p.code, jour, p.debut)
            else:
                txt = t("Pas de cours à venir dans le planning")
            etat_cours.config(text=f"{txt}\n{auto}")
            self.after(15000, maj_etat)
        self.after(300, maj_etat)

        bas = tk.Frame(self.zone, bg=FOND)
        bas.pack(fill="both", expand=True)
        bas.columnconfigure(0, weight=1, uniform="c")
        bas.columnconfigure(1, weight=1, uniform="c")

        auj = carte(bas)
        auj.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(auj, text=t("Aujourd'hui"), bg=CARTE, fg=TEXTE, font=(TITRE, 13, "bold")).pack(anchor="w", padx=14, pady=(12, 6))
        liste_auj = tk.Frame(auj, bg=CARTE)
        liste_auj.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        tk.Label(liste_auj, text=t("Chargement du planning…"), bg=CARTE, fg=DISCRET, font=(POLICE, 9)).pack(anchor="w")

        def charger_planning():
            from . import planning
            try:
                cours = planning.du_jour(planning.charger(self.conf.planning_url), dt.date.today())
            except Exception:
                cours = None
            self.after(0, lambda: afficher_planning(cours))

        def afficher_planning(cours):
            if not liste_auj.winfo_exists():
                return
            for w in liste_auj.winfo_children():
                w.destroy()
            if cours is None:
                tk.Label(liste_auj, text=t("Planning indisponible"), bg=CARTE, fg=DISCRET, font=(POLICE, 9)).pack(anchor="w")
                return
            if not cours:
                tk.Label(liste_auj, text=t("Pas de cours aujourd'hui"), bg=CARTE, fg=DISCRET, font=(POLICE, 10)).pack(anchor="w")
            maintenant = dt.datetime.now()
            for c in cours:
                en_cours = c.debut <= maintenant <= c.fin
                f = tk.Frame(liste_auj, bg=CARTE)
                f.pack(fill="x", pady=3)
                tk.Label(f, text=f"{c.debut:%H:%M}", bg=CARTE, fg=VERT if en_cours else ACCENT2,
                         font=(POLICE, 10, "bold"), width=6, anchor="w").pack(side="left")
                tk.Label(f, text=c.intitule.split(" - ")[0][:42], bg=CARTE, fg=TEXTE, font=(POLICE, 9),
                         anchor="w").pack(side="left")
                if en_cours:
                    self.hibou.dire(t('Tu es en {0} en ce moment, pense à enregistrer !', c.code), 7)

        threading.Thread(target=charger_planning, daemon=True).start()

        sea = carte(bas)
        sea.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        tk.Label(sea, text=t("Dernières séances"), bg=CARTE, fg=TEXTE, font=(TITRE, 13, "bold")).pack(anchor="w", padx=14, pady=(12, 6))
        liste = tk.Frame(sea, bg=CARTE)
        liste.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        seances = []
        for meta in self.conf.output_root.glob("*/*/seance.json"):
            try:
                d = json.loads(meta.read_text(encoding="utf-8"))
                d["_dir"] = meta.parent
                seances.append(d)
            except Exception:
                pass
        seances.sort(key=lambda d: d.get("date", ""), reverse=True)
        if not seances:
            tk.Label(liste, text=t("Aucune séance pour l'instant"), bg=CARTE, fg=DISCRET, font=(POLICE, 9)).pack(anchor="w")
        for d in seances[:7]:
            f = tk.Frame(liste, bg=CARTE)
            f.pack(fill="x", pady=2)
            notes = d["_dir"] / "notes.md"
            nom = d.get("matiere_nom", d.get("matiere", "?")).split(" ")[0]
            lbl = tk.Label(f, text=f"{d.get('date', '')[5:]}  {nom}", bg=CARTE, fg=TEXTE, font=(POLICE, 9),
                           cursor="hand2", anchor="w")
            lbl.pack(side="left")
            lbl.bind("<Button-1>", lambda e, n=notes: self.ouvrir(n))
            if not d.get("supports"):
                tk.Label(f, text=t("sans support"), bg=CARTE, fg=JAUNE, font=(POLICE, 8)).pack(side="left", padx=6)
            Bouton(f, t("Refaire"), lambda d=d: self.refaire(d), petit=True).pack(side="right")
            Bouton(f, t("Support…"), lambda d=d: self.refaire_avec_support(d), petit=True).pack(side="right", padx=4)

        pied = tk.Frame(self.zone, bg=FOND)
        pied.pack(fill="x", pady=(10, 0))
        Bouton(pied, t("Ouvrir mes notes"), lambda: self.ouvrir(self.conf.output_root / "index.md"), petit=True).pack(side="left")
        Bouton(pied, t("Dossier des séances"), lambda: self.ouvrir(self.conf.output_root), petit=True).pack(side="left", padx=8)
        if (self.conf.brut.get("rangement") or {}).get("actif"):
            Bouton(pied, t("Annuler le dernier rangement"), self._annuler_rangement, petit=True).pack(side="right")
        Bouton(pied, t("⚙ Paramètres"), self.parametres, petit=True).pack(side="right", padx=8)

    def parametres(self):
        if getattr(self, "fen_param", None) and self.fen_param.winfo_exists():
            self.fen_param.lift()
            return
        from .parametres import Parametres

        def apres():
            self.conf = Config()
            self.hibou.dire(t("C'est noté ! Ça servira dès le prochain cours."))
        self.fen_param = Parametres(self, self.conf, apres)

    def _annuler_rangement(self):
        from . import rangement
        faits = rangement.annuler_dernier(self.conf)
        self.hibou.dire(t("OK, j'ai remis {0} fichier(s) à leur place.", len(faits)) if faits else t("Rien à annuler."))

    def ouvrir(self, chemin: Path):
        try:
            if not chemin.exists() and chemin.suffix == ".md":
                self.hibou.dire(t("Pas encore de notes ici."))
                return
            chemin.parent.mkdir(parents=True, exist_ok=True) if chemin.suffix else chemin.mkdir(parents=True, exist_ok=True)
            os.startfile(str(chemin))
        except OSError:
            subprocess.Popen(["notepad.exe", str(chemin)])

    # -- préparation --------------------------------------------------------
    def preparation(self, audio: Path, auto: bool = False):
        self.vider()
        self.hibou.changer("repos", t("Voyons voir ce cours…"))
        self.titre(t("Nouveau cours"), audio.name)
        att = tk.Label(self.zone, text="", bg=FOND, fg=DISCRET, font=(POLICE, 11))
        att.pack(anchor="w", pady=20)

        def tourner():
            if att.winfo_exists():
                att.config(text=t('{0}  Je cherche le cours dans le planning et les supports…', SPINNER[self.t_spin % 4]))
                self.after(120, tourner)
        tourner()

        def analyser():
            from . import planning, seance
            res = {"audio": audio, "duree": 0.0, "cours": None, "matiere": None, "date": None, "erreur": None}
            try:
                debut, fin = planning.plage_enregistrement(audio)
                res["duree"] = (fin - debut).total_seconds()
                res["date"] = fin.date()
                cours = planning.charger(self.conf.planning_url) if self.conf.planning_url else []
                cands = [(c, o) for c, o in planning.trouver(cours, debut, fin) if self.conf.matiere_du_cours(c.titre)]
                if cands:
                    res["cours"] = cands[0][0]
                    res["matiere"] = self.conf.matiere_du_cours(cands[0][0].titre)
                    res["date"] = cands[0][0].debut.date()
                res["du_jour"] = planning.du_jour(cours, res["date"])
            except Exception as e:
                res["erreur"] = str(e)
            res["auto"] = auto
            self.after(0, lambda: self._formulaire(res))

        threading.Thread(target=analyser, daemon=True).start()

    def _formulaire(self, res):
        from . import seance
        self.vider()
        audio: Path = res["audio"]
        self.titre(t("Nouveau cours"), t("{0}  ·  {1} d'audio", audio.name, duree_txt(res['duree'])))

        c = carte(self.zone)
        c.pack(fill="x")
        inner = tk.Frame(c, bg=CARTE)
        inner.pack(fill="x", padx=18, pady=14)

        matieres = list(self.conf.matieres.values())
        noms = [m.nom for m in matieres]
        var_m = tk.StringVar(value=res["matiere"].nom if res["matiere"] else noms[0])
        var_d = tk.StringVar(value=(res["date"] or dt.date.today()).isoformat())

        tk.Label(inner, text=t("Cours"), bg=CARTE, fg=DISCRET, font=(POLICE, 9)).grid(row=0, column=0, sticky="w")
        om = tk.OptionMenu(inner, var_m, *noms)
        om.config(bg=CARTE2, fg=TEXTE, activebackground=BORD, activeforeground=TEXTE, relief="flat",
                  highlightthickness=0, font=(POLICE, 11), anchor="w", width=34)
        om["menu"].config(bg=CARTE2, fg=TEXTE, activebackground=ACCENT, font=(POLICE, 10))
        om.grid(row=1, column=0, sticky="w", pady=(2, 8))
        tk.Label(inner, text=t("Date"), bg=CARTE, fg=DISCRET, font=(POLICE, 9)).grid(row=0, column=1, sticky="w", padx=(16, 0))
        ed = tk.Entry(inner, textvariable=var_d, bg=CARTE2, fg=TEXTE, insertbackground=TEXTE, relief="flat",
                      font=(POLICE, 11), width=12)
        ed.grid(row=1, column=1, sticky="w", padx=(16, 0), pady=(2, 8), ipady=5)
        from .i18n import LANGUES_COURS
        codes_l = list(LANGUES_COURS)
        var_l = tk.StringVar()

        def langue_matiere(*_):
            m = matieres[noms.index(var_m.get())]
            var_l.set(LANGUES_COURS.get(m.langue, m.langue))
        tk.Label(inner, text=t("Langue du cours"), bg=CARTE, fg=DISCRET, font=(POLICE, 9)).grid(row=0, column=2, sticky="w", padx=(16, 0))
        ol = tk.OptionMenu(inner, var_l, *LANGUES_COURS.values())
        ol.config(bg=CARTE2, fg=TEXTE, activebackground=BORD, activeforeground=TEXTE, relief="flat",
                  highlightthickness=0, font=(POLICE, 11), anchor="w", width=10)
        ol["menu"].config(bg=CARTE2, fg=TEXTE, activebackground=ACCENT, font=(POLICE, 10))
        ol.grid(row=1, column=2, sticky="w", padx=(16, 0), pady=(2, 8))
        var_m.trace_add("write", langue_matiere)
        langue_matiere()

        cours = res["cours"]
        if cours:
            info = t('Trouvé dans NetYParéo : {0:%H:%M}–{1:%H:%M}', cours.debut, cours.fin)
            prof = cours.titre.split(" - ")[-1] if " - " in cours.titre else ""
            info += f" · {prof}" if prof else ""
            info += f" · {cours.salle}" if cours.salle else ""
            tk.Label(inner, text=info, bg=CARTE, fg=VERT, font=(POLICE, 9)).grid(row=2, column=0, columnspan=2, sticky="w")
            self.hibou.dire(t("C'était {0} ! Je connais.", cours.code))
        else:
            tk.Label(inner, text=t("Cours non trouvé dans le planning : choisis-le dans la liste."), bg=CARTE, fg=JAUNE,
                     font=(POLICE, 9)).grid(row=2, column=0, columnspan=2, sticky="w")
            self.hibou.dire(t("Hmm, c'était quel cours ?"))

        # supports
        tk.Label(self.zone, text=t("Supports du prof"), bg=FOND, fg=TEXTE, font=(TITRE, 13, "bold")).pack(anchor="w", pady=(16, 6))
        zone_sup = carte(self.zone)
        zone_sup.pack(fill="x")
        choix: dict[Path, tk.BooleanVar] = {}
        ajoutes: list[Path] = []  # fichiers choisis à la main : gardés si on change de cours ou de date

        def case(chemin: Path, coche: bool, txt: str):
            v = tk.BooleanVar(value=coche)
            choix[chemin] = v
            tk.Checkbutton(zone_sup, text=txt, variable=v, bg=CARTE, fg=TEXTE, selectcolor=CARTE2,
                           activebackground=CARTE, activeforeground=TEXTE, font=(POLICE, 10),
                           anchor="w").pack(fill="x", padx=10, pady=2)

        def ajouter():
            m = matieres[noms.index(var_m.get())]
            for f in self._demander_supports(m):
                if f not in ajoutes:
                    ajoutes.append(f)
            lister_supports()

        def message(txt, coul=DISCRET):
            tk.Label(zone_sup, text=txt, bg=CARTE, fg=coul, font=(POLICE, 9), justify="left").pack(
                anchor="w", padx=14, pady=(10, 4))

        def lister_supports(*_):
            for w in zone_sup.winfo_children():
                w.destroy()
            choix.clear()
            m = matieres[noms.index(var_m.get())]
            try:
                d = dt.date.fromisoformat(var_d.get())
            except ValueError:
                d = None
                message(t("Date invalide (AAAA-MM-JJ)"), ROUGE)
            cands, evidents = ([], set())
            if d and m.dossiers:
                cands, ev = seance.candidats_supports(self.conf, m, d)
                evidents = {x.chemin for x in (ev or [])}
            for f in ajoutes:
                case(f, True, t('{0}   ·   choisi à la main', f.name))
            for cnd in cands[:8]:
                if cnd.chemin in choix:
                    continue
                txt = t('{0}   ·   déposé le {1:%d/%m %H:%M}', cnd.chemin.name, cnd.modifie)
                if cnd.deja_utilise:
                    txt += t("   ·   déjà utilisé")
                case(cnd.chemin, cnd.chemin in evidents and not ajoutes, txt)
            if d and not ajoutes:
                if not m.dossiers:
                    message(t("Aucun dossier Teams configuré pour cette matière : choisis le fichier toi-même."), JAUNE)
                elif not cands:
                    message(t("Rien de déposé autour de cette date. Choisis le fichier si tu l'as, "
                            "sinon les notes se feront depuis l'audio seul."))
                elif not evidents:
                    message(t("Plusieurs possibilités : coche le(s) bon(s)."), JAUNE)
            pied = tk.Frame(zone_sup, bg=CARTE)
            pied.pack(fill="x", padx=10, pady=(4, 10))
            Bouton(pied, t("Choisir un fichier…"), ajouter, petit=True).pack(side="left")

        var_m.trace_add("write", lister_supports)
        ed.bind("<FocusOut>", lister_supports)
        ed.bind("<Return>", lister_supports)
        lister_supports()

        # estimation
        from .direct import chemins as chemins_direct
        deja_transcrit = chemins_direct(audio)[0].exists()  # transcrit en direct pendant l'écoute
        facteurs = {"large-v3": 1.6, "large-v2": 1.6, "large-v3-turbo": 0.45, "turbo": 0.45, "medium": 0.9,
                    "small": 0.35, "parakeet-tdt-0.6b-v3": 0.14}
        var_rapide = tk.BooleanVar(value=True)
        parakeet = self.conf.whisper.get("moteur") == "parakeet"
        if not deja_transcrit and not parakeet:
            tk.Checkbutton(self.zone, text=t("Transcription rapide (modèle turbo : environ 3× plus vite, qualité proche)"),
                           variable=var_rapide, bg=FOND, fg=TEXTE, selectcolor=CARTE2, activebackground=FOND,
                           activeforeground=TEXTE, font=(POLICE, 10)).pack(anchor="w", pady=(14, 0))
        lbl_estim = tk.Label(self.zone, text="", bg=FOND, fg=DISCRET, font=(POLICE, 10))
        lbl_estim.pack(anchor="w", pady=(6, 8))
        estim_ = {"s": 0.0}

        def maj_estim(*_):
            redaction = res["duree"] * 0.12 + 300
            if deja_transcrit:
                estim_["s"] = redaction
                txt = t('⏱  Déjà transcrit pendant le cours : environ {0} pour rédiger les notes.', duree_txt(estim_['s']))
            else:
                from .transcription import nom_modele
                m_ = nom_modele(self.conf.whisper, direct=var_rapide.get())
                estim_["s"] = res["duree"] * facteurs.get(m_, 1.0) + redaction
                txt = t('⏱  Environ {0} de traitement — tu pourras faire autre chose (de léger).', duree_txt(estim_['s']))
            lbl_estim.config(text=txt)
        var_rapide.trace_add("write", maj_estim)
        maj_estim()

        actions = tk.Frame(self.zone, bg=FOND)
        actions.pack(fill="x")

        def lancer():
            m = matieres[noms.index(var_m.get())]
            try:
                d = dt.date.fromisoformat(var_d.get())
            except ValueError:
                self.hibou.changer("oups", t("La date n'est pas bonne…"))
                return
            sel = [str(p) for p, v in choix.items() if v.get()]
            noms_l = list(LANGUES_COURS.values())
            code_l = codes_l[noms_l.index(var_l.get())] if var_l.get() in noms_l else m.langue
            args = ["nouvelle", m.cle, str(audio), "--date", d.isoformat()]
            if code_l != m.langue:
                args = ["--langue", code_l] + args
            args += ["--supports", *sel] if sel else ["--sans-support"]
            if "_enregistrements" in audio.parts:
                args.append("--deplacer")  # enregistrement fait par Amphi : pas besoin d'en garder 2 copies
            if var_rapide.get() and not deja_transcrit:
                args.insert(0, "--rapide")
            self.traitement(args, m.nom, estim_["s"])

        Bouton(actions, t("Lancer  ▶"), lancer, principal=True).pack(side="right")
        Bouton(actions, t("Retour"), self.accueil).pack(side="right", padx=8)

        if res.get("auto") and res.get("matiere"):
            # après un enregistrement : lancement automatique, sauf si on veut vérifier
            compte = {"s": 20, "stop": False}
            lbl = tk.Label(actions, text="", bg=FOND, fg=ACCENT2, font=(POLICE, 10, "bold"))
            lbl.pack(side="left")

            def stop():
                compte["stop"] = True
                lbl.config(text="")
                attendre.destroy()
            attendre = Bouton(actions, t("Je vérifie d'abord"), stop, petit=True)
            attendre.pack(side="left", padx=8)

            def tick():
                if compte["stop"] or not lbl.winfo_exists():
                    return
                if compte["s"] <= 0:
                    lancer()
                    return
                lbl.config(text=t('Lancement automatique dans {0} s', compte['s']))
                compte["s"] -= 1
                self.after(1000, tick)
            tick()

    def refaire(self, d: dict):
        if not messagebox.askyesno("Amphi", t('Refaire les notes du {0} ?\n\nJe recherche aussi un support déposé depuis.', d.get('date_fr', d.get('date')))):
            return
        args = ["regenerer", d["matiere"], d["_dir"].name, "--chercher"]
        estim = 600
        if not (d["_dir"] / "transcription.json").exists():  # traitement interrompu avant la transcription
            args.insert(0, "--rapide")
            estim = (d.get("duree") or 3600) * 0.6 + 300
        self.traitement(args, d.get("matiere_nom", d["matiere"]), estim)

    # -- traitement ---------------------------------------------------------
    def traitement(self, args: list[str], nom: str, estimation: float):
        self.nom_traitement = nom
        self.debut = time.time()
        self.etape_active = None
        self.infos_etapes = {}
        self.t_partie = []
        self.reste = estimation
        self.fin_notes = None
        self.dernier_log: list[str] = []
        self.evts: dict[str, dict] = {}   # dernier événement de chaque étape, pour réafficher l'écran
        self.direct_txt = ""

        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1",
                   HF_HUB_DISABLE_SYMLINKS_WARNING="1", PYTHONPATH=str(RACINE_OUTIL))
        exe = Path(sys.executable)
        if exe.name.lower() == "pythonw.exe":
            exe = exe.with_name("python.exe")
        LOG.parent.mkdir(parents=True, exist_ok=True)
        self.log = open(LOG, "w", encoding="utf-8")
        # priorité « inférieure à la normale » : l'enregistrement et la fenêtre restent fluides
        drapeaux = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
        self.proc = subprocess.Popen(
            [str(exe), "-m", "notes_cours", "--evenements", *args], cwd=str(RACINE_OUTIL), env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", creationflags=drapeaux)
        threading.Thread(target=self._lire, daemon=True).start()
        garder_eveille(True)
        if self.enreg.actif:  # lancé pendant une écoute : on reste sur l'écran d'écoute
            self.ecran_ecoute()
            self.hibou.dire(t("Je rédige les notes en parallèle, l'enregistrement continue."), 8)
        else:
            self.ecran_traitement()
            self.hibou.changer("ecoute", t("C'est parti, j'ouvre grand les oreilles !"))
        self._suivre()

    def ecran_traitement(self):
        if not self.occupe():
            return self.accueil()
        self.vider()
        self.ecran = "traitement"
        self._lien_autre(self.zone)
        self.titre(t("Au travail !"), self.nom_traitement)

        haut = tk.Frame(self.zone, bg=FOND)
        haut.pack(fill="x", pady=(0, 10))
        self.lbl_temps = tk.Label(haut, text="", bg=FOND, fg=DISCRET, font=(POLICE, 10))
        self.lbl_temps.pack(side="left")
        Bouton(haut, t("Annuler"), self.annuler, petit=True).pack(side="right")
        if not self.enreg.actif:
            Bouton(haut, t("Écouter un cours"), lambda: self.ecoute(), petit=True).pack(side="right", padx=8)

        c = carte(self.zone)
        c.pack(fill="x")
        self.lignes = {}
        for cle, nom_etape in ETAPES:
            f = tk.Frame(c, bg=CARTE)
            f.pack(fill="x", padx=16, pady=3)
            ic = tk.Label(f, text="○", bg=CARTE, fg=BORD, font=(POLICE, 12), width=2)
            ic.pack(side="left")
            lb = tk.Label(f, text=nom_etape, bg=CARTE, fg=DISCRET, font=(POLICE, 10), anchor="w")
            lb.pack(side="left")
            det = tk.Label(f, text="", bg=CARTE, fg=DISCRET, font=(POLICE, 9))
            det.pack(side="right")
            self.lignes[cle] = {"ic": ic, "lb": lb, "det": det, "etat": "attente", "cadre": f}
        self.barre = Barre(c, largeur=740)
        self.barre.pack(padx=16, pady=(6, 14), fill="x")

        tk.Label(self.zone, text=t("En direct"), bg=FOND, fg=TEXTE, font=(POLICE, 11, "bold")).pack(anchor="w", pady=(14, 4))
        self.direct = tk.Text(self.zone, height=4, bg=CARTE, fg=DISCRET, relief="flat", wrap="word",
                              font=(POLICE, 10), padx=12, pady=8, highlightthickness=0)
        self.direct.pack(fill="x")
        self.direct.tag_config("neuf", foreground=TEXTE)
        self.direct.config(state="disabled")

        self.lbl_astuce = tk.Label(self.zone, text="", bg=FOND, fg=DISCRET, font=(POLICE, 9, "italic"))
        self.lbl_astuce.pack(anchor="w", pady=(10, 0))
        self._astuce(self.lbl_astuce)

        # on revient sur cet écran (après une écoute) : on réaffiche où en est le traitement
        self.rejeu = True
        try:
            for e in list(self.evts.values()):
                self._evenement(e)
        finally:
            self.rejeu = False
        if self.direct_txt:
            self.direct.config(state="normal")
            self.direct.insert("end", self.direct_txt[-700:])
            self.direct.see("end")
            self.direct.config(state="disabled")

    def _lire(self):
        for ligne in self.proc.stdout:
            self.file.put(ligne.rstrip("\n"))
        self.file.put(None)

    def _astuce(self, lbl):
        if lbl.winfo_exists():
            lbl.config(text=random.choice(ASTUCES))
            self.after(15000, lambda: self._astuce(lbl))

    def _maj_etape(self, cle, etat, detail=None):
        l = self.lignes.get(cle)
        if not l:
            return
        # termine les étapes précédentes encore actives
        if etat == "actif":
            for k, _ in ETAPES:
                if k == cle:
                    break
                if self.lignes[k]["etat"] != "fait":
                    self._maj_etape(k, "fait")
            self.etape_active = cle
        l["etat"] = etat
        if etat == "fait":
            l["ic"].config(text="✓", fg=VERT)
            l["lb"].config(fg=TEXTE, font=(POLICE, 10))
        elif etat == "actif":
            l["lb"].config(fg=TEXTE, font=(POLICE, 10, "bold"))
        if detail is not None:
            l["det"].config(text=detail)

    def _ajout_direct(self, texte):
        self.direct.config(state="normal")
        self.direct.tag_remove("neuf", "1.0", "end")
        self.direct.insert("end", texte + " ", "neuf")
        contenu = self.direct.get("1.0", "end")
        if len(contenu) > 900:
            self.direct.delete("1.0", f"1.0 + {len(contenu) - 700} chars")
        self.direct.see("end")
        self.direct.config(state="disabled")

    def _evenement(self, e: dict):
        et = e.get("etape")
        rejeu = getattr(self, "rejeu", False)
        if not rejeu:  # état gardé même quand l'écran de traitement n'est pas affiché
            self.evts.pop(et, None)
            self.evts[et] = e
            self.etape_active = ETAPE_DE.get(et, self.etape_active)
            if et == "transcription" and e.get("texte"):
                self.direct_txt = (self.direct_txt + e["texte"] + " ")[-2000:]
            elif et == "partie":
                self.direct_txt += f"\n✎ {(e.get('titre') or '')[:60]} "
                self.t_partie.append(time.time())
            elif et == "fini":
                self.fin_notes = Path(e.get("notes"))
                self.fin_notion = e.get("notion")
        if self.ecran != "traitement" or not getattr(self, "lignes", None) or not self.barre.winfo_exists():
            return  # l'écran de traitement n'est pas affiché
        dire = (lambda *a, **k: None) if rejeu else self.hibou.dire
        changer = (lambda *a, **k: None) if rejeu else self.hibou.changer
        if et == "supports":
            f = e.get("fichiers") or []
            self._maj_etape("supports", "fait", f"{len(f)} fichier(s)" if f else "aucun")
        elif et == "modele":
            self._maj_etape("modele", "actif", f"{e.get('nom')}" + ("" if e.get("cache", True) else t(" · 1er usage : téléchargement")))
            self.barre.regler(None)
            dire(t("Je mets mes lunettes de transcription…"))
        elif et == "transcription":
            pct = e.get("pct") or 0
            self._maj_etape("transcription", "actif" if pct < 1 else "fait",
                            f"{pct:.0%} · {hms(e.get('pos') or 0)} / {hms(e.get('duree') or 0)}" if e.get("duree") else t("réutilisée"))
            self.barre.regler(pct)
            if e.get("reste") is not None:
                self.reste = e["reste"] + 300
            t = e.get("texte") or ""
            if t:
                if not rejeu:
                    self._ajout_direct(t)
                mots = [m for m in re.findall(r"[A-Za-zÀ-ÿ]{9,}", t)]
                if mots and random.random() < 0.08:
                    dire(random.choice([t('Il a dit « {0} »', random.choice(mots)),
                                                   t('« {0} », je note.', random.choice(mots)),
                                                   t("Intéressant…"), t("Je suis tout ouïe !")]))
        elif et == "alignement":
            self._maj_etape("alignement", "fait", f"{e.get('parties')} partie(s)")
        elif et == "insistances":
            n = e.get("n", 0)
            self._maj_etape("insistances", "fait", f"{n} passage(s)")
            if n:
                dire(t('Le prof a insisté {0} fois, je souligne.', n))
        elif et == "llm":
            self._maj_etape("llm", "actif", e.get("modele", ""))
            self.barre.regler(None)
            changer("ecrit", t("Je sors mon carnet…"))
        elif et == "partie":
            i, n = e.get("i", 1), e.get("n", 1)
            self._maj_etape("notes", "actif", f"partie {i}/{n}")
            self.barre.regler((i - 1) / n)
            if len(self.t_partie) >= 2:
                moy = (self.t_partie[-1] - self.t_partie[0]) / (len(self.t_partie) - 1)
                self.reste = moy * (n - i + 1) + 120
            titre = (e.get("titre") or "")[:60]
            if not rejeu:
                self._ajout_direct(f"\n✎ {titre}")
            changer("ecrit", t('Partie {0}/{1} : je rédige…', i, n))
        elif et == "insistance":
            i, n = e.get("i", 1), e.get("n", 1)
            self._maj_etape("points", "actif", f"{i}/{n}")
            self.barre.regler(i / n)
        elif et == "synthese":
            self._maj_etape("synthese", "actif", "")
            self.barre.regler(None)
            self.reste = 60
            dire(t("Dernière ligne droite : la synthèse."))
        elif et == "notion":
            etat = e.get("etat")
            if etat == "envoi":
                self._maj_etape("notion", "actif", "")
                dire(t("Je range tout ça dans Notion…"))
            elif etat == "ok":
                self._maj_etape("notion", "fait", t("fiche à jour"))
            elif etat == "erreur":
                self._maj_etape("notion", "fait", t("échec (notes gardées en local)"))
                self.lignes["notion"]["ic"].config(text="!", fg=JAUNE)
            else:
                self._maj_etape("notion", "fait", t("non configuré"))

    def _suivre(self):
        try:
            while True:
                ligne = self.file.get_nowait()
                if ligne is None:
                    self._termine()
                    return
                if ligne.startswith("@@EVT "):
                    try:
                        self._evenement(json.loads(ligne[6:]))
                    except json.JSONDecodeError:
                        pass
                else:
                    self.log.write(ligne + "\n")
                    self.log.flush()
                    if ligne.strip():
                        self.dernier_log = (self.dernier_log + [ligne])[-25:]
        except queue.Empty:
            pass
        # animation des étapes actives + chrono
        for cle, l in getattr(self, "lignes", {}).items():
            if l["etat"] == "actif" and l["ic"].winfo_exists():
                l["ic"].config(text=SPINNER[self.t_spin % 4], fg=ACCENT2)
        if getattr(self, "lbl_temps", None) is not None and self.lbl_temps.winfo_exists():
            ecoule = time.time() - self.debut
            fin = dt.datetime.now() + dt.timedelta(seconds=self.reste or 0)
            self.lbl_temps.config(text=t('⏳ {0} écoulées  ·  fin estimée vers {1:%H:%M}', duree_txt(ecoule), fin))
        self.after(100, self._suivre)

    def annuler(self):
        if self.proc and self.proc.poll() is None:
            if messagebox.askyesno("Amphi", t("Arrêter le traitement en cours ?")):
                self.annule = True
                self.proc.terminate()

    def _termine(self):
        code = self.proc.wait()
        self.log.close()
        garder_eveille(False)
        if self.enreg.actif:  # on est en train d'écouter un cours : on reste (ou revient) sur l'écoute
            garder_eveille(True)
            self._alerter()
            if self.ecran != "ecoute":
                self.ecran_ecoute()
            if code == 0 and self.fin_notes:
                self.hibou.dire(t("Les notes du cours précédent sont prêtes. Je continue d'écouter."), 8)
            elif not getattr(self, "annule", False):
                self.hibou.dire(t("Le traitement précédent a échoué (journal : {0}). J'écoute toujours.", LOG.name), 10)
            self.annule = False
            return
        if code == 0 and self.fin_notes:
            self.fin(self.fin_notes)
            if self.en_attente:
                p, self.en_attente = self.en_attente, None
                self.after(8000, lambda: self._apres_direct(lambda: self.preparation(p, auto=True)))
        elif getattr(self, "annule", False):
            self.annule = False
            self.accueil()
            self.hibou.dire(t("OK, j'arrête. On reprendra plus tard."))
        else:
            self.erreur(code)

    # -- fin ----------------------------------------------------------------
    def fin(self, notes: Path):
        self.vider()
        ecoule = time.time() - self.debut
        cv = tk.Canvas(self.zone, width=120, height=120, bg=FOND, highlightthickness=0)
        cv.pack(pady=(10, 4))
        pas = {"t": 0}

        def coche():
            if not cv.winfo_exists():
                return
            t = pas["t"] = pas["t"] + 1
            cv.delete("all")
            ext = min(359.9, t * 14)
            cv.create_arc(10, 10, 110, 110, start=90, extent=-ext, style="arc", outline=VERT, width=6)
            if t > 26:
                k = min(1.0, (t - 26) / 10)
                x1, y1, x2, y2, x3, y3 = 38, 62, 54, 78, 84, 44
                if k < 0.4:
                    cv.create_line(x1, y1, x1 + (x2 - x1) * k / 0.4, y1 + (y2 - y1) * k / 0.4, fill=VERT, width=7, capstyle="round")
                else:
                    kk = (k - 0.4) / 0.6
                    cv.create_line(x1, y1, x2, y2, x2 + (x3 - x2) * kk, y2 + (y3 - y2) * kk, fill=VERT, width=7,
                                   capstyle="round", joinstyle="round")
            if t < 40:
                cv.after(25, coche)
        coche()

        tk.Label(self.zone, text=t("Tes notes sont prêtes"), bg=FOND, fg=TEXTE, font=(TITRE, 22, "bold")).pack()
        stats = f"Traitement : {duree_txt(ecoule)}"
        try:
            meta = json.loads((notes.parent / "seance.json").read_text(encoding="utf-8"))
            stats = f"{meta.get('matiere_nom', '')}  ·  {meta.get('date_fr', '')}  ·  " \
                    f"{meta.get('nb_insistances', 0)} point(s) important(s)  ·  {stats}"
        except Exception:
            pass
        tk.Label(self.zone, text=stats, bg=FOND, fg=DISCRET, font=(POLICE, 10)).pack(pady=(4, 18))
        b = tk.Frame(self.zone, bg=FOND)
        b.pack()
        Bouton(b, t("Ouvrir les notes"), lambda: self.ouvrir(notes), principal=True).pack(side="left")
        Bouton(b, t("Ouvrir le dossier"), lambda: self.ouvrir(notes.parent)).pack(side="left", padx=8)
        try:
            url = json.loads((notes.parent / "seance.json").read_text(encoding="utf-8")).get("notion_url")
        except Exception:
            url = None
        if url:
            Bouton(b, t("Voir dans Notion"), lambda: webbrowser.open(url)).pack(side="left", padx=(0, 8))
        Bouton(b, t("Nouveau cours"), self.accueil).pack(side="left")
        self.hibou.changer("fete", t("Fini. Bonnes révisions !"))
        self.after(6000, lambda: self.hibou.changer("repos"))
        self._alerter()

    def erreur(self, code):
        self.vider()
        self.hibou.changer("oups", t("Aïe, quelque chose a coincé…"))
        self.titre(t("Le traitement s'est arrêté"), t('Code de sortie {0}. Les dernières lignes du journal :', code))
        t = tk.Text(self.zone, height=14, bg=CARTE, fg=TEXTE, relief="flat", font=("Consolas", 9), padx=10, pady=8)
        t.insert("1.0", "\n".join(self.dernier_log[-18:]) or "(vide)")
        t.config(state="disabled")
        t.pack(fill="x")
        b = tk.Frame(self.zone, bg=FOND)
        b.pack(fill="x", pady=12)
        Bouton(b, t("Journal complet"), lambda: self.ouvrir(LOG)).pack(side="left")
        Bouton(b, t("Retour"), self.accueil, principal=True).pack(side="right")
        self._alerter()

    def _alerter(self):
        """Fait clignoter la fenêtre dans la barre des tâches + petit son."""
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            pass
        try:
            class FLASHWINFO(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("hwnd", ctypes.c_void_p), ("dwFlags", ctypes.c_uint),
                            ("uCount", ctypes.c_uint), ("dwTimeout", ctypes.c_uint)]
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            fi = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 0x3 | 0xC, 0, 0)  # tout + jusqu'au premier plan
            ctypes.windll.user32.FlashWindowEx(ctypes.byref(fi))
        except Exception:
            pass


def main():
    if sys.stdout is None:  # pythonw : pas de console
        LOG.parent.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(LOG.with_name("amphi.log"), "a", encoding="utf-8")
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # texte net sur écran haute résolution
    except Exception:
        pass
    try:  # l'installateur voit qu'Amphi est ouvert (AppMutex dans installer/amphi.iss)
        ctypes.windll.kernel32.CreateMutexW(None, False, "AmphiOuvert")
    except Exception:
        pass
    app = Amphi(sys.argv[1:])
    app.mainloop()


if __name__ == "__main__":
    main()

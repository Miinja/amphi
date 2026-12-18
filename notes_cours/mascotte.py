"""La bande d'Amphi : le hibou et ses amis vivent en bas de la fenêtre et réagissent au traitement.

États (communs à toute la bande) :
  repos   : chacun se promène ; au bout d'un moment certains s'endorment
  ecoute  : transcription ; ondes autour du hibou, notes de musique chez les amis
  ecrit   : le hibou s'assoit au milieu avec son carnet, les amis se rassemblent autour
  fete    : tout le monde saute, confettis, l'oiseau fait des loopings
  oups    : tout le monde s'arrête, l'air perplexe

Un clic sur un personnage le fait sauter et parler.
Les sprites sont convertis une fois en PhotoImage (une seule image par personnage à l'écran).
"""
from __future__ import annotations

import datetime as dt
import math
import random
import tkinter as tk

from . import lisse
from .i18n import t

PX = 7  # taille d'un « pixel » du hibou

# --- Sprites -----------------------------------------------------------------
# « . » = transparent. Chaque personnage a son corps, ses pattes (plusieurs images)
# et des lignes « yeux fermés » à substituer.

HIBOU = {
    "couleurs": {"K": "#1b1726", "B": "#8a5a3c", "D": "#6b4430", "L": "#e9c89b", "W": "#fbf7ef",
                 "P": "#1b1726", "O": "#f4a340", "F": "#f4a340", "C": "#2c2a4a", "T": "#ffd60a",
                 "R": "#5e5ce6", "S": "#fbf7ef", "G": "#3a3650"},
    "corps": [
        "....CCCCCC....",
        "..CCCCCCCCCCT.",
        "....KKKKKK..T.",
        "...KBBBBBBK...",
        "..KBWWBBWWBK..",
        "..KBWPBBWPBK..",
        "..KBBBOOBBBK..",
        "..KDLLLLLLDK..",
        ".KDBLLLLLLBDK.",
        ".KDBLLLLLLBDK.",
        "..KBLLLLLLBK..",
        "...KDBBBBDK...",
        "....KKKKKK....",
    ],
    "fermes": {4: "..KBBBBBBBBK..", 5: "..KBKKBBKKBK.."},
    "pattes": {"pose": ["....F....F...."], "pas1": ["...F......F..."], "pas2": [".....F..F....."]},
}
CARNET = {8: "...RSSSSSSR...", 9: "...RSSGGSSR...", 10: "...RSSSSGGR...", 11: "...RRRRRRRR..."}

CHAT = {
    "couleurs": {"K": "#1b1726", "G": "#a7a3b5", "D": "#7d7990", "L": "#ece9f2", "W": "#fbf7ef",
                 "P": "#2a6f4e", "N": "#ff8fab"},
    "corps": [
        ".K.......K.....",
        "KGK.....KGK....",
        "KNGKKKKKGNK....",
        "KGGGGGGGGGK....",
        "KGWPGGGWPGK....",
        "KGGGGNGGGGK..K.",
        ".KGGKGKGGK..KDK",
        "..KGGGGGGK..KDK",
        ".KGLLLLLGGK.KDK",
        ".KGLLLLLGGGKKDK",
        ".KGLLLLLGGGGDK.",
        "..KKKKKKKKKKK..",
    ],
    "fermes": {4: "KGKKGGGKKGK...."},
    "pattes": {"pose": [".KD..KD.KD..KD."], "pas1": ["KD...KD..KD.KD."], "pas2": [".KD.KD...KD..KD"]},
}

RENARD = {
    "couleurs": {"K": "#1b1726", "O": "#ff8a3d", "E": "#3b2a2a", "W": "#fbf7ef", "P": "#1b1726",
                 "N": "#1b1726"},
    "corps": [
        "K.........K.....",
        "KEK.....KEK.....",
        "KOEK...KEOK.....",
        "KOOOKKKOOOK.....",
        "KOOOOOOOOOK.....",
        "KOWPOOOWPOK..KK.",
        "KWWOOOOOWWK.KOOK",
        ".KWWWNWWWK.KOOOK",
        "..KWWWWWK..KOOWK",
        "..KOOOOOK.KOOWK.",
        ".KOOWWWOOKKOWK..",
        ".KOOWWWOOOOOK...",
        "..KKKKKKKKKK....",
    ],
    "fermes": {5: "KOKKOOOKKOK..KK."},
    "pattes": {"pose": ["..KE..KE........"], "pas1": [".KE....KE......."], "pas2": ["...KE.KE........"]},
}

GRENOUILLE = {
    "couleurs": {"K": "#1b1726", "G": "#5ccf6e", "D": "#3a9e4f", "L": "#d8f5c0", "W": "#fbf7ef",
                 "P": "#1b1726", "R": "#ff8fab"},
    "corps": [
        ".KKK....KKK.",
        "KWWWK..KWWWK",
        "KWPWKKKKWPWK",
        "KGGGGGGGGGGK",
        "KRGGGGGGGGRK",
        "KGKGGGGGGKGK",
        ".KGKKKKKKGK.",
        "KDGLLLLLLGDK",
        "KDGLLLLLLGDK",
        ".KKKKKKKKKK.",
    ],
    "fermes": {1: "KGGGK..KGGGK", 2: "KKKKKKKKKKKK"},
    "pattes": {"pose": ["KDK......KDK"], "saut": [".KDK....KDK."]},
}

POUSSIN = {
    "couleurs": {"K": "#1b1726", "Y": "#ffd60a", "D": "#e0a800", "O": "#ff8a3d", "P": "#1b1726",
                 "F": "#ff8a3d"},
    "corps": [
        "....K....",
        "...KYK...",
        "..KYYYK..",
        ".KYPYPYK.",
        ".KYYOYYK.",
        "KYYYOYYYK",
        "KDYYYYYDK",
        ".KYYYYYK.",
        "..KKKKK..",
    ],
    "fermes": {3: ".KYKYKYK."},
    "pattes": {"pose": ["...F.F..."], "pas1": ["..F...F.."], "pas2": ["...F.F..."]},
}

OISEAU = {  # vu de profil, regarde à droite
    "couleurs": {"K": "#1b1726", "B": "#4fb3ff", "A": "#2f7fd1", "L": "#e6f4ff", "W": "#fbf7ef",
                 "P": "#1b1726", "O": "#ffb020"},
    "corps": [
        "....KK........",
        "...KAAK.......",
        "....KAAK..KKK.",
        "...KKBAAKKBBBK",
        "..KBBBBBBBBWPK",
        ".KBBBBBBBBBBKO",
        "KBBLLLLLLLBBK.",
        ".KKBLLLLLLBK..",
        "...KKKKKKKK...",
    ],
    "fermes": {4: "..KBBBBBBBBKKK"},
    "pattes": {"pose": []},
    "variantes": {  # aile basse
        "bas": {0: "..............", 1: "..............", 2: "..........KKK.",
                3: "...KKKKKKKBBBK", 4: "..KBAAAAABBWPK", 5: ".KBBAAAABBBBKO", 6: "KBBLLAALLLBBK."},
    },
}

ESCARGOT = {
    "couleurs": {"K": "#1b1726", "S": "#c08bff", "R": "#8a5cd6", "G": "#c9e3a8", "P": "#1b1726"},
    "corps": [
        "............P.P",
        "...KKKKK....K.K",
        "..KSSRSSK...K.K",
        ".KSRSSRSK..KGK.",
        ".KSRSRRSK.KGGK.",
        ".KSSRRSSKKGGGK.",
        "KGGGGGGGGGGGGK.",
        ".KKKKKKKKKKKKK.",
    ],
    "fermes": {0: "...............", 1: "...KKKKK....KKK"},
    "pattes": {"pose": []},
}


def _assembler(defn: dict, pattes: str, fermes: bool, variante: str | None = None,
               surcouche: dict | None = None) -> list[str]:
    lignes = list(defn["corps"])
    if variante:
        for i, l in defn["variantes"][variante].items():
            lignes[i] = l
    if fermes:
        for i, l in defn["fermes"].items():
            lignes[i] = l
    if surcouche:
        for i, l in surcouche.items():
            lignes[i] = "".join(c if c != "." else b for c, b in zip(l, lignes[i]))
    lignes += defn["pattes"].get(pattes, defn["pattes"]["pose"])
    larg = max(len(l) for l in lignes)
    return [l.ljust(larg, ".") for l in lignes]


def sprite(pattes="pose", yeux_fermes=False, carnet=False, miroir=False) -> list[str]:
    """Sprite texte du hibou (utilisé aussi pour l'icône)."""
    lignes = _assembler(HIBOU, pattes, yeux_fermes, surcouche=CARNET if carnet else None)
    return [l[::-1] for l in lignes] if miroir else lignes


COULEURS = HIBOU["couleurs"]


class Images:
    """Cache de PhotoImage : un sprite texte -> une image Tk agrandie, transparente."""

    def __init__(self):
        self.cache: dict = {}

    def get(self, lignes: list[str], couleurs: dict, px: int, miroir: bool) -> tk.PhotoImage:
        cle = (tuple(lignes), id(couleurs), px, miroir)
        img = self.cache.get(cle)
        if img is None:
            h, w = len(lignes), max(len(l) for l in lignes)
            base = tk.PhotoImage(width=w, height=h)
            for y, l in enumerate(lignes):
                l = l.ljust(w, ".")
                if miroir:
                    l = l[::-1]
                for x, ch in enumerate(l):
                    if ch in couleurs:
                        base.put(couleurs[ch], (x, y))
            img = base.zoom(px, px)
            self.cache[cle] = img
        return img


def _melange(c1: str, c2: str, t: float) -> str:
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


# --- Personnages ---------------------------------------------------------------

class Perso:
    nom = ""
    defn: dict = {}
    px = 5
    vitesse = 1.0
    cris = ["…"]
    emotes_ecoute = ["♪", "♫"]

    def __init__(self, bande: "Bande", x: float):
        self.b = bande
        self.c = bande.c
        self.x = x
        self.vx = random.choice((-1, 1)) * self.vitesse
        self.saut = 0.0
        self.vsaut = 0.0
        self.pause = random.randint(0, 80)
        self.cligne = 0
        self.dort = False
        self.ennui = random.randint(900, 2400)  # ticks avant de s'endormir (au repos)
        self.cible: float | None = None
        self.regard: int | None = None          # -1 / 1 : force la direction du regard
        self.bulle_txt = ""
        self.bulle_ttl = 0
        self.phase = random.random() * 6.28
        self.suivre: Perso | None = None        # suit un autre personnage (poursuite, file indienne)
        self.suivre_dx = 0.0
        self.suivre_ttl = 0
        self.h_px = len(_assembler(self.defn, "pose", False)) * self.px
        self.largeur = max(len(l) for l in self.defn["corps"]) * self.px
        self._img = self._pos = self._ombre = None  # dernier état dessiné
        self._bulle = None                           # bulle affichée : (texte, x, y, image)
        self.ombre = self.c.create_oval(0, 0, 0, 0, fill=bande.ombre, outline="", tags=("bande",))
        self.item = self.c.create_image(0, 0, anchor="sw", tags=("bande", "perso"))
        self.c.tag_bind(self.item, "<Button-1>", lambda e: self.clic())
        self.c.tag_bind(self.item, "<Enter>", lambda e: self.c.config(cursor="hand2"))
        self.c.tag_bind(self.item, "<Leave>", lambda e: self.c.config(cursor=""))

    @property
    def milieu(self) -> float:
        return self.x + self.largeur / 2

    def dire(self, texte: str, duree_s: float = 2.5):
        self.bulle_txt, self.bulle_ttl = texte, int(duree_s * 30)

    def emote(self, signe: str):
        self.b.emotes.append([self.milieu + random.uniform(-6, 6), self._haut() - 6, signe, 45])

    def clic(self):
        self.dort = False
        self.ennui = random.randint(900, 2400)
        if self.saut <= 0:
            self.vsaut = 6.5
        self.dire(random.choice(self.cris))
        self.emote("♥")

    # comportement -----------------------------------------------------------------
    def tick(self, t: int, w: int) -> bool:
        etat = self.b.etat
        marche = False
        if self.suivre_ttl > 0 and etat in ("repos", "ecoute") and self.suivre is not None:
            self.suivre_ttl -= 1
            cible = min(max(self.suivre.milieu + self.suivre_dx - self.largeur / 2, 8), w - self.largeur - 8)
            self.dort, self.pause = False, 0
            marche = self._aller(cible)
            if not marche:
                self.regard = 1 if self.suivre.milieu > self.milieu else -1
            else:
                self.regard = None
            if self.suivre_ttl == 0:
                self.suivre = None
            self._entretien()
            return marche
        if etat in ("repos", "ecoute") and self.cible is None:
            marche = self._balade(w, 1.0 if etat == "repos" else 1.4)
            if etat == "repos" and not self.dort:
                self.ennui -= 1
                if self.ennui <= 0 and random.random() < 0.5:
                    self.dort, self.pause = True, random.randint(300, 900)
                    self.emote("z")
            if etat == "ecoute" and random.random() < 0.004:
                self.emote(random.choice(self.emotes_ecoute))
        elif self.cible is not None:
            marche = self._aller(self.cible)
            if not marche and etat == "ecrit" and self is not self.b.hibou:
                self.regard = 1 if self.b.hibou.milieu > self.milieu else -1
                if random.random() < 0.003:
                    self.emote(random.choice(["✎", "…", "!", "♪"]))
        elif etat == "fete":
            if self.saut <= 0 and self.vsaut <= 0 and random.random() < 0.08:
                self.vsaut = random.uniform(5, 8)
            if random.random() < 0.01:
                self.emote(random.choice(["★", "♥", "♪"]))
        elif etat == "oups" and random.random() < 0.004:
            self.emote("?")

        if self.dort:
            self.pause -= 1
            if self.pause <= 0:
                self.dort = False
                self.ennui = random.randint(900, 2400)
            elif t % 50 == 0:
                self.emote("z")
        self._entretien()
        return marche

    def _entretien(self):
        self._gravite()
        if self.cligne > 0:
            self.cligne -= 1
        elif random.random() < 0.008:
            self.cligne = 5
        if self.bulle_ttl > 0:
            self.bulle_ttl -= 1

    def _balade(self, w: int, facteur: float) -> bool:
        self.regard = None
        if self.dort:
            return False
        if self.pause > 0:
            self.pause -= 1
            return False
        self.x += self.vx * facteur
        if self.x < 8 or self.x > w - self.largeur - 8:
            self.vx = -self.vx
            self.x = min(max(self.x, 8), w - self.largeur - 8)
        if random.random() < 0.006:
            self.pause = random.randint(30, 120)
        if random.random() < 0.003:
            self.vx = -self.vx
        return True

    def _aller(self, cible: float) -> bool:
        if abs(self.x - cible) <= 2:
            return False
        self.vx = abs(self.vitesse) * (1 if cible > self.x else -1)
        self.x += self.vx * 1.6
        return True

    def _gravite(self):
        if self.vsaut or self.saut > 0:
            self.saut += self.vsaut
            self.vsaut -= 0.5
            if self.saut <= 0:
                self.saut, self.vsaut = 0.0, 0.0

    def _haut(self) -> float:
        return self.b.sol - self.h_px - self.saut

    def frame(self, t: int, marche: bool) -> list[str]:
        pas = "pose"
        if marche:
            pas = "pas1" if (t // 6) % 2 == 0 else "pas2"
        return _assembler(self.defn, pas, self.cligne > 0 or self.dort)

    def miroir(self) -> bool:
        d = self.regard if self.regard is not None else self.vx
        return d < 0

    def dessiner(self, t: int, marche: bool):
        # On ne touche au canvas que si quelque chose a changé : Tk redessine toute zone touchée,
        # même si l'image et la position sont identiques. Un perso immobile ne coûte alors rien.
        lignes = self.frame(t, marche)
        img = self.b.images.get(lignes, self.defn["couleurs"], self.px, self.miroir())
        rebond = -max(1, self.px // 3) if marche and (t // 6) % 2 == 0 else 0
        y = self.b.sol - self.saut + rebond + self._decalage_y(t)
        if img is not self._img:
            self._img = img
            self.c.itemconfig(self.item, image=img)
        pos = (int(self.x), int(y))
        if pos != self._pos:
            self._pos = pos
            self.c.coords(self.item, *pos)
        o = max(4, self.largeur / 2 - self.saut / 4)
        ombre = (round(self.milieu - o), round(self.milieu + o))
        if ombre != self._ombre:
            self._ombre = ombre
            self.c.coords(self.ombre, ombre[0], self.b.sol - 3, ombre[1], self.b.sol + 3)

    def _decalage_y(self, t: int) -> float:
        return 0


class Hibou(Perso):
    nom = t("Hibou")
    defn = HIBOU
    px = PX
    vitesse = 1.2
    cris = ["Hou hou !", t("Je prends des notes, moi."), t("Chut, on révise !"), t("Hé, ça chatouille !"),
            t("Tu as bu de l'eau aujourd'hui ?"), t("Je ne suis pas un hibou de bibliothèque… enfin si."),
            t("Mon chapeau ? Diplômé de la promo 2026."), t("Clique encore et je te fais une fiche !"),
            t("Les plumes, c'est 30 % de mon intelligence."), t("Pas les yeux, pas les yeux !"),
            t("Tu révises ou tu cliques sur des hiboux ?"), t("Je vois tout, même dans le noir."),
            t("Hou-hou… c'est ma façon de dire bonjour."), t("Je tourne la tête à 270°, tu sais ?")]

    def __init__(self, bande, x):
        super().__init__(bande, x)
        self.tourne = 0  # tours de tête

    def miroir(self):
        if self.tourne > 0:
            return (self.tourne // 4) % 2 == 0
        return super().miroir()

    def tick(self, t, w):
        etat = self.b.etat
        if self.tourne > 0:
            self.tourne -= 1
        if etat == "ecrit":
            self.cible = w / 2 - self.largeur / 2
        if etat == "fete":
            if self.saut <= 0 and self.vsaut <= 0:
                self.vsaut = 7.5
            self._entretien()
            return False
        if etat == "oups":
            self.regard = None
            self._entretien()
            return False
        return super().tick(t, w)

    def frame(self, t, marche):
        assis = self.b.etat == "ecrit" and not marche
        pas = "pose"
        if marche:
            pas = "pas1" if (t // 6) % 2 == 0 else "pas2"
        return _assembler(HIBOU, pas, self.cligne > 0 or self.dort, surcouche=CARNET if assis else None)

    def _decalage_y(self, t):
        if self.b.etat == "ecrit" and self.cible is not None and abs(self.x - self.cible) <= 2:
            return -1 if (t // 15) % 2 == 0 else 0  # il gribouille
        return 0

    def dessiner(self, t, marche):
        super().dessiner(t, marche)
        c = self.c
        x0, y0 = self.x, self._haut()
        if self.b.etat == "oups":
            c.create_text(x0 + self.largeur + 6, y0 + 2 * PX, text="?", fill="#ff453a",
                          font=("Segoe UI Variable Display", 22, "bold"), tags="fx")
        if self.b.etat == "ecoute" and (t // 20) % 3 == 0:  # petites ondes sonores
            gauche = self.miroir()
            cx = x0 - 2 * PX if gauche else x0 + 15 * PX
            cy = y0 + 5 * PX
            for k in range(2):
                r = 10 + k * 10
                c.create_arc(cx - r, cy - r, cx + r, cy + r, start=140 if gauche else -40, extent=80,
                             style="arc", outline=self.b.accent, width=2, tags="fx")


class AvecQueue(Perso):
    """Sprite dessiné queue à droite : on le retourne pour que la tête soit toujours devant."""

    def miroir(self):
        return not super().miroir()


class Chat(AvecQueue):
    nom = "Mochi"
    defn = CHAT
    px = 5
    vitesse = 1.0
    cris = ["Miaou !", t("Prrrr…"), "Mrrp ?"]
    emotes_ecoute = ["♪", "…"]


class Renard(AvecQueue):
    nom = t("Roux")
    defn = RENARD
    px = 5
    vitesse = 1.4
    cris = ["Yip !", "J'ai tout compris.", t("Ça tombe à l'exam !")]


class Poussin(Perso):
    nom = t("Piou")
    defn = POUSSIN
    px = 4
    vitesse = 1.6
    cris = ["Piou !", "Piou piou !"]

    def tick(self, t, w):
        marche = super().tick(t, w)
        if marche and self.saut <= 0 and random.random() < 0.02:
            self.vsaut = 3.0  # petits sautillements
        return marche


class Grenouille(Perso):
    nom = t("Gribouille")
    defn = GRENOUILLE
    px = 5
    vitesse = 2.2
    cris = [t("Croâ !"), "Ribbit."]
    emotes_ecoute = ["♪"]

    def _balade(self, w, facteur):
        """La grenouille ne marche pas : elle bondit."""
        self.regard = None
        if self.dort:
            return False
        if self.saut > 0:
            self.x += self.vx * facteur
            if self.x < 8 or self.x > w - self.largeur - 8:
                self.vx = -self.vx
                self.x = min(max(self.x, 8), w - self.largeur - 8)
            return False
        if self.pause > 0:
            self.pause -= 1
            return False
        if random.random() < 0.3:
            self.vx = -self.vx
        self.vsaut = random.uniform(5, 7)
        self.pause = random.randint(40, 160)
        return False

    def _aller(self, cible):
        if abs(self.x - cible) <= 4:
            return False
        if self.saut <= 0:
            self.vx = abs(self.vitesse) * (1 if cible > self.x else -1)
            self.vsaut = 5
        self.x += self.vx * 1.2
        return False

    def frame(self, t, marche):
        return _assembler(GRENOUILLE, "saut" if self.saut > 0 else "pose", self.cligne > 0 or self.dort)


class Escargot(Perso):
    nom = t("Fusée")
    defn = ESCARGOT
    px = 4
    vitesse = 0.18
    cris = [t("Pas si vite…"), "J'arrive !", "…"]
    emotes_ecoute = ["…"]

    turbo = 0

    def _balade(self, w, facteur):
        if self.turbo > 0:
            self.turbo -= 1
            self.pause, self.dort = 0, False
            return super()._balade(w, 14.0)
        marche = super()._balade(w, 1.0)
        self.pause = min(self.pause, 20)
        return marche

    def _aller(self, cible):
        if abs(self.x - cible) <= 2:
            return False
        self.vx = self.vitesse * (1 if cible > self.x else -1)
        self.x += self.vx
        return True

    def frame(self, t, marche):
        return _assembler(ESCARGOT, "pose", self.cligne > 0 or self.dort)

    def dessiner(self, t, marche):
        super().dessiner(t, False)  # pas de rebond : il glisse
        if self.turbo > 0:  # traits de vitesse
            arriere = self.x + self.largeur + 4 if self.vx < 0 else self.x - 4
            sens = 1 if self.vx < 0 else -1
            for k, dy in enumerate((8, 16, 24)):
                long = 14 + 6 * ((t + k * 3) % 4)
                self.c.create_line(arriere, self.b.sol - dy, arriere + sens * long, self.b.sol - dy,
                                   fill="#98989f", width=2, tags="fx")


class Oiseau(Perso):
    nom = t("Céleste")
    defn = OISEAU
    px = 4
    vitesse = 1.8
    cris = ["Cui-cui !", "Tchip !"]

    def __init__(self, bande, x):
        super().__init__(bande, x)
        self.alt = 92.0
        self.angle = 0.0

    def tick(self, t, w):
        etat = self.b.etat
        self.regard = None
        if etat == "fete":
            self.angle += 0.12  # loopings
            self.x += self.vx * 0.6
        else:
            self.x += self.vx * (0.5 if etat == "oups" else 1.0)
        if self.x < 8 or self.x > w - self.largeur - 8:
            self.vx = -self.vx
            self.x = min(max(self.x, 8), w - self.largeur - 8)
        if random.random() < 0.003:
            self.vx = -self.vx
        if etat == "ecoute" and random.random() < 0.004:
            self.emote("♪")
        if etat == "fete" and random.random() < 0.01:
            self.emote("★")
        self._entretien()
        return True

    def frame(self, t, marche):
        return _assembler(OISEAU, "pose", self.cligne > 0, variante="bas" if (t // 5) % 2 else None)

    def _vol_y(self, t) -> float:
        h = self.alt + math.sin(t / 25 + self.phase) * 14
        if self.b.etat == "fete":
            h += math.sin(self.angle) * 26
        return h

    def _haut(self):
        return self.b.sol - self._vol_y(self.b.t) - self.h_px - self.saut

    def dessiner(self, t, marche):
        img = self.b.images.get(self.frame(t, marche), OISEAU["couleurs"], self.px, self.miroir())
        vol = self._vol_y(t)
        if img is not self._img:
            self._img = img
            self.c.itemconfig(self.item, image=img)
        pos = (int(self.x), int(self.b.sol - vol - self.saut))
        if pos != self._pos:
            self._pos = pos
            self.c.coords(self.item, *pos)
        o = max(3, 14 - vol / 10)  # petite ombre au sol
        ombre = (round(self.milieu - o), round(self.milieu + o))
        if ombre != self._ombre:
            self._ombre = ombre
            self.c.coords(self.ombre, ombre[0], self.b.sol - 2, ombre[1], self.b.sol + 2)


# --- La scène ------------------------------------------------------------------

class Bande:
    """Le hibou et ses amis, plus le décor (étoiles, nuages, herbe, fleurs)."""

    def __init__(self, canvas: tk.Canvas, sol: int, accent: str = "#0a84ff"):
        self.c = canvas
        self.sol = sol
        self.accent = accent
        self.fond = canvas.cget("bg")
        self.ombre = _melange(self.fond, "#000000", 0.45)
        self.etat = "repos"
        self.t = 0
        self.images = Images()
        self.emotes: list[list] = []
        self.confettis: list[list] = []
        self.plan: list[tuple[int, object]] = []     # actions différées (t, fonction)
        self.mouches: list[list] = []               # [x, y, ttl]
        self.papillons: list[list] = []             # [x, y, vx, couleur, phase]
        self.filantes: list[list] = []              # [x, y, ttl]
        self.langue: tuple | None = None            # (x1, y1, x2, y2, ttl) de la grenouille
        self.prochain_evt = 300
        self.prochaine_replique = 450
        self.lucioles = [[random.uniform(0, 1), random.uniform(40, sol - 20), random.random() * 6.28]
                         for _ in range(10)]
        self._decor()
        w = 820
        self.escargot = Escargot(self, w * 0.06)
        self.grenouille = Grenouille(self, w * 0.2)
        self.poussin = Poussin(self, w * 0.34)
        self.chat = Chat(self, w * 0.64)
        self.renard = Renard(self, w * 0.8)
        self.hibou = Hibou(self, w * 0.46)
        self.oiseau = Oiseau(self, w * 0.3)
        self.amis = [self.escargot, self.grenouille, self.poussin, self.chat, self.renard, self.oiseau]
        self.tous = self.amis[:-1] + [self.hibou, self.oiseau]  # ordre d'affichage
        self._tick()

    # API utilisée par la fenêtre ---------------------------------------------------
    def dire(self, texte: str, duree_s: float = 5.0):
        self.hibou.dire(texte, duree_s)

    def changer(self, etat: str, phrase: str | None = None):
        if etat != self.etat:
            ancien, self.etat = self.etat, etat
            for p in self.tous:
                p.pause = 0
                p.dort = False
                p.cible = None
                p.regard = None
            if etat == "fete":
                self._lancer_confettis()
                self.plan.append((self.t + 150, lambda: self.hibou.dire(random.choice(REPLIQUES["fini"]), 5)))
                for p in self.amis:
                    p.vsaut = random.uniform(4, 8)
                    p.emote(random.choice(["★", "♥"]))
            elif etat == "oups":
                for p in self.amis:
                    p.emote("!")
            elif etat == "ecrit":
                self._rassembler()
            elif etat == "ecoute" and ancien == "repos":
                random.choice(self.amis).emote("♪")
        if phrase:
            self.dire(phrase)

    # décor -------------------------------------------------------------------------
    def _decor(self):
        c = self.c
        self.etoiles = []
        for _ in range(26):
            x, y = random.uniform(0, 1), random.uniform(8, self.sol - 95)
            it = c.create_rectangle(0, 0, 0, 0, fill=self.fond, outline="", tags="decor")
            self.etoiles.append([x, y, it, random.random() * 6.28, random.choice((2, 2, 3)), None])
        self.nuages = []
        for _ in range(3):
            items = [c.create_oval(0, 0, 0, 0, fill=_melange(self.fond, "#ffffff", 0.05), outline="",
                                   tags="decor") for _ in range(3)]
            self.nuages.append([random.uniform(0, 900), random.uniform(14, 60), random.uniform(0.08, 0.2),
                                random.uniform(0.8, 1.3), items, None])
        c.create_line(0, self.sol, 4000, self.sol, fill=_melange(self.fond, "#ffffff", 0.1), tags="decor")
        herbe = _melange(self.fond, "#30d158", 0.35)
        self.touffes = []
        for _ in range(28):
            self.touffes.append((random.uniform(0, 1),
                                 [c.create_line(0, 0, 0, 0, fill=herbe, width=2, tags="decor") for _ in range(3)]))
        self.fleurs = []
        for _ in range(7):
            col = random.choice(["#ff8fab", "#ffd60a", "#bf5af2", "#64d2ff"])
            self.fleurs.append((random.uniform(0, 1), c.create_line(0, 0, 0, 0, fill=herbe, width=2, tags="decor"),
                                c.create_oval(0, 0, 0, 0, fill=col, outline="", tags="decor")))
        self._largeur_decor = 0

    def _placer_decor(self, w: int):
        c = self.c
        if w != self._largeur_decor:  # ce qui est fixe ne bouge qu'au redimensionnement
            self._largeur_decor = w
            for x, brins in self.touffes:
                bx = x * w
                for k, it in enumerate(brins):
                    c.coords(it, bx + k * 3, self.sol, bx + k * 3 + (k - 1) * 2, self.sol - 5 - (k == 1) * 3)
            for x, tige, fleur in self.fleurs:
                fx = x * w
                c.coords(tige, fx, self.sol, fx, self.sol - 9)
                c.coords(fleur, fx - 3, self.sol - 14, fx + 3, self.sol - 8)
            for e in self.etoiles:
                c.coords(e[2], e[0] * w, e[1], e[0] * w + e[4], e[1] + e[4])
        if self.t % 3 == 0:  # étoiles qui scintillent (8 niveaux : on ne repeint que si ça change)
            for e in self.etoiles:
                niveau = round(4 * (math.sin(self.t / 40 + e[3]) + 1))
                if niveau != e[5]:
                    e[5] = niveau
                    c.itemconfig(e[2], fill=_melange(self.fond, "#ffffff", 0.06 + 0.3 * niveau / 8))
        for n in self.nuages:  # nuages qui dérivent (redessinés seulement quand ils avancent d'un pixel)
            n[0] += n[2]
            if n[0] > w + 60:
                n[0] = -120
            x, y, _, k, items = n[:5]
            if round(x) == n[5]:
                continue
            n[5] = x = round(x)
            for i, it in enumerate(items):
                dx, dy, r = [(0, 6, 16), (18, 0, 20), (38, 6, 15)][i]
                c.coords(it, x + dx * k, y + dy * k, x + (dx + 2 * r) * k, y + (dy + r * 1.4) * k)

    def _rassembler(self):
        centre = self._largeur() / 2
        places = [-240, -175, -115, 105, 190]
        sols = [p for p in self.amis if not isinstance(p, Oiseau)]
        random.shuffle(places)
        for p, d in zip(sols, places):
            p.cible = centre + d - p.largeur / 2

    # animation ---------------------------------------------------------------------
    def _largeur(self) -> int:
        return max(self.c.winfo_width(), 300)

    def _tick(self):
        try:
            if not self.c.winfo_exists():
                return
        except tk.TclError:
            return
        if self.c.winfo_toplevel().state() == "iconic" or not self.c.winfo_ismapped():
            self.c.after(400, self._tick)  # fenêtre réduite : rien à montrer, on attend sans calculer
            return
        self.t += 1
        w = self._largeur()
        self.c.delete("fx")
        self._placer_decor(w)
        marches = {p: p.tick(self.t, w) for p in self.tous}
        self._rencontres()
        self._vie(w)
        for p in self.tous:
            p.dessiner(self.t, marches[p])
        for p in self.tous:
            self._dessiner_bulle(p, w)
        self._dessiner_extras(w)
        self._dessiner_emotes()
        self._dessiner_confettis()
        self.c.tag_raise("fx")
        self.c.after(33, self._tick)

    def _rencontres(self):
        """Deux amis qui se croisent s'arrêtent parfois pour se saluer."""
        if self.etat != "repos" or self.t % 10:
            return
        sols = [p for p in self.tous if not isinstance(p, Oiseau) and not p.dort and p.pause == 0]
        for i, a in enumerate(sols):
            for b in sols[i + 1:]:
                if abs(a.milieu - b.milieu) < (a.largeur + b.largeur) / 2 + 6 and random.random() < 0.25:
                    a.pause = b.pause = random.randint(50, 110)
                    a.vx = abs(a.vx) * (1 if b.milieu > a.milieu else -1)
                    b.vx = abs(b.vx) * (1 if a.milieu > b.milieu else -1)
                    a.emote(random.choice(["♥", "♪", "!", "☺"]))
                    self.c.after(400, lambda b=b: b.emote(random.choice(["♥", "♪", "☺"])))
                    return

    def _dessiner_bulle(self, p: Perso, w: int):
        """Bulle créée une fois par réplique, puis seulement déplacée (le texte n'est pas remis en page)."""
        c = self.c
        tag = f"bulle{id(p)}"
        if p.bulle_ttl <= 0 or not p.bulle_txt:
            if p._bulle is not None:
                c.delete(tag)
                p._bulle = None
            return
        grand = isinstance(p, Hibou)
        pad, r = (11, 9) if grand else (7, 7)
        if p._bulle is None or p._bulle["txt"] != p.bulle_txt:
            c.delete(tag)
            tid = c.create_text(0, 0, text=p.bulle_txt, font=("Segoe UI Variable Text", 11 if grand else 9),
                                fill="#1c1c1e", anchor="sw", tags=(tag,))
            bx1, by1, bx2, by2 = c.bbox(tid)
            iid = c.create_image(0, 0, anchor="nw", tags=(tag,))
            c.tag_raise(tid, iid)
            p._bulle = {"txt": p.bulle_txt, "lw": bx2 - bx1, "lh": by2 - by1, "tid": tid, "iid": iid,
                        "img": None, "pos": None}
        b = p._bulle
        mid = p.milieu
        bx = min(max(mid - b["lw"] / 2 - pad, 6), w - b["lw"] - 2 * pad - 6)
        by = p._haut() - 12
        x1, y1 = round(bx), round(by - b["lh"] - 7)
        cle = (round(bx + b["lw"] + 2 * pad) - x1, round(by + 5) - y1, round(mid - x1))
        if cle != b["img"]:
            b["img"] = cle
            c.itemconfig(b["iid"], image=lisse.bulle(cle[0], cle[1], r, "#f5f5f7", cle[2]))
        if (x1, y1) != b["pos"]:
            b["pos"] = (x1, y1)
            c.coords(b["iid"], x1, y1)
            c.coords(b["tid"], x1 + pad, y1 + b["lh"] + 6)

    def _dessiner_emotes(self):
        couleurs = {"♥": "#ff6482", "♪": "#64d2ff", "♫": "#64d2ff", "★": "#ffd60a", "z": "#98989f",
                    "!": "#ff9f0a", "?": "#ff9f0a", "✎": "#bf5af2", "☺": "#30d158", "…": "#98989f"}
        vivants = []
        for e in self.emotes:
            e[1] -= 0.6
            e[3] -= 1
            if e[3] > 0:
                t = 1 - e[3] / 45
                coul = _melange(couleurs.get(e[2], "#f5f5f7"), self.fond, max(0.0, t - 0.5) * 2)
                self.c.create_text(e[0] + math.sin(e[3] / 5) * 3, e[1], text=e[2], fill=coul,
                                   font=("Segoe UI Symbol", 12, "bold"), tags="fx")
                vivants.append(e)
        self.emotes = vivants

    def _lancer_confettis(self):
        w = self._largeur()
        palette = ["#0a84ff", "#30d158", "#ffd60a", "#ff6482", "#bf5af2", "#64d2ff", "#ff9f0a"]
        for _ in range(110):
            self.confettis.append([random.uniform(0, w), random.uniform(-80, 0), random.uniform(-1.5, 1.5),
                                   random.uniform(1, 3), random.choice(palette), random.randint(60, 150),
                                   random.random() * 6.28])

    def _dessiner_confettis(self):
        if not self.confettis:
            return
        vivants = []
        for p in self.confettis:
            p[0] += p[2] + math.sin(p[6] + p[5] / 8) * 0.6
            p[1] += p[3]
            p[3] += 0.04
            p[5] -= 1
            if p[5] > 0 and p[1] < self.sol + 10:
                larg = 2 + abs(math.sin(p[6] + p[5] / 5)) * 3  # le confetti tourne sur lui-même
                self.c.create_rectangle(p[0], p[1], p[0] + larg, p[1] + 4, fill=p[4], outline="", tags="fx")
                vivants.append(p)
        self.confettis = vivants


# --- Répliques -------------------------------------------------------------------

REPLIQUES = {
    "repos": [
        t("Un cours à transcrire ? Je suis prêt."),
        t("Astuce : enregistre dès que le prof parle, je trie après."),
        t("Mochi a encore dormi sur le clavier."),
        t("Piou veut devenir développeur. Il a 3 jours."),
        t("Fusée s'entraîne pour le marathon. Depuis mars."),
        t("Céleste dit qu'il voit ta maison d'ici."),
        t("Roux prétend qu'il sait déjà tout le programme."),
        t("Gribouille a mangé une mouche. Encore."),
        t("Relis tes notes le soir même, tu les retiendras mieux."),
        t("Une pause de 5 min toutes les 25 min, c'est la méthode Pomodoro."),
        t("Les points importants sont dans « Points importants ». Logique."),
        t("Tu savais que je peux tourner la tête à 270° ?"),
        t("Si un support manque, je le cherche tout seul sur le drive."),
        t("J'adore l'odeur des notes fraîchement rédigées."),
        t("Bois un verre d'eau, ton cerveau te dira merci."),
        t("On fait une ola ? Clique sur nous !"),
        t("Hou hou… y'a quelqu'un ?"),
        t("Je compte les étoiles en t'attendant : 26."),
        t("Un hibou, ça dort le jour. Moi je bosse. Respecte."),
        t("Tes notes partent aussi sur Notion, dans la base « Notes de cours »."),
        t("Je suis à 98 % plume, 2 % café."),
        t("Les fiches de révision ne se font pas toutes seules… ah si, en fait."),
        t("Ferme les onglets inutiles, le rédacteur aime la RAM."),
    ],
    "matin": [t("Bien dormi ? Moi non, je suis un hibou."), t("Café ? Thé ? Transcription ?"),
              t("Premier cours de la journée, on y va doucement.")],
    "midi": [t("C'est l'heure de manger, Gribouille a déjà commencé."), t("Pause déj' ! Je garde les notes au chaud.")],
    "soir": [t("Il se fait tard, c'est MON heure."), t("Les lucioles sont sorties, la journée est finie."),
             t("Relis tes notes de la journée, 10 minutes suffisent.")],
    "nuit": [t("Tu devrais dormir… moi je veille."), t("Le sommeil aide à fixer ce que tu as appris aujourd'hui."),
             "Chut, Mochi dort."],
    "vendredi": [t("Vendredi ! Encore un effort."), t("Bon week-end bientôt. Les notes seront là lundi.")],
    "ecoute": [
        t("Je note, je note…"), t("Ça a l'air important, ça."), t("Hmm, intéressant."),
        t("Le prof parle vite, mais je suis plus rapide."), t("Je repère les moments où il insiste."),
        t("J'ai les plumes qui frissonnent, c'est passionnant."), t("Silence, je capte !"),
        t("Céleste écoute aussi, d'en haut."),
    ],
    "ecrit": [
        t("Je mets tout au propre."), t("Un titre, une liste, un point important…"),
        t("Je vérifie chaque phrase contre l'audio."), t("Mochi, arrête de marcher sur le carnet !"),
        t("Je souligne les définitions."), t("Encore quelques pages…"), t("Roux me dicte, je recopie."),
        t("Je relie l'oral au support, page par page."), t("Ça va faire de belles fiches."),
    ],
}


def _moment() -> str | None:
    now = dt.datetime.now()
    if now.weekday() == 4 and random.random() < 0.3:
        return "vendredi"
    h = now.hour
    if 6 <= h < 10:
        return "matin"
    if 12 <= h < 14:
        return "midi"
    if 19 <= h < 23:
        return "soir"
    if h >= 23 or h < 6:
        return "nuit"
    return None


def _nuit() -> bool:
    h = dt.datetime.now().hour
    return h >= 19 or h < 7


def _vie(self: Bande, w: int):
    """Petites scènes et répliques spontanées."""
    t = self.t
    for quand, action in [a for a in self.plan if a[0] <= t]:
        action()
    self.plan = [a for a in self.plan if a[0] > t]

    # répliques du hibou
    if t >= self.prochaine_replique:
        if self.hibou.bulle_ttl <= 0 and self.etat in ("repos", "ecoute", "ecrit"):
            liste = REPLIQUES[self.etat]
            m = _moment() if self.etat == "repos" and random.random() < 0.35 else None
            self.hibou.dire(random.choice(REPLIQUES[m] if m else liste), 6)
        self.prochaine_replique = t + random.randint(450, 900) if self.etat == "repos" else t + random.randint(900, 1500)

    # un ami lâche une réplique de temps en temps
    if self.etat in ("repos", "ecoute") and random.random() < 0.0022:
        ami = random.choice([a for a in self.amis if not a.dort] or [self.hibou])
        if ami.bulle_ttl <= 0 and self.hibou.bulle_ttl <= 0:
            ami.dire(random.choice(ami.cris), 3.5)

    # étoile filante et papillons : dans tous les états
    if random.random() < 0.0015:
        self.filantes.append([random.uniform(w * 0.3, w), random.uniform(5, 40), 32])
        if self.etat == "repos" and random.random() < 0.4 and self.hibou.bulle_ttl <= 0:
            self.hibou.dire(t("Une étoile filante ! Fais un vœu."), 3)

    if t < self.prochain_evt:
        return
    self.prochain_evt = t + random.randint(330, 750)  # une scène toutes les 11 à 25 s
    if self.etat == "ecoute":
        random.choice([self._papillon, self._mouche, self._file_indienne])()
        return
    if self.etat != "repos":
        return
    random.choice([self._poursuite, self._mouche, self._file_indienne, self._sprint, self._papillon,
                   self._ola, self._hou_hou, self._mouche, self._poursuite])()


def _poursuite(self: Bande):
    self.chat.suivre, self.chat.suivre_dx, self.chat.suivre_ttl = self.oiseau, 0, 260
    self.chat.emote("!")
    for k in range(5):  # le chat bondit pour attraper l'oiseau
        self.plan.append((self.t + 60 + k * 45, lambda: self.chat.vsaut == 0 and setattr(self.chat, "vsaut", 7.5)))
    self.plan.append((self.t + 270, lambda: self.chat.dire(t("Un jour, je l'aurai."), 2.5)))
    self.oiseau.dire(random.choice([t("Même pas peur !"), "Trop lent !", "Cui-cui ♪"]), 2.5)


def _mouche(self: Bande):
    g = self.grenouille
    if g.dort:
        return
    cote = 1 if g.milieu < self._largeur() - 120 else -1
    self.mouches.append([g.milieu + cote * random.uniform(55, 80), self.sol - random.uniform(45, 70), 75])
    g.vx = abs(g.vx) * cote
    g.pause = 90
    g.emote("!")

    def gober():
        if not self.mouches:
            return
        m = self.mouches.pop(0)
        bouche = (g.milieu + cote * 12, g._haut() + 5 * g.px)
        self.langue = (*bouche, m[0], m[1], 6)
        g.emote("♥")
        g.dire(random.choice(["Miam !", "Croustillant.", t("Protéines !")]), 2)
    self.plan.append((self.t + 55, gober))


def _file_indienne(self: Bande):
    self.poussin.suivre, self.poussin.suivre_dx, self.poussin.suivre_ttl = self.hibou, -70, 330
    self.renard.suivre, self.renard.suivre_dx, self.renard.suivre_ttl = self.poussin, -60, 330
    if self.hibou.bulle_ttl <= 0:
        self.hibou.dire(random.choice([t("Suivez-moi, on fait le tour !"), t("En file indienne, les petits !")]), 3)
    self.poussin.emote("♪")


def _sprint(self: Bande):
    self.escargot.turbo = 70
    self.escargot.dire(t("VROUUUM !"), 2)
    self.plan.append((self.t + 80, lambda: self.escargot.dire(t("… pfiou."), 2)))


def _papillon(self: Bande):
    w = self._largeur()
    gauche = random.random() < 0.5
    self.papillons.append([-10 if gauche else w + 10, random.uniform(60, self.sol - 40),
                           random.uniform(0.9, 1.5) * (1 if gauche else -1),
                           random.choice(["#ff8fab", "#64d2ff", "#ffd60a", "#bf5af2"]), random.random() * 6])
    self.plan.append((self.t + 40, lambda: self.poussin.emote("♥")))


def _ola(self: Bande):
    if self.hibou.bulle_ttl <= 0:
        self.hibou.dire(t("La ola !"), 2.5)
    rangs = sorted([p for p in self.tous if not isinstance(p, Oiseau)], key=lambda p: p.x)
    for i, p in enumerate(rangs):
        def saut(p=p):
            p.dort = False
            if p.saut <= 0:
                p.vsaut = 6.5
        self.plan.append((self.t + 20 + i * 7, saut))


def _hou_hou(self: Bande):
    self.hibou.tourne = 32
    self.hibou.dire(t("Hou hou !"), 2)
    self.hibou.emote("♪")


def _dessiner_extras(self: Bande, w: int):
    c, t = self.c, self.t
    if _nuit():  # lucioles
        for l in self.lucioles:
            l[2] += 0.03
            x = (l[0] * w + math.sin(l[2] * 1.3) * 30) % w
            y = l[1] + math.cos(l[2]) * 12
            lum = (math.sin(l[2] * 4) + 1) / 2
            coul = _melange(self.fond, "#d4ff70", 0.25 + 0.6 * lum)
            c.create_oval(x - 2, y - 2, x + 2, y + 2, fill=coul, outline="", tags="fx")
    vivantes = []
    for f in self.filantes:  # étoiles filantes
        f[0] -= 9
        f[1] += 3.5
        f[2] -= 1
        if f[2] > 0:
            for k in range(6):
                coul = _melange("#ffffff", self.fond, k / 6)
                c.create_line(f[0] + k * 6, f[1] - k * 2.3, f[0] + (k + 1) * 6, f[1] - (k + 1) * 2.3,
                              fill=coul, width=2, tags="fx")
            vivantes.append(f)
    self.filantes = vivantes
    restants = []
    for m in self.mouches:  # mouche qui bourdonne
        m[2] -= 1
        if m[2] > 0:
            x = m[0] + math.sin(t / 2) * 4
            y = m[1] + math.cos(t / 3) * 3
            c.create_oval(x - 2, y - 2, x + 2, y + 2, fill="#3a3a3c", outline="", tags="fx")
            aile = 3 if t % 4 < 2 else 1
            c.create_oval(x - 4, y - 2 - aile, x, y - 1, fill="#e5e5ea", outline="", tags="fx")
            restants.append(m)
    self.mouches = restants
    if self.langue:  # langue de la grenouille
        x1, y1, x2, y2, ttl = self.langue
        c.create_line(x1, y1, x2, y2, fill="#ff6482", width=3, capstyle="round", tags="fx")
        self.langue = (x1, y1, x2, y2, ttl - 1) if ttl > 1 else None
    vivants = []
    for p in self.papillons:  # papillons
        p[0] += p[2]
        p[4] += 0.25
        y = p[1] + math.sin(p[4] / 2) * 10
        if -20 < p[0] < w + 20:
            ouv = abs(math.sin(p[4])) * 5 + 1
            c.create_oval(p[0] - ouv, y - 5, p[0], y + 1, fill=p[3], outline="", tags="fx")
            c.create_oval(p[0], y - 5, p[0] + ouv, y + 1, fill=p[3], outline="", tags="fx")
            c.create_line(p[0], y - 5, p[0], y + 3, fill="#1c1c1e", width=1, tags="fx")
            vivants.append(p)
    self.papillons = vivants


for _f in (_vie, _poursuite, _mouche, _file_indienne, _sprint, _papillon, _ola, _hou_hou, _dessiner_extras):
    setattr(Bande, _f.__name__, _f)
# --- Humour (assumé) ---------------------------------------------------------------

REPLIQUES["repos"] += [
    t("J'ai vu ton historique de navigation. Je dis rien. Mais j'ai vu."),
    t("Tu procrastines ou tu « organises ta motivation » ?"),
    t("Si tu me laisses seul trop longtemps, je lis tes mails."),
    t("Mochi a vomi une boule de poils sur le dossier SIBD. Je n'ai rien dit au prof."),
    t("Roux a tenté de draguer Céleste. Elle l'a laissé en vu."),
    t("Gribouille dit que la mouche était consentante."),
    t("Piou a demandé d'où viennent les œufs. Silence gêné général."),
    t("Fusée est en couple avec une feuille de salade. Ça avance… doucement."),
    t("Mon carnet contient tes notes et quelques ragots sur la classe."),
    t("Le Wi-Fi de l'école, c'est comme ma vie amoureuse : instable."),
    t("J'ai un doctorat en hululement. Non reconnu par l'État."),
    t("Tu as 47 onglets ouverts. Moi, j'ai 2 yeux. Fais le calcul."),
    t("La RAM, c'est comme les potes : t'en as jamais assez quand Qwen débarque."),
    t("8 Go de RAM en 2026. Respect, guerrier."),
    t("Si tu fermes la fenêtre, je hante ton OneDrive."),
    t("J'ai pas de bras mais je t'aurais bien mis une claque pour que tu révises."),
    t("Un jour, je ferai les partiels à ta place. Pas aujourd'hui."),
    t("Tu sens ça ? C'est l'odeur de la note éliminatoire."),
    t("Le café, c'est pour les faibles. Moi je carbure à la transcription."),
    t("Roux a écrit « SQL » sur sa main. Il ne sait pas pourquoi."),
    t("Piou croit qu'un pare-feu, c'est pour faire des barbecues."),
    t("Céleste a vu le prof garer sa voiture. Pas ouf, le créneau."),
    t("Mochi a renversé ton verre. Exprès. Il te regarde."),
    t("Quand tu bâilles, je compte. T'en es à 14."),
    t("Une révision par jour éloigne le rattrapage pour toujours."),
    t("Gribouille a mangé le support du prof. C'était du PDF, c'est indigeste."),
    t("Je ne suis pas en retard, je suis en mode asynchrone."),
    t("Je suis pas chauve, c'est mon chapeau qui me rend mystérieux."),
    t("Clique sur Fusée. Il adore. Enfin, je crois. Il répond dans 3 jours."),
    t("Si t'as une bonne note, je prends 50 %. C'est le contrat."),
    t("Un hibou qui prend des notes. Darwin aurait pas vu venir."),
    t("Ton bureau est rangé ? Ton bureau Windows, je parle. Non. Évidemment."),
    t("Je juge en silence. Enfin, en bulle."),
    t("Céleste a fait caca sur l'antenne Wi-Fi. Ça explique des choses."),
    t("Roux et Mochi se disputent le radiateur. Comme d'hab."),
    t("Ça fait 10 minutes que tu me regardes. Ça va, je suis beau ?"),
]
REPLIQUES["matin"] += [
    t("T'as la tête d'un fichier corrompu ce matin."),
    t("8 h du mat, même Mochi refuse de se lever."),
    t("Le premier qui parle avant le café se fait gober par Gribouille."),
]
REPLIQUES["midi"] += [
    "Kebab ou sandwich triangle triste ? Choisis bien.",
    t("Fusée a commandé à manger. Livraison prévue jeudi."),
]
REPLIQUES["soir"] += [
    t("Encore là ? T'as pas de vie, ou t'as juste des partiels ?"),
    t("Le soir, je deviens philosophe. Ou fatigué. C'est pareil."),
    "Netflix t'appelle. Moi aussi. Choisis-moi.",
]
REPLIQUES["nuit"] += [
    t("3 h du mat. Soit tu révises, soit tu regardes des vidéos de chats. Mochi est vexé."),
    t("La nuit, c'est mon heure. Toi, c'est celle de dormir. Ouste."),
    t("Si tu lis ça à 2 h du matin, je préviens ta mère."),
]
REPLIQUES["vendredi"] += [
    t("Vendredi : le cerveau est déjà en week-end, seul le corps est présent."),
    t("Ce soir, Roux sort en boîte. Il va encore danser comme un renard bourré."),
]
REPLIQUES["ecoute"] += [
    t("Il a dit « c'est simple ». C'est jamais simple."),
    t("Quelqu'un mâche bruyamment au fond. Je l'entends. Je le juge."),
    t("Si le prof dit « pour l'examen », je hurle intérieurement."),
    t("Le voisin ronfle. Je le transcris aussi ?"),
    t("J'entends un téléphone vibrer. C'est pas le tien, hein ?"),
    t("Le prof a dit « euh » 37 fois. Je compte, c'est mon hobby."),
    t("Concentre-toi, moi je fais le sale boulot."),
    t("Céleste s'est endormie. Le cours est si passionnant."),
    t("Si tu dors, je ne dirai rien. Promis. Enfin, peut-être à Notion."),
    t("Je capte même les messes basses du fond. Surtout elles."),
    t("Le prof parle à son PowerPoint comme à un vieil ami."),
    t("Encore une diapo avec 400 mots. Respire."),
]
REPLIQUES["ecrit"] += [
    t("Je réécris ton cours en mieux. Le prof m'en voudra pas. Il saura pas."),
    t("Qwen rame. Je l'encourage avec des petits « hou » motivants."),
    t("Je fais une fiche si propre que tu vas pleurer."),
    t("Mochi s'est assis sur le clavier. Les notes contiennent « ffffffffff »."),
    t("Je supprime les blagues nulles du prof. Il n'en reste aucune."),
    t("Je résume deux heures de cours en dix lignes. Désolé pour le prof."),
    t("Ton PC chauffe. Je pourrais cuire un œuf. Piou, sors de là."),
    t("Patience, la rédaction c'est comme les pâtes : faut pas ouvrir la casserole."),
    t("J'enlève les « en fait » du prof. Ça fait gagner 40 minutes."),
]
REPLIQUES["fini"] = [
    t("Notes prêtes. Tu peux faire semblant d'avoir suivi."),
    t("Et voilà ! Maintenant faut les relire, hein. Pas juste les admirer."),
    t("Livré. Pourboire accepté en souris (Gribouille préfère les mouches)."),
    t("C'est prêt. J'ai même mis des titres, je suis trop bon."),
]

Hibou.cris += [
    t("Arrête de me tripoter, on n'a pas gardé les hiboux ensemble."),
    t("Encore un clic et j'appelle la SPA."),
    t("Oui c'est moi la star, les autres sont figurants."),
    t("Tu me cliques dessus au lieu de réviser. Classique."),
    t("Ça fait du bien. Un peu plus à gauche."),
    t("Je suis un hibou, pas un bouton."),
    t("Attention, je mords. Non je mens, j'ai un bec."),
    t("Bas les pattes, j'ai un rendez-vous avec Qwen."),
]
Chat.cris += [t("Caresse-moi. Non, pas comme ça. Dégage."), t("Je t'ignore, c'est mon métier."),
              t("Donne des croquettes ou j'efface tes notes."), t("Mrrrr… le radiateur est à moi.")]
Renard.cris += [t("Je suis le plus malin de la bande. Et le plus beau."), t("Tu veux mes notes ? 5 € la page."),
                t("J'ai copié sur Piou. Erreur fatale."), t("Ce soir je sors, ne m'attends pas.")]
Poussin.cris += [t("Je suis petit mais j'ai le bac !"), t("Piou ! (traduction : t'es nul en SQL)"),
                 t("C'est quoi un œuf ? Personne ne veut me répondre…")]
Grenouille.cris += [t("Croâ. (j'ai faim)"), t("Un bisou ? Je suis peut-être un prince."),
                    t("Les mouches, c'est mon régime protéiné."), t("Ribbit. Ça veut dire « révise ».")]
Escargot.cris += [t("Laisse-moi, je suis en pleine accélération."), t("J'arrive pour le cours de lundi. L'année prochaine."),
                  t("Ma coquille est un loft. Tout équipé.")]
Oiseau.cris += [t("Je vois ton écran d'en haut. Révise."), t("Je chie où je veux, je suis libre."),
                t("Cui-cui ! (ça veut dire « t'as raté un truc »)")]



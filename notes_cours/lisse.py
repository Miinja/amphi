"""Formes arrondies lissées pour Tk.

Le canvas Tk ne lisse pas les courbes (bords en escalier). On dessine donc les formes avec
Pillow à 3× la taille, on réduit (anti-crénelage), et on affiche l'image. Les images sont
gardées en cache : une forme d'une taille et d'une couleur données n'est calculée qu'une fois.
"""
from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw, ImageTk

SS = 3  # sur-échantillonnage


def _rgba(c: str | None):
    if not c:
        return (0, 0, 0, 0)
    return (int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16), 255)


@lru_cache(maxsize=1024)
def pilule(larg: int, haut: int, r: float, couleur: str, fond: str | None = None) -> ImageTk.PhotoImage:
    """Rectangle aux coins arrondis, lissé. fond=None : transparent autour."""
    larg, haut = max(int(larg), 1), max(int(haut), 1)
    img = Image.new("RGBA", (larg * SS, haut * SS), _rgba(fond))
    r = max(0.0, min(r, larg / 2, haut / 2))
    ImageDraw.Draw(img).rounded_rectangle((0, 0, larg * SS - 1, haut * SS - 1), radius=r * SS,
                                          fill=_rgba(couleur))
    return ImageTk.PhotoImage(img.resize((larg, haut), Image.LANCZOS))


@lru_cache(maxsize=512)
def bulle(larg: int, haut: int, r: float, couleur: str, x_queue: int, queue: int = 7) -> ImageTk.PhotoImage:
    """Bulle de BD : rectangle arrondi + petite pointe vers le bas à x_queue (image haute de haut+queue)."""
    larg, haut = max(int(larg), 1), max(int(haut), 1)
    img = Image.new("RGBA", (larg * SS, (haut + queue) * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, larg * SS - 1, haut * SS - 1), radius=r * SS, fill=_rgba(couleur))
    xq = min(max(x_queue, r + 6), larg - r - 6) * SS
    d.polygon([(xq - 6 * SS, haut * SS - SS), (xq + 6 * SS, haut * SS - SS), (xq, (haut + queue) * SS)],
              fill=_rgba(couleur))
    return ImageTk.PhotoImage(img.resize((larg, haut + queue), Image.LANCZOS))

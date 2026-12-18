"""Génère amphi.ico (le hibou pixel) pour le raccourci et la fenêtre."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from .config import RACINE_OUTIL
from .mascotte import COULEURS, sprite

ICONE = RACINE_OUTIL / "amphi.ico"


def image(taille: int = 256) -> Image.Image:
    lignes = sprite()
    h, w = len(lignes), max(len(l) for l in lignes)
    petit = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for y, ligne in enumerate(lignes):
        for x, ch in enumerate(ligne):
            if ch != ".":
                c = COULEURS[ch].lstrip("#")
                petit.putpixel((x, y), (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), 255))
    # carré centré, agrandi sans flou (pixel art)
    cote = max(w, h)
    carre = Image.new("RGBA", (cote, cote), (0, 0, 0, 0))
    carre.paste(petit, ((cote - w) // 2, (cote - h) // 2))
    return carre.resize((taille, taille), Image.NEAREST)


def generer(chemin: Path = ICONE) -> Path:
    image(256).save(chemin, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return chemin


if __name__ == "__main__":
    print(generer())

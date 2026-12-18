"""Outils texte : normalisation, mots-outils, racinisation grossière, horodatage."""
from __future__ import annotations

import re
import unicodedata

MOTS_OUTILS = set("""
a à au aux avec ce ces cet cette ceci cela ça celui celle ceux celles chez comme comment dans de des du
donc elle elles en encore est et été être eu fait faire faut il ils je j la le les leur leurs lui ma mais
me même mes moi mon ne ni nos notre nous on ou où par pas peu peut plus pour pourquoi quand que quel
quelle quelles quels qui quoi sa sans se ses si son sont sur ta te tes toi ton tous tout toute toutes
très tu un une vos votre vous y voilà alors bon bah ben euh hein oui non voila parce puis aussi après
avant bien ici là deux trois c d l m n s t qu jusqu lorsque puisque ainsi car dont entre leurs
avoir ai as avons avez ont avait avaient sera seront serait était étaient étais suis es sommes êtes
va vais vas allez allons vont fois chose choses truc trucs genre quoi enfin voilà ok okay
the of and to in is are be was were it this that for on with as by an or at from you we they he she
not but have has had do does did so if then than there their what which who will would can could
""".split())


def sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


MOT_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9][A-Za-zÀ-ÖØ-öø-ÿ0-9_\-\.]*[A-Za-zÀ-ÖØ-öø-ÿ0-9]|[A-Za-zÀ-ÖØ-öø-ÿ0-9]")


def mots(s: str) -> list[str]:
    return MOT_RE.findall(s)


def racine(mot: str) -> str:
    m = sans_accents(mot.lower())
    return m[:6]


def jetons(s: str) -> list[str]:
    """Mots porteurs de sens, normalisés et racinisés (pour comparer support et oral)."""
    out = []
    for w in mots(s):
        wl = w.lower()
        if wl in MOTS_OUTILS or sans_accents(wl) in MOTS_OUTILS:
            continue
        if len(wl) < 3 and not wl.isdigit():
            continue
        out.append(racine(wl))
    return out


def hms(t: float) -> str:
    t = max(0, int(t))
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def parse_hms(s: str) -> float | None:
    m = re.fullmatch(r"\s*\[?(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\]?\s*", s or "")
    if not m:
        return None
    h, mi, se = m.groups()
    return int(h or 0) * 3600 + int(mi) * 60 + int(se)


def couverture(affirmation: str, source_jetons: set[str]) -> float:
    """Part des mots porteurs de sens de l'affirmation présents dans la source (0..1)."""
    j = set(jetons(affirmation))
    if not j:
        return 1.0
    return len(j & source_jetons) / len(j)


def nettoyer(s: str) -> str:
    s = s.replace(" ", " ").replace("​", "")
    s = re.sub(r"[-\x0b\x0c]", " ", s)  # puces Wingdings (zone privée), sauts de ligne PowerPoint
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()

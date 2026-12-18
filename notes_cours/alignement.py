"""Alignement de la transcription sur le support (slide/page/partie).

Principe :
  1. la transcription est découpée en fenêtres d'environ 45 s ;
  2. chaque fenêtre est comparée à chaque section du support (TF-IDF + cosinus) ;
  3. une programmation dynamique choisit, pour chaque fenêtre, la section la plus probable
     en favorisant un déroulé dans l'ordre du support (on avance, on reste, on saute rarement,
     on revient en arrière encore plus rarement).
Pas de LLM ici : c'est rapide, déterministe et ne peut rien inventer.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from .supports import Section
from .texte import hms, jetons

FENETRE_S = 30.0
# Pénalités de la programmation dynamique (à l'échelle des similarités cosinus, ~0..0.5)
P_AVANCE = 0.02        # passer à la section suivante
P_SAUT = 0.015         # par section sautée
P_RETOUR = 0.12        # revenir en arrière
SEUIL_HORS_SUPPORT = 0.04


@dataclass
class Fenetre:
    debut: float
    fin: float
    segments: list[dict]
    section: int = -1
    score: float = 0.0
    hors_cours: bool = False  # bavardage probable (voir marquer_hors_cours)

    @property
    def texte(self) -> str:
        return " ".join(s["texte"] for s in self.segments)

    @property
    def hors_support(self) -> bool:
        return self.score < SEUIL_HORS_SUPPORT


@dataclass
class Partie:
    """Groupe de sections consécutives du support + ce qui a été dit à l'oral à ce moment-là."""
    sections: list[Section]
    fenetres: list[Fenetre] = field(default_factory=list)

    @property
    def titre(self) -> str:
        titres = list(dict.fromkeys(s.titre for s in self.sections))
        if not titres:  # cours sans support : parties découpées par tranches de temps
            return f"De {hms(self.debut or 0)} à {hms(self.fin or 0)}"
        return titres[0] if len(titres) == 1 else f"{titres[0]} → {titres[-1]}"

    @property
    def debut(self) -> float | None:
        return min((f.debut for f in self.fenetres), default=None)

    @property
    def fin(self) -> float | None:
        return max((f.fin for f in self.fenetres), default=None)

    @property
    def texte_support(self) -> str:
        return "\n\n".join(f"[{s.ref}] {s.titre}\n{s.texte}" for s in self.sections)

    @property
    def segments(self) -> list[dict]:
        segs = [s for f in sorted(self.fenetres, key=lambda f: f.debut) for s in f.segments]
        return segs


def fenetres(segments: list[dict], taille: float = FENETRE_S) -> list[Fenetre]:
    out, cur = [], []
    for s in segments:
        cur.append(s)
        if s["fin"] - cur[0]["debut"] >= taille:
            out.append(Fenetre(cur[0]["debut"], cur[-1]["fin"], cur))
            cur = []
    if cur:
        out.append(Fenetre(cur[0]["debut"], cur[-1]["fin"], cur))
    return out


def _tfidf(docs: list[list[str]], idf: dict[str, float]) -> list[dict[str, float]]:
    vecs = []
    for d in docs:
        c = Counter(d)
        v = {t: (1 + math.log(n)) * idf.get(t, 0.0) for t, n in c.items()}
        norme = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vecs.append({t: x / norme for t, x in v.items()})
    return vecs


def _cos(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(t, 0.0) for t, x in a.items())


def aligner(sections: list[Section], segments: list[dict]) -> list[Fenetre]:
    fen = fenetres(segments)
    if not sections or not fen:
        return fen
    docs_sec = [jetons(s.titre) * 2 + jetons(s.texte) for s in sections]
    n = len(docs_sec)
    df = Counter(t for d in docs_sec for t in set(d))
    idf = {t: math.log((n + 1) / (k + 0.5)) + 0.3 for t, k in df.items()}
    vs = _tfidf(docs_sec, idf)
    vf = _tfidf([jetons(f.texte) for f in fen], idf)
    sim = [[_cos(a, b) for b in vs] for a in vf]

    # Programmation dynamique (Viterbi)
    W, S = len(fen), n
    score = [[-1e9] * S for _ in range(W)]
    prec = [[0] * S for _ in range(W)]
    for j in range(S):
        score[0][j] = sim[0][j] - P_SAUT * j
    for i in range(1, W):
        ligne_prec = score[i - 1]
        for j in range(S):
            meilleur, arg = -1e9, j
            for k in range(S):
                if k == j:
                    c = 0.0
                elif k < j:
                    c = P_AVANCE + P_SAUT * (j - k - 1)
                else:
                    c = P_RETOUR
                v = ligne_prec[k] - c
                if v > meilleur:
                    meilleur, arg = v, k
            score[i][j] = meilleur + sim[i][j]
            prec[i][j] = arg
    j = max(range(S), key=lambda x: score[W - 1][x])
    for i in range(W - 1, -1, -1):
        fen[i].section = j
        fen[i].score = sim[i][j]
        j = prec[i][j]
    return fen


RETOUR_SUSPECT = 3      # sections en arrière…
SCORE_SUSPECT = 0.25    # …avec une ressemblance aussi faible : ce n'est plus le cours
SCORE_SUR = 0.3         # seules les fenêtres bien alignées font avancer « la slide la plus loin »
SUITE_MIN = 3           # un bavardage dure : il faut au moins 3 fenêtres suspectes rapprochées


def marquer_hors_cours(fen: list[Fenetre]) -> list[Fenetre]:
    """Repère les bavardages (avant/après le cours, pauses) : une suite de passages que l'alignement
    ne rattache qu'à des slides bien antérieures à celles déjà vues, avec une ressemblance faible.
    Un prof revient rarement 10 slides en arrière ; un bavardage ne ressemble à aucune slide et
    l'alignement le colle n'importe où. Une fenêtre isolée ne suffit pas (une explication orale
    peut ne ressembler à aucune slide). Ces passages ne vont pas dans les notes."""
    plus_loin = -1
    suspects: list[int] = []
    for i, f in enumerate(fen):
        if f.section < plus_loin - RETOUR_SUSPECT and f.score < SCORE_SUSPECT:
            suspects.append(i)
        elif f.score >= SCORE_SUR:
            plus_loin = max(plus_loin, f.section)
    # suites de suspects espacés d'au plus une fenêtre ; tout l'intervalle est marqué
    suites: list[list[int]] = []
    for i in suspects:
        if suites and i - suites[-1][-1] <= 2:
            suites[-1].append(i)
        else:
            suites.append([i])
    for s in suites:
        if len(s) >= SUITE_MIN:
            for f in fen[s[0]:s[-1] + 1]:
                f.hors_cours = True
    return [f for f in fen if f.hors_cours]


def regrouper(sections: list[Section], fen: list[Fenetre], budget: int) -> list[Partie]:
    """Regroupe les sections consécutives en parties qui tiennent dans le budget du LLM."""
    marquer_hors_cours(fen)
    par_section: dict[int, list[Fenetre]] = {}
    for f in fen:
        if not f.hors_cours:
            par_section.setdefault(f.section, []).append(f)

    parties: list[Partie] = []
    cur: Partie | None = None
    taille_cur = 0
    for idx, s in enumerate(sections):
        fs = par_section.get(idx, [])
        taille = len(s.texte) + sum(len(f.texte) for f in fs)
        nouveau_fichier = cur is not None and cur.sections[-1].source != s.source
        if cur is None or nouveau_fichier or taille_cur + taille > budget * 0.6:
            cur = Partie([])
            parties.append(cur)
            taille_cur = 0
        cur.sections.append(s)
        cur.fenetres.extend(fs)
        taille_cur += taille
    return parties


def parties_sans_support(segments: list[dict], duree_partie: float = 600.0) -> list[Partie]:
    """Sans support : découpage de la transcription par tranches de temps."""
    fen = fenetres(segments)
    parties: list[Partie] = []
    for f in fen:
        if not parties or f.fin - parties[-1].fenetres[0].debut > duree_partie:
            parties.append(Partie([]))
        parties[-1].fenetres.append(f)
    return parties

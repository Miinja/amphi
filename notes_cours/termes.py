"""Extraction des termes techniques d'un support, pour aider Whisper à les reconnaître."""
from __future__ import annotations

import re
from collections import Counter

from .supports import Section
from .texte import MOTS_OUTILS, sans_accents

# Mots français courants qu'on ne veut pas passer comme « termes techniques »
COURANTS = set("""
cours partie chapitre exemple exemples définition objectif objectifs introduction conclusion
page slide sommaire plan question questions réponse exercice exercices séance module notes
""".split())

PRONOMS = {"il", "elle", "on", "nous", "vous", "ils", "elles", "t", "je", "tu", "ce", "là", "ci", "moi", "toi", "le", "la", "les"}

TERME_RE = re.compile(
    r"\b(?:"
    r"[A-Z]{2,}[0-9A-Za-z\-]*"                       # acronymes : RGPD, TCP, SQL, IPv6, ISO27001
    r"|[A-Za-z]+[0-9]+[A-Za-z0-9\-]*"                # mots avec chiffres : SHA256, x509
    r"|[a-z]+[A-Z][A-Za-z]+"                         # camelCase : JavaScript, iPhone
    r"|[A-ZÀ-Ö][a-zà-öø-ÿ]+(?:[ \-][A-ZÀ-Ö][a-zà-öø-ÿ]+)+"  # Noms Propres Composés
    r"|[A-Za-zÀ-ÖØ-öø-ÿ]+(?:-[A-Za-zÀ-ÖØ-öø-ÿ]+)+"  # mots composés : clé-valeur
    r")\b"
)


def extraire_termes(sections: list[Section], max_termes: int = 40) -> list[str]:
    compte: Counter[str] = Counter()
    forme: dict[str, str] = {}

    def ajouter(t: str, poids: int):
        t = t.strip(" .,-:;()")
        if len(t) < 2 or len(t) > 40:
            return
        lettres = sum(c.isalpha() for c in t)
        if any(c.isdigit() for c in t) and (lettres < 2 or len(t) < 4 or len(re.findall(r"\d+", t)) > 1):
            return  # variables de maths : x0, r1, p2, r1q2...
        if "-" in t and t.split("-")[-1].lower() in PRONOMS:
            return  # « a-t-il », « rappelons-nous »
        cle = sans_accents(t.lower())
        if cle in MOTS_OUTILS or cle in COURANTS:
            return
        compte[cle] += poids
        forme.setdefault(cle, t)

    def adoucir(texte: str) -> str:
        # lignes entièrement en majuscules (titres « criés ») : pas des acronymes
        return "\n".join(l.lower() if l.isupper() and len(l.split()) >= 2 else l
                         for l in texte.splitlines())

    mots_titres: set[str] = set()
    for s in sections:
        titre, texte = adoucir(s.titre), adoucir(s.texte)
        for t in TERME_RE.findall(titre):
            ajouter(t, 3)
        for t in TERME_RE.findall(texte):
            ajouter(t, 1)
        # mots longs du titre : souvent des notions clés (« chiffrement », « normalisation »)
        for w in re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]{8,}", titre):
            ajouter(w.lower(), 2)
            mots_titres.add(w.lower())

    # noms propres isolés (Euclide, Bézout, Merise…) : majuscule en milieu de phrase, au moins 2 fois
    propres = Counter()
    for s in sections:
        for m in re.finditer(r"(?<=[a-zà-ÿ,;:] )([A-ZÀ-Ö][a-zà-öø-ÿ]{3,})\b", s.titre + "\n" + s.texte):
            propres[m.group(1)] += 1
    for w, n in propres.items():
        if n >= 2:
            ajouter(w, 2 + min(n, 4))

    # notions des titres qui reviennent dans le corps du support
    corps = Counter()
    for s in sections:
        for w in re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]{8,}", s.texte.lower()):
            if w in mots_titres:
                corps[w] += 1
    for w, n in corps.items():
        ajouter(w, min(n, 5))

    return [forme[c] for c, _ in compte.most_common(max_termes)]


def prompt_whisper(termes: list[str], nom_matiere: str, titres: list[str], langue: str = "fr",
                   max_car: int = 600) -> str:
    """initial_prompt : une phrase naturelle + vocabulaire (Whisper n'en lit qu'environ 220 jetons)."""
    if langue == "en":
        debut = f"{nom_matiere} lecture. Key terms: "
    else:
        debut = f"Cours de {nom_matiere}. Notions abordées : "
    sujets = ", ".join(dict.fromkeys(t for t in titres if t))[:200]
    texte = debut + (sujets + ". " if sujets else "")
    voc = []
    for t in termes:
        if len(texte) + len(", ".join(voc + [t])) > max_car:
            break
        voc.append(t)
    return (texte + ("Vocabulaire : " if langue != "en" else "Vocabulary: ") + ", ".join(voc) + ".").strip()

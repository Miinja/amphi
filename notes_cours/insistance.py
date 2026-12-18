"""Repérage de ce sur quoi le prof a insisté, directement dans la transcription horodatée.

Deux signaux, détectés sans LLM (donc horodatage exact, rien d'inventé) :
  - les formules d'insistance (« c'est important », « à retenir », « pour l'examen »…) ;
  - les répétitions rapprochées d'une même idée (même groupe de mots redit en peu de temps).
Le LLM sert seulement ensuite à reformuler chaque passage en une phrase.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .texte import jetons, sans_accents

FORMULES_FR = [
    r"c'?est (tres |vraiment |super |hyper )?(important|essentiel|fondamental|primordial|crucial|capital)\b",  # pas « c'est capitaliser »
    r"(tres|vraiment|super|hyper) important",
    r"\bimportant\b",
    r"a retenir", r"retenez( bien)?", r"il faut (bien )?retenir", r"(il )?faut (absolument|vraiment) (savoir|retenir|comprendre|connaitre)",
    r"notez(-le)?( bien)?", r"ecrivez(-le)?", r"soulignez", r"mettez[- ]le en (gras|rouge)",
    r"pour l'?(examen|exam|partiel|controle|eval|evaluation|interro)", r"(a|en|au|le jour de l'?) ?(examen|partiel|controle|interro)",
    r"(ca|cela|ce) (va |peut )?tomber", r"(ca|c'est) tombe (souvent|toujours|chaque annee)",
    r"je (le )?repete", r"je vous le redis", r"encore une fois", r"je (vais )?insiste",
    r"faites (bien )?attention", r"\battention\b", r"piege", r"erreur (classique|frequente|courante)",
    r"a savoir par coeur", r"par coeur", r"retenir par coeur",
    # « c'est la clé de… » oui, « clé de chiffrement » non
    r"le plus important", r"l'essentiel", r"c'est (la|une) cle\b", r"point cle", r"notion cle",
    r"n'oubliez (pas|jamais)", r"ne (jamais|surtout pas) oublier", r"surtout",
    r"je vous le demanderai", r"je pourrais vous (demander|poser)", r"question d'?examen",
]
FORMULES_EN = [
    r"(this|that|it) is (very |really |super )?(important|essential|crucial|key)", r"\bimportant\b",
    r"remember", r"keep in mind", r"don'?t forget", r"write (this|that|it) down", r"take note",
    r"for the (exam|test|quiz)", r"in the (exam|test)", r"i repeat", r"once again", r"pay attention",
    r"be careful", r"common mistake", r"by heart", r"the key (point|thing|idea)",
]
# Formules faibles : ne comptent que si elles sont accompagnées d'un autre signal
FAIBLES = {r"\bimportant\b", r"surtout", r"\battention\b", r"remember", r"\bimportant\b"}

FENETRE_REPETITION_S = 150.0
FUSION_S = 5.0          # deux passages plus proches que ça sont fusionnés…
DUREE_MAX_S = 60.0      # …tant que le passage fusionné ne dépasse pas une minute


@dataclass
class Insistance:
    debut: float
    fin: float
    raisons: list[str] = field(default_factory=list)
    extrait: str = ""        # contexte autour du passage (donné au LLM)
    force: int = 0
    cible: str = ""          # la ou les phrases où le prof insiste (affichées)
    t: float = -1.0          # moment exact de la première insistance
    resume: str = ""  # reformulation par le LLM


def _norm(s: str) -> str:
    return sans_accents(s.lower()).replace("’", "'")


def _contexte(segments: list[dict], i: int, avant: float = 6.0, apres: float = 15.0) -> tuple[float, float, str]:
    t0, t1 = segments[i]["debut"] - avant, segments[i]["fin"] + apres
    sel = [s for s in segments if s["fin"] >= t0 and s["debut"] <= t1]
    return sel[0]["debut"], sel[-1]["fin"], " ".join(s["texte"] for s in sel)


def sans_boucles(segments: list[dict]) -> list[dict]:
    """Retire les phrases que Whisper a transcrites plusieurs fois de suite (boucle de décodage) :
    ce ne sont pas des répétitions du prof."""
    out: list[dict] = []
    for s in segments:
        if out and _norm(s["texte"]).strip(" .,!?") == _norm(out[-1]["texte"]).strip(" .,!?"):
            continue
        out.append(s)
    return out


def detecter(segments: list[dict], langue: str = "fr") -> list[Insistance]:
    segments = sans_boucles(segments)
    formules = FORMULES_EN if langue == "en" else FORMULES_FR + FORMULES_EN[:3]
    regex = [(f, re.compile(f)) for f in formules]
    brut: list[tuple[int, str, int]] = []  # (index segment, raison, force)

    for i, s in enumerate(segments):
        t = _norm(s["texte"])
        trouvees = [f for f, r in regex if r.search(t)]
        if not trouvees:
            continue
        fortes = [f for f in trouvees if f not in FAIBLES]
        force = 2 * len(fortes) + (len(trouvees) - len(fortes))
        raison = "formule : « " + _extrait_formule(s["texte"], regex) + " »"
        brut.append((i, raison, force))

    # Répétitions : même trigramme de mots porteurs de sens redit dans un court intervalle
    vus: dict[tuple, list[int]] = {}
    for i, s in enumerate(segments):
        j = jetons(s["texte"])
        for k in range(len(j) - 2):
            g = tuple(j[k:k + 3])
            vus.setdefault(g, []).append(i)
    deja = set()
    for g, idx in vus.items():
        idx = sorted(set(idx))
        for a in range(len(idx)):
            groupe = [b for b in idx[a:] if segments[b]["debut"] - segments[idx[a]]["debut"] <= FENETRE_REPETITION_S]
            # au moins 2 segments différents, non contigus (sinon c'est juste une phrase longue)
            if len(groupe) >= 2 and groupe[-1] - groupe[0] >= 2 and groupe[0] not in deja:
                brut.append((groupe[0], f"répété {len(groupe)} fois en peu de temps", len(groupe)))
                deja.update(groupe)
                break

    # Garde les formules faibles seulement si un autre signal est proche
    brut.sort()
    out: list[Insistance] = []
    for i, raison, force in brut:
        d, f, txt = _contexte(segments, i)
        if out and d - out[-1].fin <= FUSION_S and f - out[-1].debut <= DUREE_MAX_S:
            o = out[-1]
            o.fin = max(o.fin, f)
            if raison not in o.raisons:
                o.raisons.append(raison)
            o.force += force
            o.extrait = _fusion_texte(segments, o.debut, o.fin)
            if segments[i]["texte"] not in o.cible:
                o.cible += " " + segments[i]["texte"]
        else:
            cible = " ".join(x["texte"] for x in segments[i:i + 2])
            out.append(Insistance(d, f, [raison], txt, force, cible=cible, t=segments[i]["debut"]))
    return [o for o in out if o.force >= 2]


def _extrait_formule(texte: str, regex) -> str:
    t = _norm(texte)
    for f, r in regex:
        m = r.search(t)
        if m and f not in FAIBLES:
            return texte[m.start():m.end()]
    for f, r in regex:
        m = r.search(t)
        if m:
            return texte[m.start():m.end()]
    return ""


def _fusion_texte(segments: list[dict], d: float, f: float) -> str:
    return " ".join(s["texte"] for s in segments if s["fin"] >= d and s["debut"] <= f)

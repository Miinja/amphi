"""Consignes données au LLM pour rédiger les notes, modifiables dans les Paramètres d'Amphi.

Seul le texte des consignes est modifiable : le format JSON demandé au modèle, lui, reste fixe
(sinon Amphi ne saurait plus lire ses réponses).
"""
from __future__ import annotations

DEFAUTS_FR: dict[str, str] = {
    "systeme": (
        "Tu es étudiant en licence et tu prends tes propres notes de cours, pour réviser plus tard. Tu écris en "
        "français, en style de notes : phrases courtes ou sans verbe, flèches (→), signes =, chiffres et "
        "abréviations courantes (ex., càd, vs). Tu notes directement l'idée, comme si tu l'expliquais à toi-même : "
        "jamais « le professeur explique que », « le cours aborde », « il est important de ». "
        "Garde le sens exact des relations (« moins… plus… », « avant », « sauf »). "
        "Règle absolue : tu n'utilises QUE ce qui est dans les textes fournis (support du prof et transcription "
        "de ce qu'il a dit). Aucune connaissance extérieure, aucun exemple inventé. "
        "La transcription est automatique et pleine d'erreurs : ignore les hésitations, corrige un mot mal reconnu "
        "quand le contexte ou le support le rend évident, et n'écris rien sur un passage que tu ne comprends pas. "
        "L'enregistrement contient aussi ce qui se dit autour du cours (bavardages, coordonnées, logistique, "
        "sujets sans rapport avec la matière) : ignore-le complètement."
    ),
    "resume_support": "l'essentiel des slides en 2 à 4 phrases courtes",
    "apports_oral": (
        "tes notes sur ce que le prof a dit EN PLUS des slides, dans l'ordre : 3 à 8 lignes, une idée complète par "
        "ligne, avec le pourquoi et les chiffres. Ne recopie pas les slides. Liste vide s'il n'y a rien"
    ),
    "apports_oral_sans_support": (
        "tes notes de cette partie, dans l'ordre : 4 à 10 lignes, une idée complète par ligne, avec le pourquoi, "
        "les étapes et les chiffres. Saute ce qui n'a pas de sens"
    ),
    "definitions": (
        "les termes techniques de la matière que le prof explique ici, avec une définition complète en une ligne "
        "(liste vide s'il n'y en a pas)"
    ),
    "exemples": (
        "les cas concrets racontés par le prof (une situation vécue, une entreprise, un projet) : ce qui "
        "s'est passé, en une phrase, avec les chiffres. Sans commentaire. Pas une règle du cours déjà notée "
        "(liste vide s'il n'y en a pas)"
    ),
    "questions": "1 ou 2 questions qui pourraient tomber à l'examen et dont la réponse est dans ces textes",
    "insistance": (
        "Écris la notion du cours à retenir ici, en une phrase courte et complète, avec tes mots : ne recopie pas la "
        "phrase du prof. Si ce n'est pas une notion du cours (bavardage, anecdote, phrase mal transcrite), renvoie "
        "une chaîne vide."
    ),
    "synthese": (
        "Écris l'essentiel de ce cours en 5 à 8 lignes, dans l'ordre : ce qu'il faut savoir si on ne relit que ça "
        "la veille de l'examen. Une seule idée par ligne, en une phrase simple de 25 mots au plus. Uniquement à partir de ces notes."
    ),
}

DEFAUTS_EN: dict[str, str] = {
    "systeme": (
        "You are a university student taking your own class notes, to study later. You write in English, in "
        "note-taking style: short sentences or fragments, arrows (→), = signs, numbers and common abbreviations "
        "(e.g., i.e., vs). Write the idea itself, as if explaining it to yourself: never “the teacher explains "
        "that”, “the class covers”, “it is important to”. Keep the exact meaning of relations (“the less… the "
        "more…”, “before”, “except”). The class may be in another language: your notes are always in English. "
        "Absolute rule: use ONLY what is in the texts provided (the teacher's slides and the transcript of what "
        "they said). No outside knowledge, no invented examples. "
        "The transcript is automatic and full of errors: ignore hesitations, fix a misheard word when the context "
        "or the slides make it obvious, and write nothing about a passage you don't understand. "
        "The recording also contains what is said around the class (chatter, contact details, logistics, topics "
        "unrelated to the subject): ignore it completely."
    ),
    "resume_support": "the gist of the slides in 2 to 4 short sentences",
    "apports_oral": (
        "your notes on what the teacher said ON TOP OF the slides, in order: 3 to 8 lines, one complete idea per "
        "line, with the why and the numbers. Don't copy the slides. Empty list if there is nothing"
    ),
    "apports_oral_sans_support": (
        "your notes for this part, in order: 4 to 10 lines, one complete idea per line, with the why, the steps "
        "and the numbers. Skip anything that makes no sense"
    ),
    "definitions": (
        "the technical terms of the subject that the teacher explains here, each with a complete one-line "
        "definition (empty list if there are none)"
    ),
    "exemples": (
        "concrete cases the teacher told (a real situation, a company, a project): what happened, in one "
        "sentence, with the numbers. No commentary. Not a rule of the class already noted "
        "(empty list if there are none)"
    ),
    "questions": "1 or 2 questions that could come up in the exam and whose answer is in these texts",
    "insistance": (
        "Write the class notion to remember here, in one short complete sentence, in your own words: don't copy "
        "the teacher's sentence. If it isn't a class notion (chatter, anecdote, garbled sentence), return an "
        "empty string."
    ),
    "synthese": (
        "Write the essentials of this class in 5 to 8 lines, in order: what you need to know if you only reread "
        "this the night before the exam. One idea per line, in one simple sentence of 25 words at most. Only from "
        "these notes."
    ),
}

# Libellés affichés dans les Paramètres
LIBELLES: dict[str, str] = {
    "systeme": "Style des notes et règles générales",
    "resume_support": "Résumé des slides de chaque partie",
    "apports_oral": "Notes de chaque partie (cours avec support)",
    "apports_oral_sans_support": "Notes de chaque partie (cours sans support)",
    "definitions": "Définitions",
    "exemples": "Exemples du prof",
    "questions": "Questions de révision",
    "insistance": "Points importants (quand le prof insiste)",
    "synthese": "L'essentiel du cours",
}

from .i18n import langue as _langue, langue_notes as _langue_notes  # noqa: E402


def defauts(langue: str | None = None) -> dict[str, str]:
    return DEFAUTS_EN if (langue or _langue()) == "en" else DEFAUTS_FR


# Consignes par défaut de la langue de l'application (affichées dans les Paramètres)
DEFAUTS: dict[str, str] = defauts()
_perso: dict[str, str] = {}


def appliquer(perso: dict | None):
    """Consignes personnalisées (reglages.yaml) ; une consigne vide reprend celle par défaut."""
    _perso.clear()
    for k, v in (perso or {}).items():
        if k in DEFAUTS_FR and isinstance(v, str) and v.strip() \
                and v.strip() not in (DEFAUTS_FR[k].strip(), DEFAUTS_EN[k].strip()):
            _perso[k] = v.strip()


def get(nom: str) -> str:
    """Consigne à utiliser : la personnalisée, sinon celle de la langue des notes."""
    return _perso.get(nom) or defauts(_langue_notes())[nom]


def systeme() -> str:
    fin = " Answer only with valid JSON." if _langue_notes() == "en" else " Réponds uniquement en JSON valide."
    return get("systeme").rstrip() + fin

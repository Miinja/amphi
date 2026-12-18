"""Consignes données au LLM pour rédiger les notes, modifiables dans les Paramètres d'Amphi.

Seul le texte des consignes est modifiable : le format JSON demandé au modèle, lui, reste fixe
(sinon Amphi ne saurait plus lire ses réponses).
"""
from __future__ import annotations

DEFAUTS: dict[str, str] = {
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

_actifs: dict[str, str] = dict(DEFAUTS)


def appliquer(perso: dict | None):
    """Consignes personnalisées (reglages.yaml) ; une consigne vide reprend celle par défaut."""
    _actifs.clear()
    _actifs.update(DEFAUTS)
    for k, v in (perso or {}).items():
        if k in DEFAUTS and isinstance(v, str) and v.strip():
            _actifs[k] = v.strip()


def get(nom: str) -> str:
    return _actifs[nom]


def systeme() -> str:
    return _actifs["systeme"].rstrip() + " Réponds uniquement en JSON valide."

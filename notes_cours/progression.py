"""Événements de progression : la fenêtre Amphi s'y abonne, la ligne de commande les ignore.

Étapes émises (dans l'ordre) :
  supports       {"fichiers": [...]}
  modele         {"nom": ...}                      chargement / téléchargement du modèle Whisper
  transcription  {"pct", "pos", "duree", "reste", "texte"}
  alignement     {"parties": n}
  insistances    {"n": n}
  llm            {"modele": ...}                   démarrage d'Ollama
  partie         {"i", "n", "titre"}
  insistance     {"i", "n"}
  synthese       {}
  notion         {"etat": off|envoi|ok|erreur, "url"?, "message"?}
  fini           {"notes": chemin, "notion": lien|None}
"""
from __future__ import annotations

from typing import Callable

_ecouteurs: list[Callable[[str, dict], None]] = []


def ecouter(f: Callable[[str, dict], None]):
    _ecouteurs.append(f)


def signal(etape: str, **donnees):
    for f in list(_ecouteurs):
        try:
            f(etape, donnees)
        except Exception:
            pass

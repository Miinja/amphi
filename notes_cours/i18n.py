"""Langue de l'interface et des notes : français ou anglais.

Le texte français sert de clé (comme gettext) : t("Écouter le cours") renvoie « Listen to the class »
en anglais. Un texte sans traduction reste en français plutôt que de disparaître.
La langue se choisit dans les Paramètres (reglages.yaml : langue) ; par défaut, celle de Windows.
"""
from __future__ import annotations

import ctypes
import locale

LANGUES = {"en": "English", "fr": "Français"}
# Langues parlées en cours (transcription) : code Whisper → nom affiché
LANGUES_COURS = {"fr": "Français", "en": "English", "es": "Español", "de": "Deutsch", "it": "Italiano",
                 "pt": "Português", "nl": "Nederlands", "pl": "Polski", "ar": "العربية", "zh": "中文"}
_langue: str | None = None


def _depuis_reglages() -> str | None:
    """Langue enregistrée (reglages.yaml, sinon config.local.yaml / config.yaml), lue sans charger Config."""
    from pathlib import Path
    import yaml
    racine = Path(__file__).resolve().parent.parent
    for nom in ("reglages.yaml", "config.local.yaml", "config.yaml"):
        try:
            v = (yaml.safe_load((racine / nom).read_text(encoding="utf-8")) or {}).get("langue")
        except Exception:
            v = None
        if v:
            return str(v)
    return None


def langue_systeme() -> str:
    try:
        code = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
    except Exception:
        code = (locale.getlocale()[0] or "")
    return "fr" if code.lower().startswith("fr") else "en"


def choisir(langue: str | None):
    global _langue
    _langue = langue if langue in LANGUES else langue_systeme()


def langue() -> str:
    if _langue is None:
        choisir(_depuis_reglages())
    return _langue


_langue_notes: str | None = None


def notes(langue_notes: str | None):
    """Langue dans laquelle les notes de la séance en cours sont écrites."""
    global _langue_notes
    _langue_notes = langue_notes if langue_notes in LANGUES else None


def langue_notes() -> str:
    return _langue_notes or langue()


def tn(texte: str, *args, **kw) -> str:
    """Comme t(), mais dans la langue des notes."""
    if langue_notes() != "fr":
        from .traductions import EN
        texte = EN.get(texte, texte)
    return texte.format(*args, **kw) if (args or kw) else texte


def t(texte: str, *args, **kw) -> str:
    """Traduit un texte de l'interface ; {0}, {nom}… sont remplis après la traduction."""
    if langue() != "fr":
        from .traductions import EN
        texte = EN.get(texte, texte)
    return texte.format(*args, **kw) if (args or kw) else texte


def tl(textes: list[str]) -> list[str]:
    return [t(x) for x in textes]

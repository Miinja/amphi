"""Chargement de la configuration (config.yaml)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

RACINE_OUTIL = Path(__file__).resolve().parent.parent
# Choix faits dans les Paramètres d'Amphi (modèles, options, consignes) : hors du dépôt Git
REGLAGES = "reglages.yaml"


@dataclass
class Matiere:
    cle: str
    nom: str
    dossiers: list[Path] = field(default_factory=list)  # dossiers existants où chercher les supports
    langue: str = "fr"
    codes: list[str] = field(default_factory=list)  # codes UE du planning NetYParéo (ex. USSI7B)

    vocabulaire: list[str] = field(default_factory=list)  # termes du cours, pour corriger la transcription


def fusionner(a: dict, b: dict) -> dict:
    """Fusion récursive : les valeurs de b (config.local.yaml) l'emportent."""
    out = dict(a)
    for k, v in (b or {}).items():
        out[k] = fusionner(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


class Config:
    def __init__(self, chemin: Path | None = None, avec_reglages: bool = True):
        self.chemin = Path(chemin) if chemin else RACINE_OUTIL / "config.yaml"
        with open(self.chemin, encoding="utf-8") as f:
            self.brut = yaml.safe_load(f) or {}
        base = self.chemin.parent
        # Réglages personnels (lien du planning…) : hors du dépôt Git
        local = base / "config.local.yaml"
        if local.exists():
            with open(local, encoding="utf-8") as f:
                self.brut = fusionner(self.brut, yaml.safe_load(f) or {})
        self.brut_base = self.brut  # sans les Paramètres : pour n'enregistrer que ce qui en diffère
        self.chemin_reglages = base / REGLAGES
        self.reglages: dict = {}
        if avec_reglages and self.chemin_reglages.exists():
            with open(self.chemin_reglages, encoding="utf-8") as f:
                self.reglages = yaml.safe_load(f) or {}
            self.brut = fusionner(self.brut, self.reglages)
            if "matieres" in self.reglages:  # liste éditée dans les Paramètres : elle remplace l'ancienne
                self.brut["matieres"] = self.reglages["matieres"] or {}
        from . import prompts
        if avec_reglages:
            prompts.appliquer(self.brut.get("prompts"))

        def resoudre(p: str) -> Path:
            q = Path(p).expanduser()
            return (q if q.is_absolute() else base / q).resolve()

        racines = self.brut.get("racines") or []
        if self.brut.get("teams_root"):  # ancien format
            racines = [self.brut["teams_root"], *racines]
        self.racines = [resoudre(r) for r in racines if r and not str(r).startswith("[")]
        self.racines_existantes = [r for r in self.racines if r.exists()]

        self.output_root = resoudre(self.brut.get("output_root", "cours"))

        self.langue_cours = str(self.brut.get("langue_cours") or "fr")  # langue parlée par défaut
        self.matieres: dict[str, Matiere] = {}
        for cle, m in (self.brut.get("matieres") or {}).items():
            m = m or {}
            noms = m.get("dossiers") or ([m["dossier"]] if m.get("dossier") else [])
            trouves: list[Path] = []
            for d in noms:
                p = Path(d).expanduser()
                cands = [p] if p.is_absolute() else [r / p for r in self.racines_existantes]
                for c in cands:
                    c = c.resolve()
                    if c.is_dir() and c not in trouves:
                        trouves.append(c)
            codes = m.get("codes") or []
            self.matieres[cle] = Matiere(cle, m.get("nom", cle), trouves, m.get("langue") or self.langue_cours,
                                         [codes] if isinstance(codes, str) else list(codes),
                                         [str(v) for v in m.get("vocabulaire") or []])
        self.planning_url = (self.brut.get("planning") or {}).get("ical_url") or None

        self.supports = {"extensions": [".pdf", ".pptx", ".docx"], "jours_avant": 7,
                         "jours_apres": 3, "max_auto": 2, **(self.brut.get("supports") or {})}
        self.whisper = {"moteur": "whisper", "nombres_en_chiffres": True, "parakeet_repli": True, "modele": "large-v3", "device": "cpu", "compute_type": "int8", "beam_size": 5,
                        "max_termes": 40, "direct": True, "modele_direct": "large-v3-turbo",
                        **(self.brut.get("whisper") or {})}
        self.ollama = {"url": "http://127.0.0.1:11434", "modele": "qwen2.5:7b-instruct-q4_K_M",
                       "num_ctx": 8192, "temperature": 0.2, "budget_caracteres": 9000,
                       "timeout_s": 600, **(self.brut.get("ollama") or {})}

    def enregistrer_reglages(self, reglages: dict):
        """Écrit les choix des Paramètres (reglages.yaml) ; ils l'emportent sur config.yaml."""
        self.chemin_reglages.write_text(
            "# Réglages choisis dans Amphi (Paramètres). Supprimer ce fichier = revenir à config.yaml.\n"
            + yaml.safe_dump(reglages, allow_unicode=True, sort_keys=False, width=100), encoding="utf-8")

    def matiere_du_cours(self, titre: str) -> Matiere | None:
        """Matière correspondant à un intitulé du planning (« USSI7B Systèmes d'information… »)."""
        code = titre.split()[0].upper() if titre else ""
        for m in self.matieres.values():
            if code and code in (c.upper() for c in m.codes):
                return m
        # autres emplois du temps : le code est ailleurs dans l'intitulé (« CM - INF101 - Réseaux »)
        for m in self.matieres.values():
            if any(re.search(rf"(?<!\w){re.escape(c)}(?!\w)", titre or "", re.I) for c in m.codes):
                return m
        return None

    def matiere(self, cle: str) -> Matiere:
        if cle in self.matieres:
            return self.matieres[cle]
        for m in self.matieres.values():
            if m.nom.lower() == cle.lower():
                return m
        dispo = ", ".join(self.matieres) or "(aucune)"
        raise SystemExit(f"Matière inconnue : {cle!r}. Matières configurées : {dispo}")

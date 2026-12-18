"""Veille des supports : avant, pendant et après un cours.

- avant / pendant l'enregistrement : quel support du prof est déjà là pour le cours du jour ;
- après les notes : un support arrivé APRÈS la rédaction des notes d'une séance récente
  (le prof dépose souvent son PDF le soir) → proposer de refaire les notes avec.
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path

from . import seance, supports
from .config import Config, Matiere


@dataclass
class Alerte:
    dossier: Path
    meta: dict
    fichiers: list[Path] = field(default_factory=list)

    @property
    def cle(self) -> str:
        return f"{self.dossier.parent.name}/{self.dossier.name}"


def supports_du_jour(conf: Config, m: Matiere, date: dt.date | None = None) -> list[Path]:
    """Supports probables du cours (sélection évidente, sinon les candidats pas encore utilisés)."""
    date = date or dt.date.today()
    if not m.dossiers:
        return []
    cands, evidents = seance.candidats_supports(conf, m, date)
    if evidents:
        return [c.chemin for c in evidents]
    # déposé le jour même : c'est le bon, même s'il a déjà servi (2e enregistrement du même cours)
    du_jour = [c.chemin for c in cands if c.modifie.date() == date]
    return du_jour or [c.chemin for c in cands if not c.deja_utilise][:3]


def _arrive_apres(p: Path, quand: dt.datetime) -> bool:
    st = p.stat()
    # modifié (date Teams) ou apparu sur ce PC (date de synchro OneDrive) après la rédaction des notes
    return max(st.st_mtime, st.st_ctime) > quand.timestamp()


def _fichier_ignores(conf: Config) -> Path:
    return conf.output_root / "veille.json"


def ignores(conf: Config) -> set[str]:
    f = _fichier_ignores(conf)
    return set(json.loads(f.read_text(encoding="utf-8")).get("ignores", [])) if f.exists() else set()


def ignorer(conf: Config, alerte: Alerte):
    deja = ignores(conf) | {f"{alerte.cle}|{p.name}" for p in alerte.fichiers}
    _fichier_ignores(conf).write_text(json.dumps({"ignores": sorted(deja)}, ensure_ascii=False, indent=1),
                                      encoding="utf-8")


def nouveaux_supports(conf: Config) -> list[Alerte]:
    """Séances récentes pour lesquelles un support est arrivé après la rédaction des notes."""
    alertes = []
    limite = dt.date.today() - dt.timedelta(days=int(conf.supports["jours_apres"]))
    ign = ignores(conf)
    for meta_f in conf.output_root.glob("*/*/seance.json"):
        d = meta_f.parent
        try:
            meta = json.loads(meta_f.read_text(encoding="utf-8"))
            date = dt.date.fromisoformat(meta["date"])
            genere = dt.datetime.fromisoformat(meta["genere"])
            m = conf.matieres[meta["matiere"]]
        except Exception:
            continue  # séance en cours de traitement, ou matière retirée de la config
        if date < limite or not (d / "notes.md").exists():
            continue
        utilises = {s.get("sha1") for s in meta.get("supports", [])}
        cands, _ = seance.candidats_supports(conf, m, date, d)
        nouveaux = []
        for c in cands:
            try:
                if (c.deja_utilise or f"{d.parent.name}/{d.name}|{c.chemin.name}" in ign
                        or not _arrive_apres(c.chemin, genere) or supports.empreinte(c.chemin) in utilises):
                    continue
            except OSError:
                continue
            nouveaux.append(c.chemin)
        if nouveaux:
            alertes.append(Alerte(d, meta, nouveaux))
    return sorted(alertes, key=lambda a: a.meta["date"], reverse=True)


def supports_pour_refaire(alerte: Alerte) -> list[str]:
    """Supports actuels de la séance (copies locales) + les nouveaux."""
    actuels = [str(alerte.dossier / "supports" / s["nom"]) for s in alerte.meta.get("supports", [])
               if (alerte.dossier / "supports" / s["nom"]).exists()]
    return actuels + [str(p) for p in alerte.fichiers]

"""Rangement automatique des fichiers de cours posés en vrac dans le dossier scolaire.

Seuls les fichiers posés directement à la racine des dossiers surveillés sont concernés : les
sous-dossiers (ADMINISTRATIF, DEVOIRS, BTS SIO…) ne sont jamais touchés.
Un fichier n'est déplacé que si sa matière est sûre :
  1. un code UE (USSI7B…) figure dans son nom ;
  2. sinon un code UE figure dans son contenu (une seule matière possible) ;
  3. sinon il a été téléchargé/modifié pendant un cours du planning NetYParéo.
Seuls les fichiers apparus depuis l'activation du rangement sont concernés (« ranger --tout » pour
les plus anciens). Chaque déplacement est noté dans rangement.json et peut être annulé
(« ranger --annuler »).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from .config import Config, Matiere

EXTENSIONS = {".pdf", ".pptx", ".docx", ".doc", ".ppt", ".odt", ".odp", ".xlsx", ".md", ".txt", ".zip"}
AGE_MIN_S = 120  # fichier encore en cours de téléchargement ?


@dataclass
class Decision:
    fichier: Path
    matiere: Matiere | None
    raison: str
    destination: Path | None = None


def dossiers_surveilles(conf: Config) -> list[Path]:
    noms = (conf.brut.get("rangement") or {}).get("surveiller") or ["..", "../..", "../../.."]
    base = conf.chemin.parent
    out = []
    for n in noms:
        p = Path(n).expanduser()
        p = (p if p.is_absolute() else base / p).resolve()
        if p.is_dir() and p not in out:
            out.append(p)
    return out


def dossier_cours(conf: Config) -> Path:
    n = (conf.brut.get("rangement") or {}).get("destination") or ".."
    p = Path(n).expanduser()
    return (p if p.is_absolute() else conf.chemin.parent / p).resolve()


def destination(conf: Config, m: Matiere) -> Path:
    """Dossier local de la matière dans COURS (existant de préférence, sinon créé)."""
    racine = dossier_cours(conf)
    for d in m.dossiers:
        if (d / ".git").exists():  # projet de code (ex. Prog) : on n'y met pas de PDF
            continue
        try:
            d.relative_to(racine)
            return d
        except ValueError:
            continue
    noms = (conf.brut.get("matieres") or {}).get(m.cle, {}).get("dossiers") or [m.codes[0] if m.codes else m.cle]
    for n in noms:
        if not (racine / n / ".git").exists():
            return racine / n
    return racine / (m.codes[0] if m.codes else m.cle)


def _codes(conf: Config, texte: str) -> set[str]:
    """Codes des matières configurées présents dans le texte (« USSI7B » ou « USSI 7B »)."""
    colle = lambda c: r"(?<!\w)" + r"\s?".join(re.escape(x) for x in c if not x.isspace()) + r"(?!\w)"
    return {c for m in conf.matieres.values() for c in m.codes if re.search(colle(c), texte or "", re.I)}


def _matiere_par_codes(conf: Config, codes: set[str]) -> set[str]:
    trouvees = set()
    for c in codes:
        m = conf.matiere_du_cours(c)
        if m:
            trouvees.add(m.cle)
    return trouvees


def _contenu(p: Path) -> str:
    try:
        if p.suffix.lower() in (".md", ".txt"):
            return p.read_text(encoding="utf-8", errors="ignore")[:20000]
        if p.suffix.lower() in (".pdf", ".pptx", ".docx"):
            from .supports import extraire
            return "\n".join(s.titre + "\n" + s.texte for s in extraire(p)[:6])
    except Exception:
        pass
    return ""


def analyser(conf: Config, cours_planning=None, depuis: float = 0.0) -> list[Decision]:
    sorties = {conf.output_root.resolve(), conf.chemin.parent.resolve()}
    decisions = []
    maintenant = time.time()
    for dossier in dossiers_surveilles(conf):
        if dossier in sorties:
            continue
        for p in sorted(dossier.iterdir()):
            if not p.is_file() or p.suffix.lower() not in EXTENSIONS or p.name.startswith(("~$", ".")):
                continue
            st = p.stat()
            if maintenant - st.st_mtime < AGE_MIN_S:
                continue
            if max(st.st_mtime, st.st_ctime) < depuis:  # déjà là avant l'activation du rangement
                continue
            # 1. code UE dans le nom
            ms = _matiere_par_codes(conf, _codes(conf, p.stem))
            if len(ms) == 1:
                decisions.append(Decision(p, conf.matieres[ms.pop()], "code UE dans le nom"))
                continue
            # 2. code UE dans le contenu
            ms = _matiere_par_codes(conf, _codes(conf, _contenu(p)))
            if len(ms) == 1:
                decisions.append(Decision(p, conf.matieres[ms.pop()], "code UE dans le contenu"))
                continue
            # 3. déposé pendant un cours
            if cours_planning:
                t = dt.datetime.fromtimestamp(p.stat().st_mtime)
                pendant = [c for c in cours_planning
                           if c.debut - dt.timedelta(minutes=10) <= t <= c.fin + dt.timedelta(minutes=20)]
                ms = {m.cle for c in pendant if (m := conf.matiere_du_cours(c.titre))}
                if len(ms) == 1:
                    c = pendant[0]
                    decisions.append(Decision(p, conf.matieres[ms.pop()],
                                              f"téléchargé pendant le cours du {c.debut:%d/%m %H:%M}"))
                    continue
            decisions.append(Decision(p, None, "matière incertaine : laissé en place"))
    for d in decisions:
        if d.matiere:
            d.destination = destination(conf, d.matiere) / d.fichier.name
    return decisions


def _journal(conf: Config) -> Path:
    return conf.output_root / "rangement.json"


def _lire_journal(conf: Config) -> dict:
    j = _journal(conf)
    if j.exists():
        data = json.loads(j.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    return {"depuis": time.time(), "lots": []}


def _ecrire_journal(conf: Config, data: dict):
    _journal(conf).parent.mkdir(parents=True, exist_ok=True)
    _journal(conf).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def ranger(conf: Config, appliquer: bool = True, avec_planning: bool = True, tout: bool = False) -> list[Decision]:
    cours = None
    if avec_planning and conf.planning_url:
        try:
            from . import planning
            cours = planning.charger(conf.planning_url)
        except Exception:
            cours = None
    data = _lire_journal(conf)
    if not _journal(conf).exists() and appliquer:
        _ecrire_journal(conf, data)  # première activation : on note la date
    decisions = analyser(conf, cours, 0.0 if tout else data["depuis"])
    if not appliquer:
        return decisions
    lot = []
    for d in decisions:
        if not d.destination:
            continue
        cible = d.destination
        k = 2
        while cible.exists():  # ne jamais écraser
            cible = d.destination.with_name(f"{d.destination.stem} ({k}){d.destination.suffix}")
            k += 1
        cible.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(d.fichier), str(cible))
        d.destination = cible
        lot.append({"de": str(d.fichier), "vers": str(cible), "matiere": d.matiere.cle, "raison": d.raison})
    if lot:
        data["lots"].append({"date": dt.datetime.now().isoformat(timespec="seconds"), "deplacements": lot})
        _ecrire_journal(conf, data)
    return decisions


def annuler_dernier(conf: Config) -> list[tuple[str, str]]:
    if not _journal(conf).exists():
        return []
    data = _lire_journal(conf)
    if not data["lots"]:
        return []
    lot = data["lots"].pop()
    faits = []
    for x in reversed(lot["deplacements"]):
        src, dst = Path(x["vers"]), Path(x["de"])
        if src.exists() and not dst.exists():
            shutil.move(str(src), str(dst))
            faits.append((src.name, str(dst.parent)))
    _ecrire_journal(conf, data)
    return faits

"""Index par matière et index global."""
from __future__ import annotations

import json
from pathlib import Path

from .config import Config
from .texte import hms


def _seances(dossier: Path) -> list[dict]:
    out = []
    for meta in sorted(dossier.glob("*/seance.json"), reverse=True):
        try:
            d = json.loads(meta.read_text(encoding="utf-8"))
        except Exception:
            continue
        d["_dossier"] = meta.parent.name
        d["_notes"] = (meta.parent / "notes.md").exists()
        out.append(d)
    return out


def regenerer_index(conf: Config):
    racine = conf.output_root
    racine.mkdir(parents=True, exist_ok=True)
    G = ["# Index des cours", ""]
    for m in conf.matieres.values():
        dossier = racine / m.cle
        seances = _seances(dossier) if dossier.exists() else []
        if not seances:
            continue
        L = [f"# {m.nom}", "", "| Date | Durée | Supports | Points importants | Notes |", "|---|---|---|---|---|"]
        for s in seances:
            sup = ", ".join(x["nom"] for x in s.get("supports", [])) or "⏳ aucun"
            lien = f"[notes]({s['_dossier']}/notes.md)" if s["_notes"] else "_à générer_"
            L.append(f"| {s.get('date_fr', s['_dossier'])} | {hms(s.get('duree', 0))} | {sup} | "
                     f"{s.get('nb_insistances', '—')} | {lien} |")
        L.append("")
        (dossier / "index.md").write_text("\n".join(L), encoding="utf-8")

        G += [f"## [{m.nom}]({m.cle}/index.md)", ""]
        for s in seances[:5]:
            lien = f"({m.cle}/{s['_dossier']}/notes.md)" if s["_notes"] else f"({m.cle}/index.md)"
            manque = "" if s.get("supports") else " — ⏳ sans support"
            G.append(f"- [{s.get('date_fr', s['_dossier'])}]{lien}{manque}")
        if len(seances) > 5:
            G.append(f"- … {len(seances) - 5} séance(s) plus ancienne(s) dans l'[index]({m.cle}/index.md)")
        G.append("")
    if len(G) == 2:
        G.append("_Aucune séance pour l'instant._")
    (racine / "index.md").write_text("\n".join(G), encoding="utf-8")

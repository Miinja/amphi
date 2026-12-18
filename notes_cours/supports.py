"""Recherche des supports de cours dans le dossier Teams et extraction de leur texte."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from .texte import nettoyer


# ---------------------------------------------------------------------------
# Recherche
# ---------------------------------------------------------------------------

@dataclass
class Candidat:
    chemin: Path
    modifie: dt.datetime
    taille: int
    deja_utilise: bool = False  # déjà utilisé (inchangé) pour une autre séance

    def libelle(self, racine: Path | None) -> str:
        try:
            rel = self.chemin.relative_to(racine) if racine else self.chemin
        except ValueError:
            rel = self.chemin
        flag = "  (déjà utilisé pour une autre séance)" if self.deja_utilise else ""
        return f"{rel}  —  modifié le {self.modifie:%d/%m/%Y %H:%M}{flag}"


def empreinte(chemin: Path) -> str:
    h = hashlib.sha1()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def supports_deja_utilises(dossier_matiere_sortie: Path, sauf: Path | None = None) -> set[str]:
    """Empreintes des supports déjà utilisés dans les autres séances de la matière."""
    vus: set[str] = set()
    if not dossier_matiere_sortie.exists():
        return vus
    for meta in dossier_matiere_sortie.glob("*/seance.json"):
        if sauf and meta.parent.resolve() == sauf.resolve():
            continue
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except Exception:
            continue
        for s in data.get("supports", []):
            if s.get("sha1"):
                vus.add(s["sha1"])
    return vus


def chercher_candidats(dossier: Path, date: dt.date, extensions: list[str],
                       jours_avant: int, jours_apres: int,
                       deja: set[str] | None = None) -> list[Candidat]:
    if not dossier or not dossier.exists():
        return []
    debut = dt.datetime.combine(date - dt.timedelta(days=jours_avant), dt.time.min)
    fin = dt.datetime.combine(date + dt.timedelta(days=jours_apres), dt.time.max)
    exts = {e.lower() for e in extensions}
    res = []
    for p in dossier.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in exts:
            continue
        if p.name.startswith(("~$", ".")):  # fichiers temporaires Office / cachés
            continue
        st = p.stat()
        # Date de modification uniquement : OneDrive conserve celle de Teams/SharePoint, alors que
        # la date de création locale est celle de la synchronisation (tous les fichiers « neufs »).
        t = dt.datetime.fromtimestamp(st.st_mtime)
        if debut <= t <= fin:
            res.append(Candidat(p, t, st.st_size))
    if deja:
        for c in res:
            try:
                c.deja_utilise = empreinte(c.chemin) in deja
            except OSError:
                pass
    # nouveaux d'abord, puis les plus proches de la date du cours
    cible = dt.datetime.combine(date, dt.time(12))
    res.sort(key=lambda c: (c.deja_utilise, abs((c.modifie - cible).total_seconds())))
    return res


def selection_evidente(cands: list[Candidat], date: dt.date, max_auto: int) -> list[Candidat] | None:
    """Renvoie la sélection si elle est évidente, sinon None (il faudra demander)."""
    nouveaux = [c for c in cands if not c.deja_utilise]
    if not nouveaux:
        return None
    if len(nouveaux) == 1:
        return nouveaux
    # Plusieurs fichiers : évident seulement s'ils ont tous été déposés le jour du cours
    # (ou la veille) et qu'ils ne sont pas trop nombreux.
    proches = [c for c in nouveaux if abs((c.modifie.date() - date).days) <= 1]
    if len(proches) == len(nouveaux) and len(nouveaux) <= max_auto:
        return nouveaux
    return None


def demander_choix(cands: list[Candidat], racine: Path | None) -> list[Candidat]:
    print("\nSupports candidats :")
    for i, c in enumerate(cands, 1):
        print(f"  {i:2d}. {c.libelle(racine)}")
    print("   0. Aucun support")
    while True:
        try:
            rep = input("Numéros des supports à utiliser (ex. 1,3) : ").strip()
        except EOFError:
            print("\nPas de réponse : aucun support retenu.")
            return []
        if rep == "0":
            return []
        if not rep:
            continue
        try:
            idx = sorted({int(x) for x in rep.replace(" ", ",").split(",") if x})
            if all(1 <= i <= len(cands) for i in idx):
                return [cands[i - 1] for i in idx]
        except ValueError:
            pass
        print("Réponse invalide.")


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

@dataclass
class Section:
    """Une slide, une page ou une partie de document."""
    source: str       # nom du fichier
    numero: int       # n° de slide / page / partie
    titre: str
    texte: str

    @property
    def ref(self) -> str:
        return f"{self.source} #{self.numero}"

    def to_dict(self):
        return asdict(self)


def _premiere_ligne(texte: str) -> str:
    for l in texte.splitlines():
        l = l.strip()
        if len(l) >= 3:
            return l[:120]
    return ""


def extraire_pdf(chemin: Path) -> list[Section]:
    import pymupdf

    out = []
    with pymupdf.open(chemin) as doc:
        for i, page in enumerate(doc, 1):
            texte = nettoyer(page.get_text("text"))
            titre = ""
            # titre = plus gros texte de la page (souvent le titre de la slide)
            try:
                spans = []
                for b in page.get_text("dict")["blocks"]:
                    for l in b.get("lines", []):
                        for s in l.get("spans", []):
                            if s["text"].strip():
                                spans.append((s["size"], s["text"].strip()))
                if spans:
                    taille_max = max(s for s, _ in spans)
                    if taille_max >= 1.15 * sorted(s for s, _ in spans)[len(spans) // 2]:
                        titre = " ".join(t for s, t in spans if s >= taille_max - 0.5)[:120]
            except Exception:
                pass
            if sum(c.isalpha() for c in titre) < 3:  # numéro de page pris pour un titre
                titre = ""
            titre = titre or _premiere_ligne(texte) or f"Page {i}"
            out.append(Section(chemin.name, i, titre, texte))
    return out


def extraire_pptx(chemin: Path) -> list[Section]:
    from pptx import Presentation

    prs = Presentation(chemin)
    out = []
    for i, slide in enumerate(prs.slides, 1):
        titre = ""
        lignes = []
        try:
            if slide.shapes.title is not None and slide.shapes.title.has_text_frame:
                titre = slide.shapes.title.text_frame.text.strip()
        except Exception:
            pass

        def parcourir(shapes):
            for sh in shapes:
                if sh.shape_type == 6 and hasattr(sh, "shapes"):  # groupe
                    parcourir(sh.shapes)
                    continue
                if getattr(sh, "has_text_frame", False) and sh.has_text_frame:
                    t = sh.text_frame.text.strip()
                    if t and t != titre:
                        lignes.append(t)
                if getattr(sh, "has_table", False) and sh.has_table:
                    for row in sh.table.rows:
                        cells = [c.text.strip() for c in row.cells]
                        if any(cells):
                            lignes.append(" | ".join(cells))

        parcourir(slide.shapes)
        try:
            if slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    lignes.append(f"[Notes du présentateur] {notes}")
        except Exception:
            pass
        texte = nettoyer("\n".join(lignes))
        titre = titre or _premiere_ligne(texte) or f"Slide {i}"
        out.append(Section(chemin.name, i, titre, texte))
    return out


def extraire_docx(chemin: Path, taille_bloc: int = 2500) -> list[Section]:
    import docx

    d = docx.Document(chemin)
    out: list[Section] = []
    titre, buf = "", []

    def vider():
        texte = nettoyer("\n".join(buf))
        if texte or titre:
            out.append(Section(chemin.name, len(out) + 1, titre or _premiere_ligne(texte) or f"Partie {len(out) + 1}", texte))

    for p in d.paragraphs:
        t = p.text.strip()
        style = (p.style.name or "").lower() if p.style is not None else ""
        if t and (style.startswith("heading") or style.startswith("titre") or style == "title"):
            if buf or titre:
                vider()
            titre, buf = t[:120], []
            continue
        if t:
            buf.append(t)
            if sum(len(x) for x in buf) > taille_bloc:  # document sans titres : découpage par taille
                vider()
                titre, buf = "", []
    for table in d.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                buf.append(" | ".join(cells))
    vider()
    return out


def extraire(chemin: Path) -> list[Section]:
    ext = chemin.suffix.lower()
    if ext == ".pdf":
        return extraire_pdf(chemin)
    if ext == ".pptx":
        return extraire_pptx(chemin)
    if ext == ".docx":
        return extraire_docx(chemin)
    raise ValueError(f"Format non géré : {chemin.name}")

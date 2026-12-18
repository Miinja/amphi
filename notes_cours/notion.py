"""Envoi des notes dans Notion : une base « Amphi » avec une fiche par séance.

Réglages (config.local.yaml, jamais partagé) :
    notion:
      token: "ntn_…"                       # clé de l'intégration (notion.so/my-integrations)
      page: "https://www.notion.so/…"      # page Notion partagée avec l'intégration

À la première séance, Amphi crée dans cette page une base de données « Notes de cours »
(colonnes Matière, Date, Horaire, Salle, Points importants, Supports). L'identifiant de la
base est retenu dans cours/notion.json. Une séance régénérée met à jour sa fiche existante.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import requests

from .config import Config
from .progression import signal
from .texte import hms

API = "https://api.notion.com/v1"
VERSION = "2022-06-28"
MAX_TEXTE = 1900          # limite Notion : 2000 caractères par morceau de texte
MAX_BLOCS = 100           # limite Notion : 100 blocs par envoi
TITRE_BASE = "Notes de cours"


class ErreurNotion(Exception):
    pass


# ---------------------------------------------------------------------------
# Client minimal
# ---------------------------------------------------------------------------

class Notion:
    def __init__(self, token: str):
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}", "Notion-Version": VERSION,
                               "Content-Type": "application/json", "User-Agent": "amphi"})

    def appel(self, methode: str, chemin: str, corps: dict | None = None, essais: int = 5) -> dict:
        for k in range(essais):
            try:
                r = self.s.request(methode, API + chemin, json=corps, timeout=60)
            except requests.RequestException as e:
                if k == essais - 1:
                    raise ErreurNotion(f"Notion injoignable : {e}") from e
                time.sleep(2 + 2 * k)
                continue
            if r.status_code == 429 or r.status_code >= 500:  # trop de requêtes / panne passagère
                time.sleep(float(r.headers.get("Retry-After", 1 + k)))
                continue
            time.sleep(0.34)  # ~3 requêtes/s, la limite de Notion
            if r.ok:
                return r.json()
            try:
                info = r.json()
            except ValueError:
                info = {"message": r.text[:300]}
            raise ErreurNotion(f"{r.status_code} {info.get('code', '')} : {info.get('message', '')}",
                               ) from None
        raise ErreurNotion("Notion ne répond pas (trop de tentatives).")

    def enfants(self, bloc_id: str) -> list[dict]:
        out, curseur = [], None
        while True:
            q = f"/blocks/{bloc_id}/children?page_size=100" + (f"&start_cursor={curseur}" if curseur else "")
            r = self.appel("GET", q)
            out += r.get("results", [])
            if not r.get("has_more"):
                return out
            curseur = r.get("next_cursor")

    def ajouter(self, bloc_id: str, blocs: list[dict]):
        for i in range(0, len(blocs), MAX_BLOCS):
            self.appel("PATCH", f"/blocks/{bloc_id}/children", {"children": blocs[i:i + MAX_BLOCS]})


def id_notion(lien: str) -> str:
    """Identifiant à partir d'un lien Notion (…/Ma-page-0123456789abcdef0123456789abcdef?…) ou d'un id."""
    s = (lien or "").split("?")[0].split("#")[0].rstrip("/")
    m = re.findall(r"[0-9a-fA-F]{32}", s.replace("-", ""))
    if not m:
        raise ErreurNotion(f"Lien de page Notion non reconnu : {lien!r}")
    h = m[-1].lower()
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"


# ---------------------------------------------------------------------------
# Markdown (tel que produit par generation.rendre) → blocs Notion
# ---------------------------------------------------------------------------

_INLINE = re.compile(
    r"\*\*(?P<gras>.+?)\*\*"
    r"|(?<![\w])_(?P<ital>[^_]+?)_(?![\w])"
    r"|`(?P<code>[^`]+)`"
    r"|\[(?P<lien>[^\]]+)\]\((?P<url>[^)]+)\)"
)


def _morceau(texte: str, annot: dict, url: str | None = None) -> list[dict]:
    out = []
    for i in range(0, len(texte), MAX_TEXTE):
        t = {"type": "text", "text": {"content": texte[i:i + MAX_TEXTE]}}
        if url:
            t["text"]["link"] = {"url": url}
        if annot:
            t["annotations"] = dict(annot)
        out.append(t)
    return out


def riche(texte: str, annot: dict | None = None) -> list[dict]:
    """**gras**, _italique_, `code`, [lien](url) → rich_text Notion (les ancres internes #… sont retirées)."""
    annot = annot or {}
    out: list[dict] = []
    pos = 0
    for m in _INLINE.finditer(texte):
        if m.start() > pos:
            out += _morceau(texte[pos:m.start()], annot)
        if m.group("gras") is not None:
            out += riche(m.group("gras"), {**annot, "bold": True})
        elif m.group("ital") is not None:
            out += riche(m.group("ital"), {**annot, "italic": True})
        elif m.group("code") is not None:
            out += _morceau(m.group("code"), {**annot, "code": True})
        else:
            url = m.group("url")
            out += riche(m.group("lien"), annot) if not url.startswith("http") else \
                _morceau(m.group("lien"), annot, url)
        pos = m.end()
    if pos < len(texte):
        out += _morceau(texte[pos:], annot)
    return out[:100]  # limite Notion : 100 morceaux par bloc


def _bloc(type_: str, texte: str, **extra) -> dict:
    return {"object": "block", "type": type_, type_: {"rich_text": riche(texte), **extra}}


def markdown_vers_blocs(md: str) -> list[dict]:
    blocs: list[dict] = []
    citation: list[str] = []
    dernier_item: dict | None = None  # pour les sous-listes et les lignes de continuation

    def fermer_citation():
        if citation:
            blocs.append({"object": "block", "type": "callout", "callout": {
                "rich_text": riche("\n".join(citation)), "icon": {"type": "emoji", "emoji": "📎"},
                "color": "gray_background"}})
            citation.clear()

    premiere = True
    for brut in md.splitlines():
        ligne = brut.rstrip()
        if premiere and ligne.startswith("# "):  # le titre devient celui de la page
            premiere = False
            continue
        premiere = False
        if ligne.startswith(">"):
            citation.append(ligne.lstrip(">").strip())
            continue
        fermer_citation()
        if not ligne.strip():
            dernier_item = None
            continue
        if ligne.lstrip().startswith("<a id="):
            continue
        indent = len(ligne) - len(ligne.lstrip())
        txt = ligne.strip()
        m_num = re.match(r"\d+\.\s+(.*)", txt)
        if indent and txt.startswith("- ") and dernier_item is not None:
            t = dernier_item["type"]
            dernier_item[t].setdefault("children", []).append(_bloc("bulleted_list_item", txt[2:]))
            continue
        if indent and dernier_item is not None:  # suite de l'élément précédent (citation du prof…)
            t = dernier_item["type"]
            dernier_item[t]["rich_text"] += _morceau("\n", {}) + riche(txt)
            dernier_item[t]["rich_text"] = dernier_item[t]["rich_text"][:100]
            continue
        dernier_item = None
        m_img = re.fullmatch(r"!\[([^\]]*)\]\((https?://[^)]+)\)", txt)
        if m_img:  # la légende avec le lien est la ligne suivante
            blocs.append({"object": "block", "type": "image", "image": {
                "type": "external", "external": {"url": m_img.group(2)}}})
        elif txt.startswith("### "):
            blocs.append(_bloc("heading_3", txt[4:]))
        elif txt.startswith("## "):
            titre = txt[3:]
            if titre.startswith("⚠️"):
                blocs.append({"object": "block", "type": "divider", "divider": {}})
            blocs.append(_bloc("heading_2", titre))
        elif txt.startswith("# "):
            blocs.append(_bloc("heading_1", txt[2:]))
        elif txt.startswith("- "):
            dernier_item = _bloc("bulleted_list_item", txt[2:])
            blocs.append(dernier_item)
        elif m_num:
            dernier_item = _bloc("numbered_list_item", m_num.group(1))
            blocs.append(dernier_item)
        else:
            blocs.append(_bloc("paragraph", txt))
    fermer_citation()
    return blocs


# ---------------------------------------------------------------------------
# Base de données et fiches
# ---------------------------------------------------------------------------

def reglages(conf: Config) -> tuple[str, str] | None:
    n = conf.brut.get("notion") or {}
    if n.get("actif") is False or not n.get("token") or not n.get("page"):
        return None
    return str(n["token"]).strip(), str(n["page"]).strip()


def _etat(conf: Config) -> Path:
    return conf.output_root / "notion.json"


def _base(conf: Config, client: Notion, page_id: str, recreer: bool = False) -> str:
    etat_f = _etat(conf)
    etat = json.loads(etat_f.read_text(encoding="utf-8")) if etat_f.exists() else {}
    if not recreer and etat.get("page") == page_id and etat.get("base"):
        return etat["base"]
    noms = sorted({m.nom.replace(",", " ") for m in conf.matieres.values()})
    base = client.appel("POST", "/databases", {
        "parent": {"type": "page_id", "page_id": page_id},
        "title": [{"type": "text", "text": {"content": TITRE_BASE}}],
        "icon": {"type": "emoji", "emoji": "🦉"},
        "properties": {
            "Séance": {"title": {}},
            "Matière": {"select": {"options": [{"name": n[:100]} for n in noms]}},
            "Date": {"date": {}},
            "Horaire": {"rich_text": {}},
            "Salle": {"rich_text": {}},
            "Points importants": {"number": {"format": "number"}},
            "Durée": {"rich_text": {}},
            "Supports": {"rich_text": {}},
        },
    })
    etat = {"page": page_id, "base": base["id"], "url": base.get("url")}
    etat_f.parent.mkdir(parents=True, exist_ok=True)
    etat_f.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Base Notion « {TITRE_BASE} » créée : {base.get('url', '')}")
    return base["id"]


def _proprietes(meta: dict) -> dict:
    c = meta.get("cours") or {}
    texte = lambda s: {"rich_text": _morceau(s, {})[:1] if s else []}
    return {
        "Séance": {"title": _morceau(f"{meta['matiere_nom']} — {meta['date_fr']}", {})},
        "Matière": {"select": {"name": meta["matiere_nom"].replace(",", " ")[:100]}},
        "Date": {"date": {"start": meta["date"]}},
        "Horaire": texte(c.get("horaire", "")),
        "Salle": texte(c.get("salle", "")),
        "Points importants": {"number": meta.get("nb_insistances", 0)},
        "Durée": texte(hms(meta.get("duree") or 0)),
        "Supports": texte(", ".join(s["nom"] for s in meta.get("supports", []))),
    }


def publier(conf: Config, dossier: Path) -> str | None:
    """Crée ou met à jour la fiche Notion d'une séance. Renvoie son lien (None si Notion n'est pas configuré)."""
    r = reglages(conf)
    if not r:
        return None
    token, page = r
    client = Notion(token)
    page_id = id_notion(page)
    meta_f = dossier / "seance.json"
    meta = json.loads(meta_f.read_text(encoding="utf-8"))
    blocs = markdown_vers_blocs((dossier / "notes.md").read_text(encoding="utf-8"))
    props = _proprietes(meta)

    fiche = None
    if meta.get("notion_page"):  # mise à jour : on remplace le contenu de la fiche existante
        try:
            info = client.appel("PATCH", f"/pages/{meta['notion_page']}", {"properties": props})
            if info.get("archived") or info.get("in_trash"):
                raise ErreurNotion("fiche supprimée")
            for b in client.enfants(meta["notion_page"]):
                client.appel("DELETE", f"/blocks/{b['id']}")
            client.ajouter(meta["notion_page"], blocs)
            fiche = info
        except ErreurNotion as e:
            print(f"  (ancienne fiche Notion inutilisable : {e} — j'en crée une nouvelle)")
            fiche = None
    if fiche is None:
        corps = lambda base: {"parent": {"database_id": base}, "icon": {"type": "emoji", "emoji": "📝"},
                              "properties": props, "children": blocs[:MAX_BLOCS]}
        base = _base(conf, client, page_id)
        try:
            fiche = client.appel("POST", "/pages", corps(base))
        except ErreurNotion as e:  # base supprimée dans Notion, ou colonnes modifiées à la main
            if not re.search(r"404|archived|object_not_found|validation", str(e)):
                raise
            print(f"  (base Notion inutilisable : {e} — j'en crée une nouvelle)")
            base = _base(conf, client, page_id, recreer=True)
            fiche = client.appel("POST", "/pages", corps(base))
        client.ajouter(fiche["id"], blocs[MAX_BLOCS:])
    meta["notion_page"] = fiche["id"]
    meta["notion_url"] = fiche.get("url")
    meta_f.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return fiche.get("url")


def publier_sans_echec(conf: Config, dossier: Path) -> str | None:
    """Comme publier(), mais une panne de Notion n'empêche jamais d'avoir ses notes en local."""
    if not reglages(conf):
        signal("notion", etat="off")
        return None
    signal("notion", etat="envoi")
    try:
        url = publier(conf, dossier)
        print(f"✓ Notion : {url}")
        signal("notion", etat="ok", url=url)
        return url
    except Exception as e:
        print(f"⚠ Envoi sur Notion impossible : {e}\n  Les notes sont bien en local ; "
              "relance plus tard avec « notes notion <matière> <date> ».")
        signal("notion", etat="erreur", message=str(e)[:200])
        return None


def verifier(conf: Config) -> str:
    """Teste la clé et l'accès à la page ; crée la base si besoin. Renvoie le lien de la base."""
    r = reglages(conf)
    if not r:
        raise ErreurNotion("Notion n'est pas configuré : ajoute notion.token et notion.page dans config.local.yaml.")
    token, page = r
    client = Notion(token)
    page_id = id_notion(page)
    try:
        client.appel("GET", f"/pages/{page_id}")
    except ErreurNotion as e:
        raise ErreurNotion(f"{e}\n→ Vérifie la clé, et que la page est bien partagée avec l'intégration "
                           "(menu ••• de la page → Connexions).") from None
    base = _base(conf, client, page_id)
    try:
        client.appel("GET", f"/databases/{base}")
    except ErreurNotion:
        base = _base(conf, client, page_id, recreer=True)
    return json.loads(_etat(conf).read_text(encoding="utf-8")).get("url") or base

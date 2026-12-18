"""Illustre les noms cités pendant le cours avec une image libre (Wikidata / Wikimedia Commons).

Artiste, inventeur, architecte… → une de ses œuvres ou un de ses projets (son portrait à défaut) ;
œuvre, objet, entreprise, méthode → son image.

Seuls les noms cités partent sur Internet, jamais les notes ni la transcription. Un nom n'est
illustré que si Wikidata connaît exactement ce nom et qu'il est assez connu : mieux vaut pas
d'image qu'une image de quelqu'un d'autre. Sans Internet, les notes sont faites sans images.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import quote

import requests

from .texte import jetons, sans_accents

WIKIDATA = "https://www.wikidata.org/w/api.php"
COMMONS = "https://commons.wikimedia.org/w/api.php"
LARGEUR = 500
MAX_IMAGES = 12
PAUSE_S = 1.0          # Wikipédia limite le nombre de demandes à la suite
DUREE_MAX_S = 420      # au-delà, on garde les images déjà trouvées et on rend les notes
# Nombre minimal de Wikipédias qui ont un article : écarte les homonymes obscurs et les inconnus
CONNU, CONNU_PERSONNE, CONNU_UN_MOT = 4, 10, 20
HUMAIN = "Q5"
HOMONYMIE = {"Q4167410", "Q101352", "Q202444", "Q12308941", "Q11879590"}  # homonymie, noms, prénoms
# œuvre → son auteur : créateur, architecte, inventeur, concepteur, développeur, auteur, fondateur, réalisateur
LIENS_AUTEUR = ("P170", "P84", "P61", "P287", "P178", "P50", "P112", "P57")
EXTENSIONS = (".jpg", ".jpeg", ".png", ".svg", ".webp", ".gif", ".tif", ".tiff")


@dataclass
class Illustration:
    nom: str        # le nom cité en cours
    legende: str    # ce que montre l'image
    image: str      # adresse, ou vide s'il n'existe pas d'image libre
    page: str       # article Wikipédia (ou fiche Wikidata)
    credit: str = ""


def _norm(s: str) -> str:
    return re.sub(r"[\W_]+", " ", sans_accents(s.lower())).strip()


class Chercheur:
    def __init__(self, exclus: str = ""):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = "amphi-notes/1.0"
        self.exclus = set(jetons(exclus))  # le prof : son nom ne part pas sur Internet

        self.fin = time.monotonic() + DUREE_MAX_S

    def _api(self, url: str, **params) -> dict:
        while True:
            time.sleep(PAUSE_S)
            r = self.s.get(url, params={"format": "json", **params}, timeout=15)
            if r.status_code != 429:
                r.raise_for_status()
                return r.json()
            attente = float(r.headers.get("Retry-After") or 10) + 1
            if time.monotonic() + attente > self.fin:
                raise TimeoutError("trop de demandes à Wikipédia")
            time.sleep(attente)

    def _fiches(self, ids: list[str]) -> dict:
        if not ids:
            return {}
        return self._api(WIKIDATA, action="wbgetentities", ids="|".join(ids[:50]), languages="fr|en|mul",
                         props="labels|claims|sitelinks/urls").get("entities", {})

    @staticmethod
    def _valeurs(fiche: dict, prop: str) -> list:
        declarations = [d for d in fiche.get("claims", {}).get(prop, []) if d.get("rank") != "deprecated"]
        declarations.sort(key=lambda d: d.get("rank") != "preferred")
        out = []
        for d in declarations:
            v = d.get("mainsnak", {}).get("datavalue", {}).get("value")
            if v is not None:
                out.append(v["id"] if isinstance(v, dict) and "id" in v else v)
        return out

    @staticmethod
    def _label(fiche: dict) -> str:
        labels = fiche.get("labels", {})
        from .i18n import langue_notes
        ordre = ("en", "mul", "fr") if langue_notes() == "en" else ("fr", "mul", "en")
        return next((labels[k]["value"] for k in ordre if k in labels), "")

    @staticmethod
    def _notoriete(fiche: dict) -> int:
        return sum(1 for k in fiche.get("sitelinks", {}) if k.endswith("wiki") and k != "commonswiki")

    @staticmethod
    def _page(fiche: dict) -> str:
        from .i18n import langue_notes
        liens = fiche.get("sitelinks", {})
        for k in (("enwiki", "frwiki") if langue_notes() == "en" else ("frwiki", "enwiki")):
            if liens.get(k, {}).get("url"):
                return liens[k]["url"]
        return f"https://www.wikidata.org/wiki/{fiche.get('id', '')}"

    def _image(self, fiche: dict, props: tuple[str, ...] = ("P18",)) -> tuple[str, str] | None:
        """(adresse de l'image, crédit) de la première image utilisable de la fiche."""
        for p in props:
            for f in self._valeurs(fiche, p):
                if not str(f).lower().endswith(EXTENSIONS):
                    continue
                pages = self._api(COMMONS, action="query", titles=f"File:{f}", prop="imageinfo",
                                  iiprop="url|extmetadata", iiurlwidth=LARGEUR,
                                  iiextmetadatafilter="LicenseShortName").get("query", {}).get("pages", {})
                for page in pages.values():
                    for info in page.get("imageinfo", []):
                        url = info.get("thumburl") or info.get("url")
                        if url:
                            licence = info.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "")
                            return url.split("?")[0], "Wikimedia Commons" + (f", {licence}" if licence else "")
        return None

    def _oeuvre(self, personne: dict, contexte: str) -> tuple[dict, tuple[str, str]] | None:
        """Une œuvre ou un projet de la personne qui a une image libre ; celle dont parle le cours d'abord."""
        auteur = "|".join(f"{p}={personne['id']}" for p in LIENS_AUTEUR)
        res = self._api(WIKIDATA, action="query", list="search", srlimit=12, srsort="incoming_links_desc",
                        srsearch=f"haswbstatement:{auteur} haswbstatement:P18").get("query", {}).get("search", [])
        # « œuvres notables » de la fiche, puis les plus connues parmi les autres
        ids = list(dict.fromkeys(self._valeurs(personne, "P800")[:12] + [r["title"] for r in res]))
        fiches = self._fiches(ids)
        dit = set(jetons(contexte)) - set(jetons(self._label(personne)))
        ids.sort(key=lambda k: -len(set(jetons(self._label(fiches.get(k, {})))) & dit))
        for k in ids:
            f = fiches.get(k, {})
            if HUMAIN not in self._valeurs(f, "P31") and self._label(f) and self._valeurs(f, "P18"):
                img = self._image(f)
                if img:
                    return f, img
        return None

    def chercher(self, nom: str, personne: bool | None = None, contexte: str = "") -> Illustration | None:
        n = _norm(nom)
        if len(n) < 3 or self.exclus & set(jetons(nom)):
            return None
        res = self._api(WIKIDATA, action="wbsearchentities", search=nom, language="fr", uselang="fr",
                        limit=7).get("search", [])
        # seulement les fiches qui portent exactement ce nom (nom principal ou autre nom connu)
        ids = [r["id"] for r in res
               if n in (_norm(r.get("label", "")), _norm(r.get("match", {}).get("text", "")))]
        fiches = self._fiches(ids)
        candidats = []
        for i in ids:
            f = fiches.get(i, {})
            types = set(self._valeurs(f, "P31"))
            seuil = CONNU_UN_MOT if " " not in n else CONNU_PERSONNE if HUMAIN in types else CONNU
            if types & HOMONYMIE or self._notoriete(f) < seuil:
                continue
            if personne is not None and (HUMAIN in types) != personne:
                continue
            candidats.append(f)
        if not candidats:
            return None
        f = max(candidats, key=self._notoriete)
        label = self._label(f) or nom
        if HUMAIN in self._valeurs(f, "P31"):
            trouve = self._oeuvre(f, contexte)
            if trouve:
                o, (url, credit) = trouve
                return Illustration(nom, f"{self._label(o)[:1].upper()}{self._label(o)[1:]} ({label})", url, self._page(o), credit)
        img = self._image(f, ("P18", "P154"))  # photo, sinon logo
        url, credit = img or ("", "")  # connu mais sans image libre : on garde au moins le lien
        return Illustration(nom, label, url, self._page(f), credit)


def illustrer(notes: list, exclus: str = "", memoire: Path | None = None) -> int:
    """Ajoute à chaque partie (n.cites → n.images) les images des noms cités. Renvoie leur nombre.

    memoire : fichier JSON où chaque réponse est gardée, pour ne pas rechercher deux fois un nom."""
    if not any(n.cites for n in notes):
        return 0
    try:
        connus = json.loads(memoire.read_text(encoding="utf-8")) if memoire else {}
    except (OSError, ValueError):
        connus = {}
    ch, vus, total = Chercheur(exclus), set(), 0
    for n in notes:
        for nom, personne in n.cites:
            if _norm(nom) in vus or total >= MAX_IMAGES:
                continue
            vus.add(_norm(nom))
            cle = f"{_norm(nom)}|{'personne' if personne else 'autre'}"
            try:
                if cle in connus:
                    ill = Illustration(**connus[cle]) if connus[cle] else None
                else:
                    ill = ch.chercher(nom, personne, " ".join(x["texte"] for x in n.partie.segments))
                    connus[cle] = asdict(ill) if ill else None
                    if memoire:
                        memoire.write_text(json.dumps(connus, ensure_ascii=False, indent=1), encoding="utf-8")
            except (requests.ConnectionError, requests.Timeout, TimeoutError) as e:
                print(f"  (Wikipédia ne répond plus, {type(e).__name__} : je garde les {total} image(s) trouvée(s))")
                return total
            except Exception as e:  # une image ratée ne doit jamais bloquer les notes
                print(f"  (image de « {nom} » introuvable : {type(e).__name__})")
                continue
            if ill and not any((i.image, i.page) == (ill.image, ill.page) for m in notes for i in m.images):
                n.images.append(ill)
                total += 1
    return total


def lien_sur(url: str) -> str:
    """Adresse utilisable dans un lien Markdown (les parenthèses couperaient le lien)."""
    return quote(url, safe=":/?#[]@!$&'*+,;=%~").replace("(", "%28").replace(")", "%29")

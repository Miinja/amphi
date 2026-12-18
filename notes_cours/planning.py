"""Emploi du temps NetYParéo (lien iCal) : retrouve le cours correspondant à un enregistrement."""
from __future__ import annotations

import datetime as dt
import os
import re
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

PARIS = ZoneInfo("Europe/Paris")
CACHE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "notes-auto" / "planning.ics"


@dataclass
class Cours:
    debut: dt.datetime   # heure locale (Europe/Paris), sans fuseau
    fin: dt.datetime
    titre: str           # « USSI7B Systèmes d'information et base de données - M. DUPONT »
    salle: str = ""

    @property
    def code(self) -> str:
        return self.titre.split()[0] if self.titre else ""

    @property
    def intitule(self) -> str:
        return re.sub(r"^\S+\s+", "", self.titre)

    def libelle(self) -> str:
        salle = f" · {self.salle}" if self.salle else ""
        return f"{self.debut:%d/%m %H:%M}–{self.fin:%H:%M}  {self.titre}{salle}"


def _date(valeur: str, params: str) -> dt.datetime:
    if "VALUE=DATE" in params or len(valeur) == 8:
        return dt.datetime.strptime(valeur[:8], "%Y%m%d")
    d = dt.datetime.strptime(valeur.rstrip("Z"), "%Y%m%dT%H%M%S")
    if valeur.endswith("Z"):
        d = d.replace(tzinfo=dt.timezone.utc).astimezone(PARIS).replace(tzinfo=None)
    else:
        m = re.search(r"TZID=([^;:]+)", params)
        if m and m.group(1) != "Europe/Paris":
            d = d.replace(tzinfo=ZoneInfo(m.group(1))).astimezone(PARIS).replace(tzinfo=None)
    return d


def _texte(v: str) -> str:
    return v.replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").replace("\\N", " ").replace("\\\\", "\\").strip()


def analyser(ics: str) -> list[Cours]:
    ics = re.sub(r"\r?\n[ \t]", "", ics.replace("\r\n", "\n"))  # lignes repliées
    out = []
    for bloc in re.findall(r"BEGIN:VEVENT\n(.*?)END:VEVENT", ics, re.S):
        champs: dict[str, tuple[str, str]] = {}
        for ligne in bloc.splitlines():
            if ":" not in ligne:
                continue
            cle, val = ligne.split(":", 1)
            nom, _, params = cle.partition(";")
            champs[nom.upper()] = (params, val)
        try:
            debut = _date(champs["DTSTART"][1], champs["DTSTART"][0])
            fin = _date(champs["DTEND"][1], champs["DTEND"][0]) if "DTEND" in champs else debut + dt.timedelta(hours=1)
        except (KeyError, ValueError):
            continue
        out.append(Cours(debut, fin, _texte(champs.get("SUMMARY", ("", ""))[1]),
                         _texte(champs.get("LOCATION", ("", ""))[1])))
    return sorted(out, key=lambda c: c.debut)


def charger(url: str | None) -> list[Cours]:
    """Télécharge le planning (ou utilise la dernière copie si le réseau ne répond pas)."""
    texte = None
    if url:
        try:
            r = requests.get(url, timeout=20, headers={"User-Agent": "amphi"})
            r.raise_for_status()
            r.encoding = "utf-8"
            texte = r.text
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            CACHE.write_text(texte, encoding="utf-8")
        except requests.RequestException as e:
            print(f"⚠ Planning NetYParéo injoignable ({e.__class__.__name__}) : dernière copie utilisée.")
    if texte is None and CACHE.exists():
        texte = CACHE.read_text(encoding="utf-8")
    return analyser(texte) if texte else []


def duree_audio(chemin: Path) -> float:
    import av
    with av.open(str(chemin)) as c:
        if c.duration:
            return c.duration / 1_000_000
        s = c.streams.audio[0]
        return float(s.duration * s.time_base) if s.duration else 0.0


def plage_enregistrement(audio: Path) -> tuple[dt.datetime, dt.datetime]:
    """Heure de début et de fin de l'enregistrement, d'après le fichier.

    La date de modification d'un enregistrement correspond en général à la fin de la prise de son.
    """
    st = audio.stat()
    fin = dt.datetime.fromtimestamp(st.st_mtime)
    try:
        duree = duree_audio(audio)
    except Exception:
        duree = 0.0
    return fin - dt.timedelta(seconds=duree), fin


def trouver(cours: list[Cours], debut: dt.datetime, fin: dt.datetime, marge_min: int = 20) -> list[tuple[Cours, float]]:
    """Cours qui recouvrent l'enregistrement, du plus probable au moins probable (avec le recouvrement en s)."""
    marge = dt.timedelta(minutes=marge_min)
    res = []
    for c in cours:
        a, b = max(c.debut - marge, debut), min(c.fin + marge, fin)
        recouvrement = (b - a).total_seconds()
        if recouvrement > 0 or (fin == debut and c.debut - marge <= debut <= c.fin + marge):
            res.append((c, max(recouvrement, 0)))
    return sorted(res, key=lambda x: -x[1])


def du_jour(cours: list[Cours], jour: dt.date) -> list[Cours]:
    return [c for c in cours if c.debut.date() == jour]

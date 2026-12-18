"""Traitement complet d'une séance : supports → transcription → alignement → notes → index."""
from __future__ import annotations

import datetime as dt
import json
import shutil
import sys
from pathlib import Path

from . import alignement, generation, insistance, planning, supports, termes, transcription
from .config import Config, Matiere
from .index import regenerer_index
from .llm import Ollama
from .progression import signal
from .texte import hms, jetons

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre"]


def date_fr(d: dt.date) -> str:
    return f"{d.day} {MOIS[d.month - 1]} {d.year}"


# ---------------------------------------------------------------------------
# Supports
# ---------------------------------------------------------------------------

def candidats_supports(conf: Config, m: Matiere, date: dt.date, dossier_seance: Path | None = None
                       ) -> tuple[list[supports.Candidat], list[supports.Candidat] | None]:
    """Supports candidats (les plus probables d'abord) et la sélection évidente, s'il y en a une."""
    deja = supports.supports_deja_utilises(conf.output_root / m.cle, sauf=dossier_seance)
    cands: list[supports.Candidat] = []
    vus = set()
    for d in m.dossiers:
        for c in supports.chercher_candidats(d, date, conf.supports["extensions"], int(conf.supports["jours_avant"]),
                                             int(conf.supports["jours_apres"]), deja):
            if c.chemin.resolve() not in vus:
                vus.add(c.chemin.resolve())
                cands.append(c)
    cands.sort(key=lambda c: (c.deja_utilise, abs((c.modifie.date() - date).days)))
    return cands, (supports.selection_evidente(cands, date, int(conf.supports["max_auto"])) if cands else None)


def choisir_supports(conf: Config, m: Matiere, date: dt.date, dossier_seance: Path | None,
                     forcer_choix: bool = False) -> list[Path]:
    if not m.dossiers:
        print(f"⚠ Aucun dossier de supports trouvé pour « {m.nom} » (voir « dossiers » dans config.yaml).")
        return []
    cands, _ = candidats_supports(conf, m, date, dossier_seance)
    print(f"Recherche des supports dans : " + " ; ".join(str(d) for d in m.dossiers))
    if not cands:
        print(f"Aucun support déposé autour du {date_fr(date)}.")
        return []
    if not forcer_choix:
        ev = supports.selection_evidente(cands, date, int(conf.supports["max_auto"]))
        if ev is not None:
            for c in ev:
                print(f"  ✓ support retenu : {c.chemin.name}")
            return [c.chemin for c in ev]
    if not sys.stdin.isatty():
        print("Plusieurs supports possibles et pas de terminal interactif : aucun retenu.\n"
              "Relance avec --choisir ou --supports <fichiers>.")
        return []
    return [c.chemin for c in supports.demander_choix(cands, None)]


def copier_supports(chemins: list[Path], dossier: Path) -> list[dict]:
    dest = dossier / "supports"
    dest.mkdir(parents=True, exist_ok=True)
    gardes = set()
    infos = []
    for p in chemins:
        cible = dest / p.name
        if p.resolve() != cible.resolve():
            shutil.copy2(p, cible)
        gardes.add(cible.name)
        infos.append({"nom": p.name, "origine": str(p), "sha1": supports.empreinte(p),
                      "modifie": dt.datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")})
    for f in dest.iterdir():  # supports qui ne sont plus utilisés (copies faites par l'outil)
        if f.is_file() and f.name not in gardes:
            f.unlink()
    return infos


def charger_sections(dossier: Path, infos: list[dict]) -> list[supports.Section]:
    sections = []
    for s in infos:
        chemin = dossier / "supports" / s["nom"]
        try:
            extr = supports.extraire(chemin)
            print(f"  {s['nom']} : {len(extr)} slide(s)/page(s)/partie(s)")
            sections += extr
        except Exception as e:
            print(f"  ⚠ lecture impossible de {s['nom']} : {e}")
    sans_texte = [x for x in sections if len(x.texte) < 20]
    if sections and len(sans_texte) > 0.8 * len(sections):
        print("  ⚠ Le support ne contient presque pas de texte (PDF scanné ?) : l'alignement sera approximatif.")
    (dossier / "support_extrait.json").write_text(
        json.dumps([x.to_dict() for x in sections], ensure_ascii=False, indent=1), encoding="utf-8")
    return sections


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def _pid_vivant(pid: int) -> bool:
    """Le processus pid tourne-t-il encore ? (sans lui envoyer de signal)"""
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return code.value == 259  # STILL_ACTIVE
    try:
        import os
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def produire(conf: Config, m: Matiere, dossier: Path, meta: dict, retranscrire: bool = False) -> Path:
    """Fait les notes d'une séance. Un seul traitement à la fois par séance : deux traitements
    du même cours se disputeraient Ollama et la mémoire (chacun attendant l'autre)."""
    import os
    verrou = dossier / ".traitement.pid"
    try:
        autre = int(verrou.read_text().strip())
    except (OSError, ValueError):
        autre = 0
    if autre and autre != os.getpid() and _pid_vivant(autre):
        raise SystemExit("Cette séance est déjà en cours de traitement (dans une autre fenêtre ou un "
                         "autre terminal). Attends qu'il finisse ou arrête-le avant de relancer.")
    verrou.write_text(str(os.getpid()))
    try:
        return _produire(conf, m, dossier, meta, retranscrire)
    finally:
        verrou.unlink(missing_ok=True)


def _produire(conf: Config, m: Matiere, dossier: Path, meta: dict, retranscrire: bool = False) -> Path:
    signal("supports", fichiers=[s["nom"] for s in meta["supports"]])
    # langue parlée : choisie pour ce cours (--langue), sinon celle déjà utilisée pour la séance, sinon la matière
    langue = getattr(conf, "langue_forcee", None) or meta.get("langue") or m.langue
    meta["langue"] = langue
    from . import i18n
    langue_notes = langue if langue in i18n.LANGUES else i18n.langue()
    i18n.notes(langue_notes)
    generation.ancrage(langue_notes == langue)
    sections = charger_sections(dossier, meta["supports"])
    avec_support = any(len(s.texte) >= 20 for s in sections)

    # 1. Transcription (avec le vocabulaire du support)
    tjson = dossier / "transcription.json"
    if retranscrire or not tjson.exists():
        termes_ = termes.extraire_termes(sections, int(conf.whisper["max_termes"])) if sections else []
        prompt = termes.prompt_whisper(termes_, m.nom, [s.titre for s in sections][:8], langue) if sections else None
        if termes_:
            print(f"Termes transmis à Whisper : {', '.join(termes_[:15])}{'…' if len(termes_) > 15 else ''}")
        transcription.transcrire(dossier / "audio" / meta["audio"], tjson, langue, conf.whisper, prompt, termes_)
    else:
        print("Transcription existante réutilisée (--retranscrire pour la refaire).")
        signal("transcription", pct=1.0, pos=0, duree=0, reste=0, texte="(transcription existante réutilisée)")
    trans = transcription.charger(tjson)
    segs = trans["segments"]
    meta["duree"] = trans["duree"]
    meta["transcription_avec_termes"] = bool(trans.get("hotwords"))
    if sections and not trans.get("hotwords"):
        print("ℹ La transcription a été faite sans le support : `regenerer … --retranscrire` "
              "peut améliorer la reconnaissance des termes techniques.")
    if not segs:
        raise SystemExit("Transcription vide : l'audio est-il silencieux ?")

    # 2. Alignement transcription ↔ support
    budget = int(conf.ollama["budget_caracteres"])
    hors_cours: list = []
    if avec_support:
        fen = alignement.aligner(sections, segs)
        parties = alignement.regrouper(sections, fen, budget)
        hors_cours = [f for f in fen if f.hors_cours]
        (dossier / "alignement.json").write_text(json.dumps(
            [{"debut": f.debut, "fin": f.fin, "section": sections[f.section].ref, "titre": sections[f.section].titre,
              "score": round(f.score, 3), "hors_cours": f.hors_cours} for f in fen],
            ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Alignement : {len(fen)} fenêtres de transcription → {len(parties)} partie(s).")
        if hors_cours:
            print(f"  {len(hors_cours)} passage(s) sans rapport avec le support laissé(s) de côté "
                  f"({hms(sum(f.fin - f.debut for f in hors_cours))}, bavardages probables).")
    else:
        parties = alignement.parties_sans_support(segs)
    signal("alignement", parties=len(parties))

    # 3. Insistances (sans LLM : horodatages exacts), hors bavardages
    ins = [i for i in insistance.detecter(segs, langue)
           if not any(f.debut <= (i.t if i.t >= 0 else i.debut) <= f.fin for f in hors_cours)]
    print(f"Passages où le prof insiste : {len(ins)}")
    signal("insistances", n=len(ins))

    # 4. Notes, partie par partie, puis synthèse
    llm = Ollama(conf.ollama)
    llm.cache = dossier / "cache_llm"  # reprise si le traitement s'arrête en route
    signal("llm", modele=llm.modele)
    llm.verifier()
    print(f"Génération des notes avec {llm.modele}…")
    j_support = set(jetons(" ".join(s.titre + " " + s.texte for s in sections)))
    notes = [generation.generer_partie(llm, p, budget, j_support, avec_support, i, len(parties), m.nom, m.vocabulaire)
             for i, p in enumerate(parties, 1)]
    ins = generation.reformuler_insistances(llm, ins)
    signal("synthese")
    essentiel = generation.synthese(llm, notes)
    if (conf.brut.get("images") or {}).get("actif", True):
        from .illustrations import illustrer
        # le nom du prof (dans l'intitulé du planning) n'est jamais cherché sur Internet
        n_img = illustrer(notes, exclus=(meta.get("cours") or {}).get("titre", "").rpartition(" - ")[2],
                          memoire=conf.output_root / "images.json")
        print(f"Images trouvées pour les noms cités : {n_img}")

    meta.update({"nb_insistances": len(ins), "whisper": trans["modele"], "llm": llm.modele,
                 "genere": dt.datetime.now().isoformat(timespec="seconds")})
    compresser_audio(conf, dossier, meta)
    md = generation.rendre(meta, notes, ins, essentiel, avec_support)
    notes_md = dossier / "notes.md"
    if notes_md.exists():
        shutil.copy2(notes_md, dossier / "notes.precedent.md")
    notes_md.write_text(md, encoding="utf-8")
    shutil.rmtree(llm.cache, ignore_errors=True)
    ecrire_meta(dossier, meta)
    regenerer_index(conf)
    print(f"\n✓ Notes : {notes_md}")
    from .notion import publier_sans_echec
    url = publier_sans_echec(conf, dossier)
    signal("fini", notes=str(notes_md), notion=url)
    return notes_md


def compresser_audio(conf: Config, dossier: Path, meta: dict) -> bool:
    """WAV de la séance → Opus (≈ 12× plus petit). Sans effet sur les autres formats."""
    reglage = conf.brut.get("audio") or {}
    if reglage.get("compression", "opus") != "opus" or not meta.get("audio", "").lower().endswith(".wav"):
        return False
    wav = dossier / "audio" / meta["audio"]
    if not wav.exists():
        return False
    from .compression import en_opus
    avant = wav.stat().st_size
    try:
        opus = en_opus(wav, int(reglage.get("debit_opus", 24000)))
    except Exception as e:
        print(f"⚠ Compression de l'audio impossible ({e}) : le WAV est gardé.")
        return False
    meta["audio"] = opus.name
    ecrire_meta(dossier, meta)
    print(f"Audio compressé en Opus : {avant / 1e6:.0f} Mo → {opus.stat().st_size / 1e6:.1f} Mo")
    return True


def compresser_tout(conf: Config):
    """Compresse l'audio des séances déjà faites (celles qui ont des notes)."""
    n = 0
    for meta_f in sorted(conf.output_root.glob("*/*/seance.json")):
        d = meta_f.parent
        if not (d / "notes.md").exists():
            continue  # séance en cours de traitement ou interrompue : on n'y touche pas
        meta = json.loads(meta_f.read_text(encoding="utf-8"))
        if compresser_audio(conf, d, meta):
            notes = d / "notes.md"
            ancien = [l for l in notes.read_text(encoding="utf-8").splitlines() if "Audio : `" in l]
            if ancien:  # le nom du fichier audio cité dans les notes
                notes.write_text(notes.read_text(encoding="utf-8").replace(
                    ancien[0], ancien[0].replace(Path(meta["audio"]).with_suffix(".wav").name, meta["audio"])),
                    encoding="utf-8")
            n += 1
    print(f"{n} séance(s) compressée(s).")


def ecrire_meta(dossier: Path, meta: dict):
    (dossier / "seance.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


def dossier_seance(conf: Config, m: Matiere, date: dt.date, audio: Path) -> Path:
    base = conf.output_root / m.cle
    nom = date.isoformat()
    k = 1
    while True:
        d = base / (nom if k == 1 else f"{nom}_{k}")
        meta = d / "seance.json"
        if not d.exists():
            return d
        if meta.exists() and json.loads(meta.read_text(encoding="utf-8")).get("audio") == audio.name:
            return d  # même audio : on reprend la même séance
        k += 1


def detecter_cours(conf: Config, audio: Path, date: dt.date | None) -> tuple[Matiere, planning.Cours | None]:
    """Retrouve le cours de l'emploi du temps NetYParéo qui correspond à l'enregistrement."""
    cours = planning.charger(conf.planning_url)
    if not cours:
        raise SystemExit("Pas de planning NetYParéo (planning.ical_url dans config.local.yaml) : "
                         "précise la matière, ex. « nouvelle sibd audio.m4a ».")
    debut, fin = planning.plage_enregistrement(audio)
    if date and date != fin.date():
        # date imposée (fichier copié plus tard…) : on ne peut pas se fier à l'heure du fichier
        cands = []
    else:
        cands = planning.trouver(cours, debut, fin)
        print(f"Enregistrement : {debut:%d/%m/%Y %H:%M} → {fin:%H:%M} (d'après le fichier)")
    connus = [(c, o) for c, o in cands if conf.matiere_du_cours(c.titre)]
    if connus and (len(connus) == 1 or connus[0][1] >= 1.5 * connus[1][1]):
        c = connus[0][0]
        print(f"Cours trouvé dans le planning : {c.libelle()}")
    else:
        jour = date or fin.date()
        du_jour = planning.du_jour(cours, jour)
        if not du_jour:
            raise SystemExit(f"Aucun cours le {date_fr(jour)} dans le planning : précise la matière "
                             "(ex. « nouvelle sibd audio.m4a --date AAAA-MM-JJ »).")
        if not sys.stdin.isatty():
            raise SystemExit("Cours ambigu et pas de terminal interactif : précise la matière.")
        print(f"\nCours du {date_fr(jour)} :")
        for i, x in enumerate(du_jour, 1):
            print(f"  {i}. {x.libelle()}")
        while True:
            rep = input("Numéro du cours enregistré : ").strip()
            if rep.isdigit() and 1 <= int(rep) <= len(du_jour):
                c = du_jour[int(rep) - 1]
                break
    m = conf.matiere_du_cours(c.titre)
    if m is None:
        raise SystemExit(f"Le code « {c.code} » ({c.intitule}) n'est associé à aucune matière : "
                         "ajoute-le dans « codes » d'une matière de config.yaml.")
    return m, c


def nouvelle(conf: Config, cle: str | None, audio: Path, date: dt.date | None = None,
             fichiers_supports: list[Path] | None = None, choisir: bool = False,
             sans_support: bool = False, deplacer: bool = False):
    audio = audio.expanduser().resolve()
    if not audio.exists():
        raise SystemExit(f"Audio introuvable : {audio}")
    cours = None
    if cle:
        m = conf.matiere(cle)
        if conf.planning_url:  # on récupère quand même salle/horaire si le planning les a
            try:
                d = date or dt.date.fromtimestamp(audio.stat().st_mtime)
                cours = next((c for c in planning.du_jour(planning.charger(conf.planning_url), d)
                              if conf.matiere_du_cours(c.titre) is m), None)
            except Exception:
                cours = None
    else:
        m, cours = detecter_cours(conf, audio, date)
    date = date or (cours.debut.date() if cours else dt.date.fromtimestamp(audio.stat().st_mtime))
    dossier = dossier_seance(conf, m, date, audio)
    (dossier / "audio").mkdir(parents=True, exist_ok=True)
    cible = dossier / "audio" / audio.name
    reprendre_direct(conf, audio, dossier)  # avant le déplacement : le direct lit l'audio d'origine
    if not cible.exists():
        (shutil.move if deplacer else shutil.copy2)(audio, cible)
    print(f"Séance : {m.nom} — {date_fr(date)}  →  {dossier}")

    if sans_support:
        chemins = []
    elif fichiers_supports:
        chemins = [p.expanduser().resolve() for p in fichiers_supports]
    else:
        chemins = choisir_supports(conf, m, date, dossier, choisir)
    meta = {"matiere": m.cle, "matiere_nom": m.nom, "date": date.isoformat(), "date_fr": date_fr(date),
            "audio": audio.name, "duree": 0, "supports": copier_supports(chemins, dossier)}
    if cours:
        meta["cours"] = {"titre": cours.titre, "salle": cours.salle,
                         "horaire": f"{cours.debut:%H:%M}–{cours.fin:%H:%M}"}
    ecrire_meta(dossier, meta)
    return produire(conf, m, dossier, meta)


def reprendre_direct(conf: Config, audio: Path, dossier: Path):
    """Reprend la transcription faite en direct pendant l'enregistrement (fenêtre Amphi), s'il y en a une."""
    from . import direct
    sortie, pause, stop = direct.chemins(audio)
    if not sortie.exists() or (dossier / "transcription.json").exists():
        return
    try:
        d = json.loads(sortie.read_text(encoding="utf-8"))
        if not d.get("complet"):
            d = direct.completer(audio, d, conf.whisper)
        if any(s.get("douteux") for s in d["segments"]):
            # Parakeet a fini (et quitté la mémoire) : Whisper refait les passages sortis en anglais
            from faster_whisper.audio import decode_audio
            from .parakeet import TAUX, refaire_douteux, trop_douteux
            if trop_douteux(d["segments"], conf.whisper):
                # salle trop bruyante pour Parakeet : la transcription complète (avec le vocabulaire
                # des slides) sera faite par Whisper au moment des notes
                conf.whisper = transcription.avec_whisper(conf.whisper)
                for f in (sortie, pause, stop):
                    f.unlink(missing_ok=True)
                return
            d["segments"] = refaire_douteux(d["segments"], decode_audio(str(audio), sampling_rate=TAUX),
                                            conf.whisper, d.get("langue", "fr"))
        d["audio"] = audio.name
        d.pop("pos", None)
        d.pop("complet", None)
        tjson = dossier / "transcription.json"
        tjson.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        transcription.ecrire_markdown(d, tjson.with_suffix(".md"))
        print(f"Transcription faite pendant le cours reprise ({len(d['segments'])} segments, {d.get('modele')}).")
    except Exception as e:
        print(f"⚠ Transcription en direct inutilisable ({e}) : transcription complète.")
        return
    for f in (sortie, pause, stop):
        f.unlink(missing_ok=True)


def afficher_planning(conf: Config, jour: dt.date):
    cours = planning.du_jour(planning.charger(conf.planning_url), jour)
    print(f"Cours du {date_fr(jour)} :" if cours else f"Aucun cours le {date_fr(jour)}.")
    for c in cours:
        m = conf.matiere_du_cours(c.titre)
        print(f"  {c.libelle()}\n      → {m.cle if m else '⚠ code non associé dans config.yaml'}")


def regenerer(conf: Config, cle: str, date_ou_dossier: str, chercher: bool = False,
              fichiers_supports: list[Path] | None = None, choisir: bool = False,
              retranscrire: bool = False, sans_support: bool = False):
    m = conf.matiere(cle)
    dossier = conf.output_root / m.cle / date_ou_dossier
    if not (dossier / "seance.json").exists():
        dispo = sorted(p.name for p in (conf.output_root / m.cle).glob("*") if (p / "seance.json").exists())
        raise SystemExit(f"Séance introuvable : {dossier}\nSéances de {m.nom} : {', '.join(dispo) or 'aucune'}")
    meta = json.loads((dossier / "seance.json").read_text(encoding="utf-8"))
    date = dt.date.fromisoformat(meta["date"])
    print(f"Régénération : {m.nom} — {date_fr(date)}")

    avant = {s["sha1"] for s in meta.get("supports", [])}
    if sans_support:
        meta["supports"] = copier_supports([], dossier)
    elif fichiers_supports:
        meta["supports"] = copier_supports([p.expanduser().resolve() for p in fichiers_supports], dossier)
    elif chercher or choisir or not meta.get("supports"):
        # par défaut, une séance sans support va rechercher si le prof a déposé quelque chose depuis
        trouves = choisir_supports(conf, m, date, dossier, choisir)
        if trouves:
            meta["supports"] = copier_supports(trouves, dossier)
    apres = {s["sha1"] for s in meta.get("supports", [])}
    if apres != avant:
        print("Supports modifiés : " + (", ".join(s["nom"] for s in meta["supports"]) or "aucun"))
    return produire(conf, m, dossier, meta, retranscrire=retranscrire)


def lister(conf: Config):
    for m in conf.matieres.values():
        d = conf.output_root / m.cle
        seances = sorted(p.name for p in d.glob("*") if (p / "seance.json").exists()) if d.exists() else []
        dossiers = " ; ".join(str(x) for x in m.dossiers) or "⚠ aucun dossier trouvé"
        print(f"{m.cle:10s} {m.nom}  [{m.langue}]\n           supports : {dossiers}\n"
              f"           séances  : {', '.join(seances) or '—'}")

"""Ligne de commande : python -m notes_cours <commande> …"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

from .config import Config


def main(argv=None):
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(encoding="utf-8")
        except Exception:
            pass

    ap = argparse.ArgumentParser(prog="notes", description="Notes de cours : audio + support Teams → notes.md")
    ap.add_argument("--config", type=Path, help="autre fichier de configuration")
    ap.add_argument("--evenements", action="store_true", help=argparse.SUPPRESS)  # utilisé par la fenêtre Amphi
    ap.add_argument("--rapide", action="store_true",
                    help="transcrire avec le modèle rapide (whisper.modele_direct, large-v3-turbo)")
    ap.add_argument("--langue", help="langue parlée pendant le cours (fr, en, es…), au lieu de celle de la matière")
    sub = ap.add_subparsers(dest="cmd", required=True)

    n = sub.add_parser("nouvelle", help="traiter un nouvel enregistrement",
                       description="nouvelle [matiere] audio — sans matière, elle est trouvée dans le planning NetYParéo")
    n.add_argument("args", nargs="+", metavar="[matiere] audio")
    n.add_argument("--date", help="date du cours AAAA-MM-JJ (défaut : date du fichier audio)")
    n.add_argument("--supports", nargs="+", type=Path, help="fichiers de support à utiliser (sinon recherche auto)")
    n.add_argument("--choisir", action="store_true", help="toujours proposer la liste des supports candidats")
    n.add_argument("--sans-support", action="store_true", help="ne pas chercher de support")
    n.add_argument("--deplacer", action="store_true", help="déplacer l'audio au lieu de le copier")

    r = sub.add_parser("regenerer", help="refaire les notes d'une séance passée")
    r.add_argument("matiere")
    r.add_argument("date", help="date de la séance (nom du dossier, ex. 2026-12-07)")
    r.add_argument("--chercher", action="store_true", help="rechercher à nouveau les supports déposés")
    r.add_argument("--supports", nargs="+", type=Path, help="fichiers de support à utiliser")
    r.add_argument("--choisir", action="store_true", help="choisir les supports dans la liste des candidats")
    r.add_argument("--sans-support", action="store_true")
    r.add_argument("--retranscrire", action="store_true",
                   help="refaire la transcription (utile si un support est arrivé après coup)")

    s = sub.add_parser("supports", help="afficher les supports candidats pour une date")
    s.add_argument("matiere")
    s.add_argument("--date", help="AAAA-MM-JJ (défaut : aujourd'hui)")

    pl = sub.add_parser("planning", help="cours du jour d'après NetYParéo, et matière associée")
    pl.add_argument("--date", help="AAAA-MM-JJ (défaut : aujourd'hui)")

    rg = sub.add_parser("ranger", help="ranger dans COURS les fichiers de cours posés en vrac")
    rg.add_argument("--simuler", action="store_true", help="montrer sans rien déplacer")
    rg.add_argument("--annuler", action="store_true", help="annuler le dernier rangement")
    rg.add_argument("--tout", action="store_true", help="inclure les fichiers d'avant l'activation du rangement")

    no = sub.add_parser("notion", help="envoyer des notes sur Notion (sans argument : tester la connexion)")
    no.add_argument("matiere", nargs="?")
    no.add_argument("date", nargs="?", help="séance (nom du dossier, ex. 2026-12-07) ; sans date : toutes")

    sub.add_parser("matieres", help="lister les matières, leurs dossiers et leurs séances")
    sub.add_parser("index", help="reconstruire les index")
    sub.add_parser("compresser", help="compresser en Opus l'audio WAV des séances déjà faites")
    sub.add_parser("verifier", help="supports arrivés après les notes des séances récentes, et supports du jour")

    a = ap.parse_args(argv)
    if a.evenements:
        import json
        from .progression import ecouter

        def emettre(etape, donnees):
            print("@@EVT " + json.dumps({"etape": etape, **donnees}, ensure_ascii=False, default=str), flush=True)
        ecouter(emettre)
    conf = Config(a.config)
    if a.langue:
        conf.langue_forcee = a.langue
    if a.rapide:
        conf.whisper["modele"] = conf.whisper["modele_direct"]
    from . import seance  # import tardif : démarrage rapide pour --help

    if a.cmd == "nouvelle":
        date = dt.date.fromisoformat(a.date) if a.date else None
        if len(a.args) > 2:
            ap.error("nouvelle : arguments attendus [matiere] audio (mets le chemin entre guillemets)")
        matiere, audio = (a.args[0], a.args[1]) if len(a.args) == 2 else (None, a.args[0])
        seance.nouvelle(conf, matiere, Path(audio), date, a.supports, a.choisir, a.sans_support, a.deplacer)
    elif a.cmd == "regenerer":
        seance.regenerer(conf, a.matiere, a.date, a.chercher, a.supports, a.choisir, a.retranscrire, a.sans_support)
    elif a.cmd == "supports":
        date = dt.date.fromisoformat(a.date) if a.date else dt.date.today()
        m = conf.matiere(a.matiere)
        choix = seance.choisir_supports(conf, m, date, None, forcer_choix=False)
        print("\nSélection automatique : " + (", ".join(p.name for p in choix) or "aucune"))
    elif a.cmd == "planning":
        seance.afficher_planning(conf, dt.date.fromisoformat(a.date) if a.date else dt.date.today())
    elif a.cmd == "ranger":
        from . import rangement
        if a.annuler:
            faits = rangement.annuler_dernier(conf)
            for nom, ou in faits:
                print(f"↩ {nom}  →  {ou}")
            print(f"{len(faits)} fichier(s) remis en place." if faits else "Rien à annuler.")
        else:
            for d in rangement.ranger(conf, appliquer=not a.simuler, tout=a.tout):
                if d.destination:
                    print(f"{'→ (simulation) ' if a.simuler else '✓ '}{d.fichier.name}  →  {d.destination.parent}  ({d.raison})")
                else:
                    print(f"· {d.fichier.name} : {d.raison}")
    elif a.cmd == "notion":
        from . import notion
        try:
            if not a.matiere:
                print(f"✓ Connexion à Notion OK. Base des notes : {notion.verifier(conf)}")
                return
            if not notion.reglages(conf):
                notion.verifier(conf)  # lève l'erreur « pas configuré »
            m = conf.matiere(a.matiere)
            dossiers = sorted(p for p in (conf.output_root / m.cle).glob(a.date or "*")
                              if (p / "notes.md").exists() and (p / "seance.json").exists())
            if not dossiers:
                raise SystemExit(f"Aucune séance de {m.nom} avec des notes" + (f" le {a.date}." if a.date else "."))
            for d in dossiers:
                print(f"{m.cle} {d.name} → {notion.publier(conf, d)}")
        except notion.ErreurNotion as e:
            raise SystemExit(f"Notion : {e}")
    elif a.cmd == "verifier":
        from . import planning, veille
        alertes = veille.nouveaux_supports(conf)
        for al in alertes:
            print(f"📄 {al.meta['matiere']} {al.dossier.name} : arrivé après les notes → "
                  + ", ".join(p.name for p in al.fichiers)
                  + f"\n   .\\notes.ps1 regenerer {al.meta['matiere']} {al.dossier.name} --chercher")
        if not alertes:
            print("Aucun support arrivé après les notes des séances récentes.")
        if conf.planning_url:
            for c in planning.du_jour(planning.charger(conf.planning_url), dt.date.today()):
                m = conf.matiere_du_cours(c.titre)
                if m:
                    s = veille.supports_du_jour(conf, m)
                    print(f"{c.debut:%H:%M} {c.code} : " + (", ".join(p.name for p in s) or "⚠ aucun support trouvé"))
    elif a.cmd == "compresser":
        seance.compresser_tout(conf)
    elif a.cmd == "matieres":
        seance.lister(conf)
    elif a.cmd == "index":
        from .index import regenerer_index
        regenerer_index(conf)
        print(f"Index : {conf.output_root / 'index.md'}")


if __name__ == "__main__":
    main()

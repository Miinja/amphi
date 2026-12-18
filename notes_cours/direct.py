"""Transcription en direct, pendant l'enregistrement du cours.

Lancé par la fenêtre Amphi au début d'une écoute :
    python -m notes_cours.direct <audio.wav> [--matiere sibd]

Lit le WAV pendant qu'il grossit, transcrit par morceaux avec un modèle rapide
(Parakeet, ou whisper.modele_direct) et écrit au fur et à mesure
<audio>.direct.json, au même format que transcription.json. À la fin du cours, il ne
reste que les dernières secondes à transcrire : Qwen peut commencer presque tout de suite.

Fichiers de contrôle posés par la fenêtre à côté de l'audio :
  <audio>.pause  → met en pause (pour laisser la RAM à Qwen pendant un autre traitement)
  <audio>.stop   → l'enregistrement est fini : on transcrit la fin et on s'arrête
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

import numpy as np

TAUX = 16000
ENTETE = 44
MORCEAU_MIN_S = 30      # on attend d'avoir au moins 30 s de nouveau son
MARGE_S = 4             # le dernier segment d'un morceau peut être coupé : on le refait au tour suivant
MORCEAU_MAX_S = 300     # pas plus de 5 min d'un coup (si on a pris du retard)


def chemins(audio: Path) -> tuple[Path, Path, Path]:
    return (audio.with_name(audio.stem + ".direct.json"), audio.with_name(audio.stem + ".pause"),
            audio.with_name(audio.stem + ".stop"))


def echantillons_dispo(audio: Path) -> int:
    return max(0, (audio.stat().st_size - ENTETE) // 2)


def lire(audio: Path, debut: int, fin: int) -> np.ndarray:
    with open(audio, "rb") as f:
        f.seek(ENTETE + 2 * debut)
        brut = f.read(2 * (fin - debut))
    return np.frombuffer(brut[: len(brut) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0


def ecrire(sortie: Path, donnees: dict):
    tmp = sortie.with_suffix(".tmp")
    tmp.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(sortie)


def vocabulaire(cle: str | None) -> tuple[str, str | None, list[str]]:
    """Langue, prompt et termes du support du jour (le même vocabulaire que la transcription normale)."""
    if not cle:
        return "fr", None, []
    from . import seance, supports as sup, termes
    from .config import Config
    conf = Config()
    m = conf.matiere(cle)
    try:
        _, evidents = seance.candidats_supports(conf, m, dt.date.today())
        sections = []
        for c in evidents or []:
            try:
                sections += sup.extraire(c.chemin)
            except Exception:
                pass
        if not sections:
            return m.langue, None, []
        t = termes.extraire_termes(sections, int(conf.whisper["max_termes"]))
        return m.langue, termes.prompt_whisper(t, m.nom, [s.titre for s in sections][:8], m.langue), t
    except Exception as e:
        print(f"(vocabulaire du support indisponible : {e})", flush=True)
        return m.langue, None, []


def transcrire_morceau(modele, son: np.ndarray, langue: str, prompt: str | None, termes: list[str], beam: int,
                       parakeet: bool = False, chiffres: bool = True, conf_whisper: dict | None = None):
    if parakeet:
        from .parakeet import segments
        return list(segments(modele, son, langue, chiffres))  # blocs douteux refaits à la fin du cours
    segs, _ = modele.transcribe(
        son, language=langue or None, beam_size=beam, initial_prompt=prompt or None,
        hotwords=", ".join(termes) if termes else None, vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 700}, condition_on_previous_text=False)
    return [(s.start, s.end, s.text.strip()) for s in segs if s.text.strip()]


def segment(i: int, debut: float, fin: float, texte: str, marque: list) -> dict:
    """Segment de direct.json ; marque = (douteux, texte_sur) pour un bloc Parakeet à refaire à la fin."""
    s = {"id": i, "debut": round(debut, 2), "fin": round(fin, 2), "texte": texte}
    if marque and marque[0]:
        s.update(douteux=marque[0], texte_sur=marque[1])
    return s


def boucle(audio: Path, cle: str | None):
    from .config import Config

    conf = Config()
    w = conf.whisper
    from .transcription import charger_modele, en_cache, nom_modele
    nom = nom_modele(w, direct=True)
    parakeet = w.get("moteur") == "parakeet"
    chiffres = bool(w.get("nombres_en_chiffres", True))
    sortie, pause, stop = chemins(audio)
    langue, prompt, termes = vocabulaire(cle)
    if parakeet:
        prompt, termes = None, []  # Parakeet ne prend pas de vocabulaire
    etat = json.loads(sortie.read_text(encoding="utf-8")) if sortie.exists() else {
        "audio": audio.name, "duree": 0, "langue": langue, "modele": nom, "initial_prompt": prompt,
        "hotwords": termes, "segments": [], "pos": 0, "complet": False}
    if parakeet:
        from . import parakeet as pk
        print(f"@@DIRECT {json.dumps({'etat': 'modele', 'nom': nom, 'cache': pk.en_cache()})}", flush=True)
        modele = pk.charger()
    else:
        print(f"@@DIRECT {json.dumps({'etat': 'modele', 'nom': nom, 'cache': en_cache(nom)})}", flush=True)
        modele = charger_modele(nom, w)
    beam = int(w.get("beam_size_direct", w.get("beam_size", 5)))
    print(f"@@DIRECT {json.dumps({'etat': 'pret'})}", flush=True)

    while True:
        fini = stop.exists()
        if pause.exists():  # même après la fin du cours : Qwen tourne, on ne se dispute pas la RAM
            time.sleep(3)
            continue
        dispo = echantillons_dispo(audio)
        pos = int(etat["pos"])
        nouveau = dispo - pos
        if nouveau < MORCEAU_MIN_S * TAUX and not (fini and nouveau > 0):
            if fini:
                break
            time.sleep(3)
            continue
        fin = min(dispo, pos + MORCEAU_MAX_S * TAUX)
        dernier = fini and fin == dispo
        son = lire(audio, pos, fin)
        t0 = time.time()
        segs = transcrire_morceau(modele, son, langue, prompt, termes, beam, parakeet, chiffres, w)
        duree_morceau = len(son) / TAUX
        if dernier:
            gardes, avance = segs, duree_morceau
        else:
            gardes = [s for s in segs if s[1] <= duree_morceau - MARGE_S]
            # rien de fini dans ce morceau (silence, ou une seule longue phrase) : on avance quand même
            avance = gardes[-1][1] if gardes else (duree_morceau - MARGE_S if duree_morceau >= 60 else 0)
        decal = pos / TAUX
        for debut, fin_s, texte, *marque in gardes:
            etat["segments"].append(segment(len(etat["segments"]), decal + debut, decal + fin_s, texte, marque))
        if not avance:  # morceau trop court pour conclure : on attend plus de son
            time.sleep(10)
            continue
        etat["pos"] = pos + int(avance * TAUX)
        etat["duree"] = etat["pos"] / TAUX
        ecrire(sortie, etat)
        retard = (echantillons_dispo(audio) - etat["pos"]) / TAUX
        print("@@DIRECT " + json.dumps({"etat": "texte", "pos": etat["duree"], "retard": retard,
                                        "vitesse": duree_morceau / max(time.time() - t0, 0.01),
                                        "texte": " ".join(g[2] for g in gardes)[-300:]},
                                       ensure_ascii=False), flush=True)
        if dernier:
            break
    etat["duree"] = echantillons_dispo(audio) / TAUX
    etat["complet"] = True
    ecrire(sortie, etat)
    print(f"@@DIRECT {json.dumps({'etat': 'fini', 'segments': len(etat['segments'])})}", flush=True)


def completer(audio: Path, direct: dict, conf_whisper: dict) -> dict:
    """Transcription en direct interrompue (fenêtre fermée…) : on transcrit seulement ce qui manque."""
    pos = int(direct.get("pos", 0))
    son = lire(audio, pos, echantillons_dispo(audio))
    if len(son) > TAUX:
        nom = direct.get("modele") or conf_whisper.get("modele_direct") or "large-v3-turbo"
        print(f"Transcription en direct incomplète : je transcris les {len(son) / TAUX / 60:.0f} dernière(s) minute(s)…")
        from . import parakeet as pk
        parakeet = nom == pk.NOM
        if parakeet:
            modele = pk.charger()
        else:
            from .transcription import charger_modele
            modele = charger_modele(nom, conf_whisper)
        decal = pos / TAUX
        for debut, fin, texte, *marque in transcrire_morceau(modele, son, direct.get("langue", "fr"),
                                                    direct.get("initial_prompt"), direct.get("hotwords") or [],
                                                    int(conf_whisper.get("beam_size", 5)), parakeet,
                                                    bool(conf_whisper.get("nombres_en_chiffres", True)), conf_whisper):
            direct["segments"].append(segment(len(direct["segments"]), decal + debut, decal + fin, texte, marque))
        del modele
    direct["duree"] = echantillons_dispo(audio) / TAUX
    direct["complet"] = True
    return direct


def main():
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="notes_cours.direct")
    ap.add_argument("audio", type=Path)
    ap.add_argument("--matiere")
    a = ap.parse_args()
    boucle(a.audio.resolve(), a.matiere)


if __name__ == "__main__":
    main()

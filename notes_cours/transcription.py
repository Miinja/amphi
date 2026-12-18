"""Transcription de l'audio avec faster-whisper, en lui donnant le vocabulaire du support."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from .progression import signal
from .texte import hms


def en_cache(nom: str) -> bool:
    """Le modèle Whisper est-il déjà sur le disque (téléchargé une fois pour toutes) ?"""
    from faster_whisper.utils import download_model
    try:
        download_model(nom, local_files_only=True)
        return True
    except Exception:
        return False


def charger_modele(nom: str, conf_whisper: dict):
    """Charge le modèle depuis le cache, sans même interroger Internet ; ne télécharge que s'il manque."""
    from faster_whisper import WhisperModel
    return WhisperModel(nom, device=conf_whisper["device"], compute_type=conf_whisper["compute_type"],
                        local_files_only=en_cache(nom))


def nom_modele(conf_whisper: dict, direct: bool = False) -> str:
    """Nom du modèle de transcription utilisé (Parakeet, ou le modèle Whisper choisi)."""
    if conf_whisper.get("moteur") == "parakeet":
        from .parakeet import NOM
        return NOM
    return conf_whisper.get("modele_direct" if direct else "modele") or "large-v3-turbo"


def avec_whisper(conf_whisper: dict) -> dict:
    """Réglages pour tout refaire avec Whisper (rapide) quand Parakeet a trop mal compris."""
    return {**conf_whisper, "moteur": "whisper",
            "modele": conf_whisper.get("modele_direct") or conf_whisper.get("modele") or "large-v3-turbo"}


def transcrire(audio: Path, sortie_json: Path, langue: str, conf_whisper: dict,
               initial_prompt: str | None = None, hotwords: list[str] | None = None) -> list[dict]:
    parakeet = conf_whisper.get("moteur") == "parakeet"
    nom = nom_modele(conf_whisper)
    if parakeet:
        from . import parakeet as pk
        cache = pk.en_cache()
    else:
        cache = en_cache(nom)
    print(f"Chargement du modèle de transcription « {nom} »"
          + ("…" if cache else " — premier usage : téléchargement…"))
    signal("modele", nom=nom, cache=cache)
    if parakeet:
        from faster_whisper.audio import decode_audio
        son = decode_audio(str(audio), sampling_rate=pk.TAUX)
        modele = pk.charger()
        segments = (_Seg(*x) for x in pk.segments(modele, son, langue, conf_whisper.get("nombres_en_chiffres", True)))
        info = _Info(len(son) / pk.TAUX, langue or "fr")
        vocab = (initial_prompt, hotwords)  # gardé pour Whisper si Parakeet ne s'en sort pas
        initial_prompt, hotwords = None, []  # Parakeet ne prend pas de vocabulaire
    else:
        modele = charger_modele(nom, conf_whisper)
        hw = ", ".join(hotwords) if hotwords else None
        segments, info = modele.transcribe(
            str(audio),
            language=langue or None,
            beam_size=int(conf_whisper.get("beam_size", 5)),
            initial_prompt=initial_prompt or None,
            hotwords=hw,
            vad_filter=True,                      # saute les silences
            vad_parameters={"min_silence_duration_ms": 700},
            condition_on_previous_text=False,     # évite les boucles de répétition sur les longs cours
        )
    duree = info.duration or 0
    print(f"Durée de l'audio : {hms(duree)} — transcription en cours…")
    signal("transcription", pct=0.0, pos=0.0, duree=duree, reste=None, texte="")
    res = []
    t0 = time.time()
    for seg in segments:
        texte = seg.text.strip()
        if not texte:
            continue
        res.append({"id": len(res), "debut": round(seg.start, 2), "fin": round(seg.end, 2), "texte": texte})
        if getattr(seg, "douteux", False):
            res[-1].update(douteux=seg.douteux, texte_sur=seg.texte_sur)
        if duree:
            ecoule = time.time() - t0
            pct = seg.end / duree
            reste = ecoule / pct * (1 - pct) if pct > 0.02 else 0
            signal("transcription", pct=pct, pos=seg.end, duree=duree,
                   reste=reste if pct > 0.02 else None, texte=texte)
            if sys.stdout:
                sys.stdout.write(f"\r  {hms(seg.end)} / {hms(duree)}  ({pct:5.1%})  reste ≈ {hms(reste)}   ")
                sys.stdout.flush()
    print()
    if parakeet:
        # Parakeet sort de la mémoire avant que Whisper refasse les passages douteux
        del segments, modele
        import gc
        gc.collect()
        segments = modele = None
        if pk.trop_douteux(res, conf_whisper):
            del son
            gc.collect()
            return transcrire(audio, sortie_json, langue, avec_whisper(conf_whisper), *vocab)
        res = pk.refaire_douteux(res, son, conf_whisper, langue)
    donnees = {
        "audio": audio.name,
        "duree": duree,
        "langue": info.language,
        "modele": nom,
        "initial_prompt": initial_prompt,
        "hotwords": hotwords or [],
        "segments": res,
    }
    sortie_json.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
    ecrire_markdown(donnees, sortie_json.with_suffix(".md"))
    # libère la RAM avant que le LLM ne soit chargé (8 Go : on ne peut pas avoir les deux)
    del segments, modele
    import gc
    gc.collect()
    return res


class _Seg:
    def __init__(self, start, end, text, douteux=False, texte_sur=""):
        self.start, self.end, self.text = start, end, text
        self.douteux, self.texte_sur = douteux, texte_sur


class _Info:
    def __init__(self, duration, language):
        self.duration, self.language = duration, language


def charger(sortie_json: Path) -> dict:
    return json.loads(sortie_json.read_text(encoding="utf-8"))


def ecrire_markdown(donnees: dict, chemin: Path, pas: int = 60):
    """Transcription lisible : un paragraphe par minute environ, avec horodatage."""
    lignes = [f"# Transcription — {donnees['audio']}", "",
              f"Durée : {hms(donnees['duree'])} · modèle : {donnees['modele']}", ""]
    para, debut = [], None
    for s in donnees["segments"]:
        if debut is None:
            debut = s["debut"]
        para.append(s["texte"])
        if s["fin"] - debut >= pas:
            lignes += [f"**[{hms(debut)}]** " + " ".join(para), ""]
            para, debut = [], None
    if para:
        lignes += [f"**[{hms(debut)}]** " + " ".join(para), ""]
    chemin.write_text("\n".join(lignes), encoding="utf-8")

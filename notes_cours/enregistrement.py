"""Enregistrement du cours avec le micro du PC.

WAV 16 kHz mono (le format qu'utilise Whisper) écrit au fil de l'eau sur le disque :
rien n'est gardé en RAM, et l'en-tête est mis à jour toutes les 10 s pour que le fichier
reste lisible même si le PC s'éteint en plein cours.
"""
from __future__ import annotations

import queue
import struct
import threading
import time
from pathlib import Path

import numpy as np

TAUX = 16000


class FichierWav:
    def __init__(self, chemin: Path):
        self.f = open(chemin, "wb")
        self.octets = 0
        self.f.write(self._entete())

    def _entete(self) -> bytes:
        return (b"RIFF" + struct.pack("<I", 36 + self.octets) + b"WAVE"
                + b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, TAUX, TAUX * 2, 2, 16)
                + b"data" + struct.pack("<I", self.octets))

    def ecrire(self, donnees: bytes):
        self.f.write(donnees)
        self.octets += len(donnees)

    def mettre_a_jour(self):
        pos = self.f.tell()
        self.f.seek(0)
        self.f.write(self._entete())
        self.f.seek(pos)
        self.f.flush()

    def fermer(self):
        self.mettre_a_jour()
        self.f.close()


class Enregistreur:
    def __init__(self):
        self.niveau = 0.0          # 0..1, pour l'animation
        self.historique: list[float] = []
        self.debut = 0.0
        self.actif = False
        self.chemin: Path | None = None
        self.erreur: str | None = None
        self._q: queue.Queue = queue.Queue()
        self._flux = None
        self._ecrivain: threading.Thread | None = None

    @staticmethod
    def micro() -> str:
        try:
            import sounddevice as sd
            return sd.query_devices(kind="input")["name"]
        except Exception as e:
            return f"aucun micro ({e.__class__.__name__})"

    @property
    def duree(self) -> float:
        return time.time() - self.debut if self.actif else 0.0

    def demarrer(self, chemin: Path):
        import sounddevice as sd

        chemin.parent.mkdir(parents=True, exist_ok=True)
        self.chemin = chemin
        self.erreur = None
        wav = FichierWav(chemin)

        def rappel(indata, frames, temps, statut):
            self._q.put(bytes(indata))
            rms = float(np.sqrt(np.mean((indata.astype(np.float32) / 32768) ** 2)))
            self.niveau = min(1.0, rms * 12)

        def ecrire():
            derniere_maj = time.time()
            while self.actif or not self._q.empty():
                try:
                    wav.ecrire(self._q.get(timeout=0.5))
                except queue.Empty:
                    pass
                if time.time() - derniere_maj > 10:
                    wav.mettre_a_jour()
                    derniere_maj = time.time()
            wav.fermer()

        self._flux = sd.InputStream(samplerate=TAUX, channels=1, dtype="int16", blocksize=TAUX // 10,
                                    callback=rappel)
        self.actif = True
        self.debut = time.time()
        self._ecrivain = threading.Thread(target=ecrire, daemon=True)
        self._ecrivain.start()
        self._flux.start()

    def arreter(self) -> Path | None:
        if not self.actif:
            return self.chemin
        try:
            self._flux.stop()
            self._flux.close()
        except Exception:
            pass
        self.actif = False
        if self._ecrivain:
            self._ecrivain.join(timeout=10)
        self.niveau = 0.0
        return self.chemin

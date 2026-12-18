"""Compression de l'audio en Opus une fois les notes faites.

Le WAV (≈ 115 Mo/h) est indispensable pendant l'enregistrement : écrit au fil de l'eau et lu
par la transcription en direct. Ensuite, de l'Opus mono à 24 kbit/s (≈ 11 Mo/h) suffit
largement pour réécouter le prof, et Whisper sait le relire pour un « regenerer --retranscrire ».
"""
from __future__ import annotations

from pathlib import Path


def duree(chemin: Path) -> float:
    import av
    with av.open(str(chemin)) as f:
        s = f.streams.audio[0]
        if s.duration and s.time_base:
            return float(s.duration * s.time_base)
        return (f.duration or 0) / 1_000_000


def en_opus(wav: Path, debit: int = 24000) -> Path:
    """Crée <nom>.opus à côté du WAV, vérifie sa durée, puis supprime le WAV. Renvoie le nouveau chemin."""
    import av
    sortie = wav.with_suffix(".opus")
    tmp = wav.with_name(wav.stem + ".opus.part")
    with av.open(str(wav)) as entree, av.open(str(tmp), "w", format="ogg") as out:
        flux = out.add_stream("libopus", rate=16000)
        flux.bit_rate = debit
        flux.layout = "mono"
        conv = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for trame in entree.decode(audio=0):
            for t in conv.resample(trame):
                for paquet in flux.encode(t):
                    out.mux(paquet)
        for t in conv.resample(None):
            for paquet in flux.encode(t):
                out.mux(paquet)
        for paquet in flux.encode(None):
            out.mux(paquet)
    d_wav, d_opus = duree(wav), duree(tmp)
    if abs(d_wav - d_opus) > max(2.0, 0.01 * d_wav):
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"durée différente après compression ({d_wav:.0f} s → {d_opus:.0f} s)")
    tmp.replace(sortie)
    wav.unlink()
    return sortie

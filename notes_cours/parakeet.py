"""Transcription avec Parakeet TDT 0.6B v3 (NVIDIA, via onnx-asr) : environ 6 fois plus rapide
que Whisper large-v3-turbo sur ce PC, mais sans vocabulaire du support (pas de « hotwords »).

Les termes mal reconnus sont rattrapés au moment des notes : le LLM a les slides sous les yeux.
Parakeet écrit les nombres en lettres : ils sont remis en chiffres ici.
"""
from __future__ import annotations

import re

import numpy as np

NOM = "parakeet-tdt-0.6b-v3"
TAUX = 16000
BLOC_S = 25      # les petits segments du VAD sont regroupés en blocs d'environ 25 s (comme Whisper)
TROU_S = 2       # un silence plus long commence un nouveau bloc


def en_cache() -> bool:
    try:
        from huggingface_hub import try_to_load_from_cache
        return all(isinstance(try_to_load_from_cache("istupakov/parakeet-tdt-0.6b-v3-onnx", f), str)
                   for f in ("encoder-model.onnx", "decoder_joint-model.onnx", "vocab.txt"))
    except Exception:
        return False


def charger():
    import onnx_asr
    return onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v3").with_vad(onnx_asr.load_vad("silero"))


def en_chiffres(texte: str, langue: str = "fr") -> str:
    """« deux mille vingt » → « 2020 », « cinquante pour cent » → « 50 % »."""
    # « un » / « une » articles (« une attaque ») restent en lettres : on les met de côté
    # (sauf dans « vingt et un », « un million »…, où ce sont bien des nombres).
    gardes: list[str] = []

    def garder(m):
        gardes.append(m.group(0))
        return f"{len(gardes) - 1}"
    texte = re.sub(r"(?<!\bet )\b(?:un|une|one|a)\b(?! (?:mille|million|milliard|cents?|thousand|hundred|million)\b)",
                   garder, texte, flags=re.IGNORECASE)
    # « quarante millions » → « 40 millions » (et pas « 40000000 »)
    texte = re.sub(r"\b(?:millions?|milliards?|billions?)\b", garder, texte, flags=re.IGNORECASE)
    try:
        from text_to_num import alpha2digit
        texte = alpha2digit(texte, langue if langue in ("fr", "en", "es", "de", "it", "pt", "nl") else "fr")
    except Exception:
        pass
    texte = re.sub("(\\d+)", lambda m: gardes[int(m.group(1))], texte)
    return re.sub(r"(\d|\bun) (pour 100|pour cent|percent|per cent)\b", r"\1 %", texte)


_MOTS_EN = set("the and is are you your of to that this it we what so but with have has for not they be was "
                "were on in i i'm don't it's that's gonna yeah okay right should would could can do did there "
                "here about all just know think see get got if or when which who why how one".split())
_MOTS_FR = set("le la les et est des un une de du que qui pour pas on vous je il elle ce ça c'est dans en au "
               "aux avec sur mais donc alors nous ils sont fait faire très bien voilà oui non euh là y a".split())


def pas_la_langue(texte: str, langue: str) -> bool:
    """Parakeet devine la langue seul : sur un passage flou (élève loin du micro, bruit), il part
    parfois en anglais (voire en russe) dans un cours en français. On repère ces passages."""
    if langue != "fr":
        return False
    if re.search(r"[Ͱ-ϿЀ-ӿ֐-ۿ぀-鿿]", texte):  # grec, cyrillique, arabe, asiatique
        return True
    mots = re.findall(r"[a-zàâçéèêëîïôûùüÿœ']+", texte.lower())
    en = sum(m in _MOTS_EN for m in mots)
    fr = sum(m in _MOTS_FR for m in mots)
    return en > fr



_INTERJECTIONS = re.compile(r"(?i)(?<![\w-])(?:uh-huh|mm-hmm|mm-mm|uh|um|umm|hmm|mm|mhm|oh|ah|euh|hum)(?![\w-])[.,!?…]*")


def sans_interjections(txt: str) -> str:
    """« uh », « Mm-hmm. », « Oh » : Parakeet note les hésitations (souvent en anglais) ; on les retire."""
    txt = _INTERJECTIONS.sub("", txt)
    txt = re.sub(r"\s+([.,!?…])", r"\1", re.sub(r"\s{2,}", " ", txt)).strip(" ,")
    return "" if not re.search(r"[^\W\d_]", txt) else txt


def segments(modele, son: np.ndarray, langue: str = "fr", chiffres: bool = True):
    """Transcrit un son 16 kHz mono ; renvoie des blocs d'environ 25 s au fil de l'eau :
    (début, fin, texte, douteux, texte_sur).

    douteux : une partie du bloc est sortie dans une autre langue que celle du cours ;
    texte_sur : le bloc sans ces parties. Les blocs douteux sont refaits ensuite par
    refaire_douteux(), une fois Parakeet sorti de la mémoire (les deux ensemble ne tiennent pas en 8 Go).
    """
    def finir(bloc):
        # m[3] : 0 = français, 1 = petit mot étranger isolé (« Yeah. », « Sure. ») supprimé,
        # 2 = vraie phrase partie dans une autre langue : bloc douteux, à refaire
        conv = (lambda t: en_chiffres(t, langue)) if chiffres else (lambda t: t)
        # durée (s) des phrases parties dans une autre langue ; 0 = bloc sûr
        douteux = round(sum(m[1] - m[0] for m in bloc if m[3] == 2), 2)
        texte = conv(" ".join(m[2] for m in bloc if m[3] == 0 or douteux and m[3] == 2))
        sur = conv(" ".join(m[2] for m in bloc if m[3] == 0)) if douteux else ""
        if texte or douteux:
            return bloc[0][0], bloc[-1][1], texte, douteux, sur
        return None

    def etranger(txt: str) -> int:
        if not pas_la_langue(txt, langue):
            return 0
        autre_alphabet = re.search(r"[Ͱ-ϿЀ-ӿ֐-ۿ぀-鿿]", txt)
        return 2 if autre_alphabet or len(re.findall(r"[^\W\d_]+", txt)) >= 4 else 1

    bloc: list = []
    for s in modele.recognize(son, sample_rate=TAUX):  # Parakeet reconnaît la langue tout seul
        txt = sans_interjections(s.text)
        if not txt:
            continue
        if bloc and not (s.start - bloc[-1][1] < TROU_S and bloc[-1][1] - bloc[0][0] < BLOC_S):
            r = finir(bloc)
            if r:
                yield r
            bloc = []
        bloc.append((s.start, s.end, txt, etranger(txt)))
    if bloc:
        r = finir(bloc)
        if r:
            yield r


def refaire_douteux(segs: list[dict], son: np.ndarray, conf_whisper: dict, langue: str = "fr") -> list[dict]:
    """Refait avec Whisper, forcé en français, les blocs marqués « douteux » ; s'il n'y entend rien
    de clair, on garde la partie sûre du bloc (ou rien). Whisper est chargé ici puis libéré."""
    a_refaire = [s for s in segs if s.get("douteux")]
    if a_refaire and conf_whisper.get("parakeet_repli", True):
        import gc
        import time

        from .transcription import charger_modele
        nom = conf_whisper.get("modele_direct") or "large-v3-turbo"
        print(f"{len(a_refaire)} passage(s) mal compris par Parakeet : je les refais avec Whisper {nom} "
              "dans la langue du cours…", flush=True)
        t0 = time.monotonic()
        whisper = charger_modele(nom, conf_whisper)
        for k, s in enumerate(a_refaire, 1):
            morceau = son[int(s["debut"] * TAUX):int(s["fin"] * TAUX) + TAUX // 4]
            res, _ = whisper.transcribe(morceau, language=langue or None, beam_size=int(conf_whisper.get("beam_size", 5)),
                                        vad_filter=False, condition_on_previous_text=False)
            # pas de parole, ou Whisper qui invente (« Sous-titrage… ») : on n'en garde rien
            refait = " ".join(r.text.strip() for r in res
                              if r.no_speech_prob < 0.6 and r.avg_logprob > -1.0 and r.text.strip()).strip()
            s["texte"] = refait or s.get("texte_sur", "")
            print(f"\r  {k}/{len(a_refaire)}", end="", flush=True)
        print(f"\r  fait en {time.monotonic() - t0:.0f} s.", flush=True)
        del whisper
        gc.collect()
    else:
        for s in a_refaire:
            s["texte"] = s.get("texte_sur", "")
    out = []
    for s in segs:
        s.pop("douteux", None)
        s.pop("texte_sur", None)
        if s["texte"].strip():
            s["id"] = len(out)
            out.append(s)
    return out


SEUIL_DOUTEUX = 0.2  # plus de 20 % du temps de parole sorti dans une autre langue : trop bruité pour Parakeet


def trop_douteux(segs: list[dict], conf_whisper: dict) -> bool:
    """Trop de passages sortis dans une autre langue (salle bruyante, prof loin du micro) : les refaire
    un par un coûterait plus cher que tout retranscrire avec Whisper, et le reste est suspect aussi."""
    total = sum(s["fin"] - s["debut"] for s in segs)
    douteux = sum(float(s.get("douteux") or 0) for s in segs)  # secondes de phrases en autre langue
    part = douteux / total if total else 0
    if part > float(conf_whisper.get("parakeet_seuil_douteux", SEUIL_DOUTEUX)):
        print(f"Parakeet a mal compris {part:.0%} du cours (enregistrement bruité) : "
              "transcription complète avec Whisper.", flush=True)
        return True
    return False

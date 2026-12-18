"""Client minimal pour Ollama (LLM local)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import requests

# Ollama garde le modèle en mémoire entre deux appels (évite de le recharger à chaque partie).
GARDER = "30m"
ESSAIS_RESEAU = 3
# Mémoire du contexte divisée par ~2 (cache en 8 bits + flash attention) : sur un PC à 8 Go,
# c'est ce qui évite au modèle de déborder sur le disque. Ne s'applique que si Amphi lance
# Ollama lui-même ; ces variables sont aussi à mettre dans l'environnement Windows (README).
REGLAGES_OLLAMA = {"OLLAMA_FLASH_ATTENTION": "1", "OLLAMA_KV_CACHE_TYPE": "q8_0"}


class Ollama:
    def __init__(self, conf: dict):
        self.url = conf["url"].rstrip("/")
        self.modele = conf["modele"]
        self.options = {"num_ctx": int(conf["num_ctx"]), "temperature": float(conf["temperature"])}
        # Délai max SANS RIEN RECEVOIR d'Ollama (les réponses arrivent en flux) : une réponse
        # lente mais qui avance ne coupe jamais, seul un Ollama bloqué ou mort fait échouer.
        self.timeout = int(conf.get("timeout_s", 1800))
        # Dossier où chaque réponse est gardée : si le traitement s'arrête (PC éteint, Ollama
        # planté), la relance reprend là où il s'était arrêté au lieu de tout refaire.
        self.cache: Path | None = None
        # Modèle capable de « réfléchir » avant de répondre (vu par verifier()) : on le lui interdit.
        self.reflechit = False

    def verifier(self):
        """Vérifie qu'Ollama tourne (le lance sinon), que le modèle est installé, et le charge."""
        self._demarrer()
        noms = [m["name"] for m in requests.get(f"{self.url}/api/tags", timeout=10).json().get("models", [])]
        if self.modele not in noms and f"{self.modele}:latest" not in noms:
            raise SystemExit(f"Modèle Ollama « {self.modele} » absent. Installés : {', '.join(noms)}\n"
                             f"Installe-le avec : ollama pull {self.modele}")
        try:
            caps = requests.post(f"{self.url}/api/show", json={"model": self.modele}, timeout=10).json()
            self.reflechit = "thinking" in (caps.get("capabilities") or [])
        except (requests.RequestException, ValueError):
            pass
        print("Chargement du modèle en mémoire (peut prendre quelques minutes si la RAM est juste)…")
        debut = time.monotonic()
        requests.post(f"{self.url}/api/generate", json={"model": self.modele, "keep_alive": GARDER},
                      timeout=(10, max(self.timeout, 1800))).raise_for_status()
        print(f"Modèle prêt ({time.monotonic() - debut:.0f} s).")

    def _demarrer(self):
        if self._en_ligne():
            return
        # juste après l'installation, Ollama n'est pas encore dans le PATH d'Amphi
        ici = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
        exe = shutil.which("ollama") or (str(ici) if ici.exists() else None)
        if not exe:
            raise SystemExit("Ollama n'est pas installé ou pas dans le PATH.")
        print("Démarrage d'Ollama…")
        env = dict(os.environ)
        env.update({k: v for k, v in REGLAGES_OLLAMA.items() if k not in env})
        subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for _ in range(30):
            time.sleep(1)
            if self._en_ligne():
                return
        raise SystemExit(f"Impossible de joindre Ollama sur {self.url}.")

    def _en_ligne(self) -> bool:
        try:
            requests.get(f"{self.url}/api/version", timeout=3)
            return True
        except requests.RequestException:
            return False

    def _fichier_cache(self, systeme: str, utilisateur: str, json_mode: bool | dict) -> Path | None:
        if self.cache is None:
            return None
        cle = json.dumps([self.modele, self.options, systeme, utilisateur, json_mode], ensure_ascii=False)
        return self.cache / (hashlib.sha1(cle.encode("utf-8")).hexdigest()[:20] + ".txt")

    def chat(self, systeme: str, utilisateur: str, json_mode: bool | dict = False) -> str:
        f = self._fichier_cache(systeme, utilisateur, json_mode)
        if f is not None and f.exists():
            return f.read_text(encoding="utf-8")
        corps = {
            "model": self.modele,
            "messages": [{"role": "system", "content": systeme}, {"role": "user", "content": utilisateur}],
            "stream": True,
            "keep_alive": GARDER,
            "options": self.options,
        }
        if json_mode:
            # un schéma oblige le modèle à remplir exactement les champs demandés
            corps["format"] = json_mode if isinstance(json_mode, dict) else "json"
        if self.reflechit:
            corps["think"] = False  # Gemma 4, Qwen 3… : pas de « réflexion » cachée, bien plus rapide
        for essai in range(1, ESSAIS_RESEAU + 1):
            try:
                texte = self._flux(corps)
                break
            except (requests.ConnectionError, requests.Timeout) as e:
                if essai == ESSAIS_RESEAU:
                    raise SystemExit(f"Ollama ne répond plus après {ESSAIS_RESEAU} essais ({type(e).__name__}). "
                                     "Les parties déjà faites sont gardées : relance pour reprendre.")
                print(f"  ⚠ Ollama ne répond pas ({type(e).__name__}), nouvel essai {essai + 1}/{ESSAIS_RESEAU}…")
                time.sleep(5)
                self._demarrer()
        if f is not None:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(texte, encoding="utf-8")
        return texte

    def _flux(self, corps: dict) -> str:
        morceaux: list[str] = []
        with requests.post(f"{self.url}/api/chat", json=corps, stream=True, timeout=(10, self.timeout)) as r:
            r.raise_for_status()
            for ligne in r.iter_lines():
                if not ligne:
                    continue
                d = json.loads(ligne)
                if d.get("error"):
                    raise SystemExit(f"Erreur Ollama : {d['error']}")
                morceaux.append(d.get("message", {}).get("content", ""))
                if d.get("done"):
                    break
        return "".join(morceaux).strip()

    def json(self, systeme: str, utilisateur: str, essais: int = 2, schema: dict | None = None) -> dict:
        mode = schema or True
        for _ in range(essais):
            brut = self.chat(systeme, utilisateur, json_mode=mode)
            try:
                return json.loads(brut)
            except json.JSONDecodeError:
                m = re.search(r"\{.*\}", brut, re.S)
                if m:
                    try:
                        return json.loads(m.group(0))
                    except json.JSONDecodeError:
                        pass
            # réponse illisible : on l'oublie pour que l'essai suivant redemande vraiment
            f = self._fichier_cache(systeme, utilisateur, mode)
            if f is not None:
                f.unlink(missing_ok=True)
        return {}

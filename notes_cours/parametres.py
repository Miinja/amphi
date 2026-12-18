"""Fenêtre « Paramètres » d'Amphi : modèles, options et consignes données au LLM.

Les choix sont écrits dans reglages.yaml (à côté de config.yaml, hors Git) : seulement ce qui
diffère de config.yaml. Ils s'appliquent au prochain enregistrement ou traitement.
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk

import requests

from . import prompts
from .i18n import LANGUES, LANGUES_COURS, langue, langue_systeme, t
from .config import Config
from .fenetre import (ACCENT, BORD, CARTE, CARTE2, DISCRET, FOND, POLICE, TEXTE, TITRE, Bouton, carte)

MODELES_WHISPER = ["large-v3-turbo", "large-v3", "medium", "small"]
CONTEXTES = ["4096", "8192", "16384"]
CONSEILS_LLM = ["gemma4:e2b", "qwen2.5:7b-instruct-q4_K_M", "qwen2.5:3b-instruct-q4_K_M"]


def _style():
    s = ttk.Style()
    try:
        s.theme_use("clam")
    except tk.TclError:
        pass
    s.configure("Amphi.TCombobox", fieldbackground=CARTE2, background=CARTE2, foreground=TEXTE,
                arrowcolor=TEXTE, bordercolor=BORD, lightcolor=CARTE2, darkcolor=CARTE2, padding=4)
    s.map("Amphi.TCombobox", fieldbackground=[("readonly", CARTE2)], foreground=[("readonly", TEXTE)],
          selectbackground=[("readonly", CARTE2)], selectforeground=[("readonly", TEXTE)])


class Parametres(tk.Toplevel):
    def __init__(self, maitre, conf: Config, apres=None):
        super().__init__(maitre)
        self.conf, self.apres = conf, apres
        self.title(t("Paramètres — Amphi"))
        self.configure(bg=FOND)
        self.geometry("780x840")
        self.minsize(700, 720)
        self.transient(maitre)
        _style()
        self.option_add("*TCombobox*Listbox.background", CARTE2)
        self.option_add("*TCombobox*Listbox.foreground", TEXTE)
        self.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.option_add("*TCombobox*Listbox.font", (POLICE, 10))

        w, o, b = conf.whisper, conf.ollama, conf.brut
        self.v = {
            "moteur": tk.StringVar(value=w.get("moteur", "whisper")),
            "modele": tk.StringVar(value=w.get("modele", "large-v3")),
            "modele_direct": tk.StringVar(value=w.get("modele_direct", "large-v3-turbo")),
            "direct": tk.BooleanVar(value=w.get("direct", True) is not False),
            "chiffres": tk.BooleanVar(value=bool(w.get("nombres_en_chiffres", True))),
            "repli": tk.BooleanVar(value=bool(w.get("parakeet_repli", True))),
            "llm": tk.StringVar(value=o["modele"]),
            "temperature": tk.StringVar(value=str(o["temperature"])),
            "num_ctx": tk.StringVar(value=str(o["num_ctx"])),
            "budget": tk.StringVar(value=str(o["budget_caracteres"])),
            "auto": tk.BooleanVar(value=bool((b.get("enregistrement") or {}).get("auto", True))),
            "notion": tk.BooleanVar(value=(b.get("notion") or {}).get("actif", True) is not False),
            "images": tk.BooleanVar(value=(b.get("images") or {}).get("actif", True) is not False),
            "opus": tk.BooleanVar(value=(b.get("audio") or {}).get("compression", "opus") == "opus"),
            "langue": tk.StringVar(value=LANGUES.get(langue(), "English")),
            "langue_cours": tk.StringVar(value=LANGUES_COURS.get(conf.langue_cours, conf.langue_cours)),
            "ical": tk.StringVar(value=conf.planning_url or ""),
            "notion_token": tk.StringVar(value=str((b.get("notion") or {}).get("token") or "")),
            "notion_page": tk.StringVar(value=str((b.get("notion") or {}).get("page") or "")),
        }
        # matières : copie éditable (identifiant → réglages)
        self.matieres = {k: dict(v or {}) for k, v in (b.get("matieres") or {}).items()}
        self.racines = [str(r) for r in (b.get("racines") or [])]
        self.consignes = {k: prompts.get(k) for k in prompts.DEFAUTS}

        tk.Label(self, text=t("Paramètres"), bg=FOND, fg=TEXTE, font=(TITRE, 20, "bold")).pack(anchor="w", padx=24, pady=(18, 0))
        tk.Label(self, text=t("S'appliquent au prochain cours écouté ou au prochain traitement."), bg=FOND,
                 fg=DISCRET, font=(POLICE, 10)).pack(anchor="w", padx=24, pady=(0, 10))

        bas = tk.Frame(self, bg=FOND)
        bas.pack(fill="x", side="bottom", padx=24, pady=16)
        Bouton(bas, t("Enregistrer"), self.enregistrer, principal=True).pack(side="right")
        Bouton(bas, t("Annuler"), self.destroy).pack(side="right", padx=8)
        self.msg = tk.Label(bas, text="", bg=FOND, fg=DISCRET, font=(POLICE, 10))
        self.msg.pack(side="left")
        onglets = tk.Frame(self, bg=FOND)
        onglets.pack(fill="x", padx=24)
        self.corps = tk.Frame(self, bg=FOND)
        self.corps.pack(fill="both", expand=True, padx=24, pady=(10, 0))
        self.pages: dict[str, tk.Frame] = {}
        self.boutons_onglets: dict[str, tk.Label] = {}
        for nom, faire in (("matieres", self._page_matieres), ("transcription", self._page_transcription),
                           ("redaction", self._page_redaction), ("connexions", self._page_connexions),
                           ("options", self._page_options), ("consignes", self._page_consignes)):
            p = tk.Frame(self.corps, bg=FOND)
            faire(p)
            self.pages[nom] = p
            libelle = {"matieres": t("Matières"), "transcription": t("Transcription"), "redaction": t("Rédaction"),
                       "connexions": t("Connexions"), "options": t("Options"), "consignes": t("Consignes")}[nom]
            lbl = tk.Label(onglets, text=libelle, bg=FOND, fg=DISCRET, font=(POLICE, 11, "bold"), padx=12, pady=6,
                           cursor="hand2")
            lbl.pack(side="left")
            lbl.bind("<Button-1>", lambda e, n=nom: self.montrer(n))
            self.boutons_onglets[nom] = lbl
        tk.Frame(self, bg=BORD, height=1).place(in_=onglets, relx=0, rely=1, relwidth=1)

        self.montrer("matieres" if not self.matieres else "transcription")
        self._maj()
        self.bind("<Escape>", lambda e: self.destroy())
        self.focus_set()

    # -- éléments communs ----------------------------------------------------
    def montrer(self, nom: str):
        for n, p in self.pages.items():
            p.pack_forget()
            self.boutons_onglets[n].config(fg=DISCRET, bg=FOND)
        self.pages[nom].pack(fill="both", expand=True)
        self.boutons_onglets[nom].config(fg=TEXTE, bg=CARTE2)

    def _bloc(self, parent, titre: str, aide: str | None = None) -> tk.Frame:
        c = carte(parent)
        c.pack(fill="x", pady=(0, 12))
        tk.Label(c, text=titre, bg=CARTE, fg=TEXTE, font=(TITRE, 12, "bold")).pack(anchor="w", padx=16, pady=(12, 2))
        if aide:
            tk.Label(c, text=aide, bg=CARTE, fg=DISCRET, font=(POLICE, 9), justify="left",
                     wraplength=680).pack(anchor="w", padx=16)
        f = tk.Frame(c, bg=CARTE)
        f.pack(fill="x", padx=16, pady=(6, 12))
        return f

    def _choix(self, parent, var, valeur, texte, aide=None):
        tk.Radiobutton(parent, text=texte, variable=var, value=valeur, bg=CARTE, fg=TEXTE, selectcolor=CARTE2,
                       activebackground=CARTE, activeforeground=TEXTE, font=(POLICE, 10, "bold"),
                       anchor="w", command=self._maj).pack(anchor="w")
        if aide:
            tk.Label(parent, text=aide, bg=CARTE, fg=DISCRET, font=(POLICE, 9), justify="left",
                     wraplength=560).pack(anchor="w", padx=(26, 0), pady=(0, 6))

    def _case(self, parent, var, texte, aide=None):
        tk.Checkbutton(parent, text=texte, variable=var, bg=CARTE, fg=TEXTE, selectcolor=CARTE2,
                       activebackground=CARTE, activeforeground=TEXTE, font=(POLICE, 10), anchor="w",
                       command=self._maj).pack(anchor="w")
        if aide:
            tk.Label(parent, text=aide, bg=CARTE, fg=DISCRET, font=(POLICE, 9), justify="left",
                     wraplength=560).pack(anchor="w", padx=(26, 0), pady=(0, 6))

    def _champ(self, parent, var, texte, largeur=44, cache=False):
        ligne = tk.Frame(parent, bg=CARTE)
        ligne.pack(fill="x", pady=3)
        tk.Label(ligne, text=texte, bg=CARTE, fg=TEXTE, font=(POLICE, 10), width=22, anchor="w").pack(side="left")
        e = tk.Entry(ligne, textvariable=var, bg=CARTE2, fg=TEXTE, insertbackground=TEXTE, relief="flat",
                     font=(POLICE, 10), width=largeur, show="•" if cache else "")
        e.pack(side="left", fill="x", expand=True, ipady=4)
        return e

    def _liste(self, parent, var, valeurs, texte, largeur=28, editable=False):
        ligne = tk.Frame(parent, bg=CARTE)
        ligne.pack(fill="x", pady=3)
        tk.Label(ligne, text=texte, bg=CARTE, fg=TEXTE, font=(POLICE, 10), width=26, anchor="w").pack(side="left")
        cb = ttk.Combobox(ligne, textvariable=var, values=valeurs, width=largeur, style="Amphi.TCombobox",
                          state="normal" if editable else "readonly", font=(POLICE, 10))
        cb.pack(side="left")
        return cb

    # -- pages ---------------------------------------------------------------
    def _page_transcription(self, p):
        f = self._bloc(p, t("Langue des cours par défaut"),
                       t("Utilisée pour une matière sans langue choisie, et quand Amphi ne reconnaît pas le cours."))
        self._liste(f, self.v["langue_cours"], list(LANGUES_COURS.values()), t("Langue parlée pendant le cours"),
                    largeur=16)
        f = self._bloc(p, t("Moteur de transcription"))
        self._choix(f, self.v["moteur"], "parakeet", t("Parakeet (NVIDIA) — rapide"),
                    t("≈ 11 min pour 1 h 20 de cours sur ce PC. Suit le cours en direct sans peine. Se trompe plus "
                    "sur les termes techniques, mais le modèle de rédaction les corrige avec les slides."))
        self._choix(f, self.v["moteur"], "whisper", t("Whisper (OpenAI) — plus précis"),
                    t("Utilise le vocabulaire des slides. Environ 6 fois plus lent que Parakeet : en direct, "
                    "il a du mal à suivre le rythme du cours."))
        f = self._bloc(p, t("Modèles Whisper"), t("Plus gros = plus précis mais plus lent."))
        self.bloc_whisper = f.master
        self._liste(f, self.v["modele"], MODELES_WHISPER, t("Après le cours"))
        self._liste(f, self.v["modele_direct"], MODELES_WHISPER, t("En direct"))
        f = self._bloc(p, t("Parakeet"))
        self.bloc_parakeet = f.master
        self._case(f, self.v["chiffres"], t("Écrire les nombres en chiffres"),
                   t("« deux mille vingt » → « 2020 », « cinquante pour cent » → « 50 % »."))
        self._case(f, self.v["repli"], t("Refaire avec Whisper les passages sortis dans une autre langue"),
                   t("Sur un passage flou, Parakeet part parfois en anglais : Whisper le refait en français "
                   "(après Parakeet, jamais les deux en mémoire), ou le supprime s'il n'y entend rien de "
                   "clair. Décoché : ces passages sont simplement supprimés."))
        f = self._bloc(p, t("Pendant le cours"))
        self.bloc_direct = f.master
        self._case(f, self.v["direct"], t("Transcrire en direct pendant l'écoute"),
                   t("À la fin du cours, il ne reste plus que la rédaction des notes."))

    def _page_redaction(self, p):
        f = self._bloc(p, t("Modèle de rédaction (Ollama)"),
                       t("Gemma 4 E2B : ≈ 1 min par partie, 1 Go de RAM. Qwen 2.5 7B : ≈ 4-5 min par partie, "
                       "5 Go de RAM."))
        self.cb_llm = self._liste(f, self.v["llm"], CONSEILS_LLM, t("Modèle"), largeur=34, editable=True)
        self.info_llm = tk.Label(f, text=t("Recherche des modèles installés…"), bg=CARTE, fg=DISCRET,
                                 font=(POLICE, 9), justify="left", wraplength=560)
        self.info_llm.pack(anchor="w", pady=(4, 0))
        self.v["llm"].trace_add("write", lambda *_: self._maj_llm())
        threading.Thread(target=self._chercher_modeles, daemon=True).start()

        f = self._bloc(p, t("Réglages avancés"))
        self._liste(f, self.v["temperature"], ["0", "0.1", "0.2", "0.3", "0.5", "0.7"],
                    t("Température (créativité)"), largeur=8, editable=True)
        self._liste(f, self.v["num_ctx"], CONTEXTES, t("Contexte (jetons)"), largeur=8, editable=True)
        self._liste(f, self.v["budget"], ["6000", "9000", "12000"], t("Texte envoyé par appel"), largeur=8,
                    editable=True)
        tk.Label(f, text=t("Température basse = notes fidèles au cours. Plus de contexte = plus de RAM."),
                 bg=CARTE, fg=DISCRET, font=(POLICE, 9)).pack(anchor="w", pady=(4, 0))

    def _page_options(self, p):
        f = self._bloc(p, t("Langue"), t("Redémarre Amphi pour changer la langue de la fenêtre. Les notes suivantes "
                                         "seront écrites dans cette langue."))
        self._liste(f, self.v["langue"], list(LANGUES.values()), t("Langue de l'application et des notes"), largeur=16)
        f = self._bloc(p, t("Enregistrement"))
        self._case(f, self.v["auto"], t("Enregistrer automatiquement quand un cours du planning commence"),
                   t("Compte à rebours de 30 s (annulable) si Amphi est ouvert."))
        f = self._bloc(p, t("Après les notes"))
        self._case(f, self.v["opus"], t("Compresser l'audio en Opus (≈ 10 fois plus petit)"))

    def _page_connexions(self, p):
        f = self._bloc(p, t("Emploi du temps"), t("Lien iCal de ton emploi du temps (NetYParéo, ADE, Google Agenda…). "
                                                 "Amphi reconnaît alors le cours tout seul."))
        self._champ(f, self.v["ical"], t("Lien iCal"), cache=True)
        f = self._bloc(p, "Notion", t("Clé de l'intégration (notion.so/my-integrations) et lien de la page partagée "
                                      "avec elle."))
        self._case(f, self.v["notion"], t("Envoyer les notes dans Notion"))
        self._champ(f, self.v["notion_token"], t("Clé (ntn_…)"), cache=True)
        self._champ(f, self.v["notion_page"], t("Page"))
        f = self._bloc(p, "Wikipedia")
        self._case(f, self.v["images"], t("Illustrer les personnes et les œuvres citées"),
                   t("Image et lien trouvés sur Wikipédia. Seuls les noms cités sont envoyés, pas tes notes."))
        tk.Label(p, text=t("Ces réglages restent sur ton PC (reglages.yaml)."), bg=FOND, fg=DISCRET,
                 font=(POLICE, 9)).pack(anchor="w")

    def _page_matieres(self, p):
        f = self._bloc(p, t("Tes matières"), t("Une matière par cours : Amphi la reconnaît dans ton emploi du temps "
                                                 "grâce à son code."))
        cols = tk.Frame(f, bg=CARTE)
        cols.pack(fill="x")
        gauche = tk.Frame(cols, bg=CARTE)
        gauche.pack(side="left", fill="y", padx=(0, 14))
        self.lst = tk.Listbox(gauche, height=11, width=22, bg=CARTE2, fg=TEXTE, selectbackground=ACCENT,
                              relief="flat", highlightthickness=0, font=(POLICE, 10), activestyle="none",
                              exportselection=False)
        self.lst.pack(fill="y", expand=True)
        Bouton(gauche, t("Nouvelle matière"), self._nouvelle_matiere, petit=True).pack(fill="x", pady=(6, 0))
        Bouton(gauche, t("Supprimer"), self._supprimer_matiere, petit=True).pack(fill="x", pady=(4, 0))
        droite = tk.Frame(cols, bg=CARTE)
        droite.pack(side="left", fill="both", expand=True)
        self.vm = {k: tk.StringVar() for k in ("cle", "nom", "codes", "dossiers", "vocabulaire", "langue")}
        self._champ(droite, self.vm["cle"], t("Identifiant"), largeur=30)
        self._champ(droite, self.vm["nom"], t("Nom"), largeur=30)
        self._champ(droite, self.vm["codes"], t("Codes (emploi du temps)"), largeur=30)
        self._champ(droite, self.vm["dossiers"], t("Dossiers des supports"), largeur=30)
        self._champ(droite, self.vm["vocabulaire"], t("Vocabulaire"), largeur=30)
        self._liste(droite, self.vm["langue"], list(LANGUES_COURS.values()), t("Langue du cours"), largeur=16)
        tk.Label(droite, text=t("Séparés par des virgules. Le vocabulaire aide à corriger les termes mal transcrits."),
                 bg=CARTE, fg=DISCRET, font=(POLICE, 9), wraplength=420, justify="left").pack(anchor="w", pady=(4, 0))
        self.lst.bind("<<ListboxSelect>>", lambda e: self._choisir_matiere())
        self.cle_courante = None

        f = self._bloc(p, t("Dossiers où chercher les supports"),
                       t("Un dossier par ligne, par exemple ton OneDrive où arrivent les fichiers Teams."))
        self.txt_racines = tk.Text(f, height=4, wrap="none", bg=CARTE2, fg=TEXTE, insertbackground=TEXTE, relief="flat",
                                   font=(POLICE, 10), padx=8, pady=6)
        self.txt_racines.pack(fill="x")
        self.txt_racines.insert("1.0", "\n".join(self.racines))
        self._lister_matieres()

    # -- matières ------------------------------------------------------------
    def _lister_matieres(self, choisir: str | None = None):
        self.lst.delete(0, "end")
        cles = list(self.matieres)
        for k in cles:
            self.lst.insert("end", self.matieres[k].get("nom") or k)
        if cles:
            i = cles.index(choisir) if choisir in cles else 0
            self.lst.selection_set(i)
            self._choisir_matiere(garder=False)

    def _garder_matiere(self) -> bool:
        """Recopie le formulaire dans la matière affichée. Faux si l'identifiant n'est pas valable."""
        import re
        k = self.cle_courante
        if k is None or k not in self.matieres:
            return True
        cle = self.vm["cle"].get().strip()
        if not re.fullmatch(r"[\w-]+", cle):
            self.msg.config(text=t("L'identifiant ne peut contenir que des lettres, chiffres et tirets."), fg="#ff453a")
            return False
        if cle != k and cle in self.matieres:
            self.msg.config(text=t("Deux matières ont le même identifiant : {0}", cle), fg="#ff453a")
            return False
        liste = lambda v: [x.strip() for x in v.get().split(",") if x.strip()]
        noms_l = list(LANGUES_COURS.values())
        code_l = list(LANGUES_COURS)[noms_l.index(self.vm["langue"].get())] if self.vm["langue"].get() in noms_l else None
        m = dict(self.matieres.pop(k))
        m.update(nom=self.vm["nom"].get().strip() or cle, codes=liste(self.vm["codes"]),
                 dossiers=liste(self.vm["dossiers"]), vocabulaire=liste(self.vm["vocabulaire"]))
        m.pop("dossier", None)
        if code_l and (code_l != self.conf.langue_cours or "langue" in m):
            m["langue"] = code_l
        if not m["vocabulaire"]:
            m.pop("vocabulaire")
        # garde l'ordre de la liste
        ordre = list(self.matieres)
        pos = self._pos_courante if 0 <= self._pos_courante <= len(ordre) else len(ordre)
        items = list(self.matieres.items())
        items.insert(pos, (cle, m))
        self.matieres = dict(items)
        self.cle_courante = cle
        self.msg.config(text="")
        return True

    def _choisir_matiere(self, garder: bool = True):
        if garder and not self._garder_matiere():
            return
        sel = self.lst.curselection()
        if not sel:
            return
        cles = list(self.matieres)
        self._pos_courante = sel[0]
        k = cles[sel[0]]
        m = self.matieres[k]
        self.cle_courante = k
        dossiers = m.get("dossiers") or ([m["dossier"]] if m.get("dossier") else [])
        codes = m.get("codes") or []
        self.vm["cle"].set(k)
        self.vm["nom"].set(m.get("nom", k))
        self.vm["codes"].set(", ".join([codes] if isinstance(codes, str) else codes))
        self.vm["dossiers"].set(", ".join(dossiers))
        self.vm["vocabulaire"].set(", ".join(m.get("vocabulaire") or []))
        lc = m.get("langue") or self.conf.langue_cours
        self.vm["langue"].set(LANGUES_COURS.get(lc, lc))

    def _nouvelle_matiere(self):
        if not self._garder_matiere():
            return
        n, cle = 1, "matiere"
        while cle in self.matieres:
            n += 1
            cle = f"matiere{n}"
        self.matieres[cle] = {"nom": t("Nouvelle matière"), "codes": [], "dossiers": []}
        self.cle_courante = None
        self._lister_matieres(cle)

    def _supprimer_matiere(self):
        k = self.cle_courante
        if k in self.matieres:
            del self.matieres[k]
        self.cle_courante = None
        self._lister_matieres()
        if not self.matieres:
            for v in self.vm.values():
                v.set("")

    def _page_consignes(self, p):
        f = self._bloc(p, t("Consignes données au modèle de rédaction"),
                       t("Ce que le modèle doit écrire, en français. Le format de réponse est ajouté "
                       "automatiquement : inutile d'en parler."))
        noms = list(prompts.DEFAUTS)
        libelles = [t(prompts.LIBELLES[k]) for k in noms]
        self.var_consigne = tk.StringVar(value=libelles[0])
        cb = ttk.Combobox(f, textvariable=self.var_consigne, values=libelles, state="readonly",
                          style="Amphi.TCombobox", font=(POLICE, 10), width=52)
        cb.pack(anchor="w", pady=(0, 8))
        self.texte = tk.Text(f, height=12, wrap="word", bg=CARTE2, fg=TEXTE, insertbackground=TEXTE,
                             relief="flat", font=(POLICE, 10), padx=10, pady=8, highlightthickness=1,
                             highlightbackground=BORD, highlightcolor=ACCENT, undo=True)
        self.texte.pack(fill="both", expand=True)
        ligne = tk.Frame(f, bg=CARTE)
        ligne.pack(fill="x", pady=(8, 0))
        self.etat_consigne = tk.Label(ligne, text="", bg=CARTE, fg=DISCRET, font=(POLICE, 9))
        self.etat_consigne.pack(side="left")
        Bouton(ligne, t("Rétablir par défaut"), self._retablir, petit=True).pack(side="right")
        self.cle_consigne = noms[0]

        def changer(*_):
            self._garder_consigne()
            self.cle_consigne = noms[libelles.index(self.var_consigne.get())]
            self.texte.delete("1.0", "end")
            self.texte.insert("1.0", self.consignes[self.cle_consigne])
            self.texte.edit_reset()
            self._maj_consigne()
        self.var_consigne.trace_add("write", changer)
        self.texte.bind("<KeyRelease>", lambda e: (self._garder_consigne(), self._maj_consigne()))
        self.texte.insert("1.0", self.consignes[self.cle_consigne])
        self._maj_consigne()

    # -- logique -------------------------------------------------------------
    def _garder_consigne(self):
        if hasattr(self, "texte"):
            self.consignes[self.cle_consigne] = self.texte.get("1.0", "end").strip()

    def _maj_consigne(self):
        perso = self.consignes[self.cle_consigne] != prompts.DEFAUTS[self.cle_consigne]
        self.etat_consigne.config(text=t("Consigne modifiée") if perso else t("Consigne par défaut"),
                                  fg=ACCENT if perso else DISCRET)

    def _retablir(self):
        self.consignes[self.cle_consigne] = prompts.DEFAUTS[self.cle_consigne]
        self.texte.delete("1.0", "end")
        self.texte.insert("1.0", self.consignes[self.cle_consigne])
        self._maj_consigne()

    def _maj(self):
        """Seuls les réglages du moteur choisi sont affichés."""
        whisper = self.v["moteur"].get() == "whisper"
        montre, cache = (self.bloc_whisper, self.bloc_parakeet) if whisper else (self.bloc_parakeet, self.bloc_whisper)
        cache.pack_forget()
        montre.pack(fill="x", pady=(0, 12), before=self.bloc_direct)

    def _chercher_modeles(self):
        try:
            r = requests.get(f"{self.conf.ollama['url'].rstrip('/')}/api/tags", timeout=4)
            noms = [m["name"] for m in r.json().get("models", [])]
        except Exception:
            noms = None
        try:
            self.after(0, lambda: self._modeles_trouves(noms))
        except (RuntimeError, tk.TclError):
            pass

    def _modeles_trouves(self, noms):
        if not self.winfo_exists():
            return
        self.installes = noms
        if noms:
            self.cb_llm.config(values=list(dict.fromkeys(noms + CONSEILS_LLM)))
        self._maj_llm()

    def _maj_llm(self):
        noms = getattr(self, "installes", "?")
        m = self.v["llm"].get().strip()
        if noms == "?":
            return
        if noms is None:
            self.info_llm.config(text=t("Ollama n'est pas lancé : impossible de vérifier les modèles installés."),
                                 fg=DISCRET)
        elif m in noms or f"{m}:latest" in noms:
            self.info_llm.config(text=t("✓ Installé."), fg="#30d158")
        else:
            self.info_llm.config(text=t('Pas installé. Dans un terminal : ollama pull {0}', m), fg="#ffd60a")

    def _valeurs(self) -> dict:
        def nombre(cle, type_, defaut):
            try:
                return type_(self.v[cle].get().replace(",", "."))
            except ValueError:
                return defaut
        o = self.conf.ollama
        self._garder_consigne()
        return {
            "whisper": {"moteur": self.v["moteur"].get(), "modele": self.v["modele"].get(),
                        "modele_direct": self.v["modele_direct"].get(), "direct": self.v["direct"].get(),
                        "nombres_en_chiffres": self.v["chiffres"].get(), "parakeet_repli": self.v["repli"].get()},
            "ollama": {"modele": self.v["llm"].get().strip() or o["modele"],
                       "temperature": max(0.0, min(2.0, nombre("temperature", float, o["temperature"]))),
                       "num_ctx": max(2048, nombre("num_ctx", int, o["num_ctx"])),
                       "budget_caracteres": max(2000, nombre("budget", int, o["budget_caracteres"]))},
            "enregistrement": {"auto": self.v["auto"].get()},
            "notion": {"actif": self.v["notion"].get()},
            "images": {"actif": self.v["images"].get()},
            "audio": {"compression": "opus" if self.v["opus"].get() else "aucune"},
            "prompts": dict(self.consignes),
            "langue": {"": list(LANGUES)[list(LANGUES.values()).index(self.v["langue"].get())]},
            "langue_cours": {"": list(LANGUES_COURS)[list(LANGUES_COURS.values()).index(self.v["langue_cours"].get())]},
            "planning": {"ical_url": self.v["ical"].get().strip()},
            "notion_cles": {"token": self.v["notion_token"].get().strip(), "page": self.v["notion_page"].get().strip()},
        }

    def enregistrer(self):
        if not self._garder_matiere():
            self.montrer("matieres")
            return
        # référence : config.yaml (+ config.local.yaml) sans les Paramètres ; on n'écrit que les différences
        base = Config(self.conf.chemin, avec_reglages=False)
        ref = {"whisper": base.whisper, "ollama": base.ollama,
               "langue": {"": base.brut.get("langue") or langue_systeme()}, "langue_cours": {"": base.langue_cours},
               "planning": {"ical_url": base.planning_url or ""},
               "notion_cles": {k: str((base.brut.get("notion") or {}).get(k) or "") for k in ("token", "page")},
               "enregistrement": {"auto": True, **(base.brut.get("enregistrement") or {})},
               "notion": {"actif": True, **(base.brut.get("notion") or {})},
               "images": {"actif": True, **(base.brut.get("images") or {})},
               "audio": {"compression": "opus", **(base.brut.get("audio") or {})},
               "prompts": prompts.DEFAUTS}
        diff: dict = {}
        for section, vals in self._valeurs().items():
            d = {k: v for k, v in vals.items() if ref[section].get(k) != v}
            if d:
                diff[section] = d
        # valeurs simples et clés Notion rangées comme dans config.yaml
        for k in ("langue", "langue_cours"):
            if k in diff:
                diff[k] = diff[k][""]
        if "notion_cles" in diff:
            diff.setdefault("notion", {}).update(diff.pop("notion_cles"))
        racines = [l.strip() for l in self.txt_racines.get("1.0", "end").splitlines() if l.strip()]
        if racines != [str(r) for r in (base.brut.get("racines") or [])]:
            diff["racines"] = racines
        if self.matieres != (base.brut.get("matieres") or {}):
            diff["matieres"] = self.matieres
        try:
            self.conf.enregistrer_reglages(diff)
        except OSError as e:
            self.msg.config(text=t("Impossible d'enregistrer : {0}", e), fg="#ff453a")
            return
        if self.apres:
            self.apres()
        self.destroy()

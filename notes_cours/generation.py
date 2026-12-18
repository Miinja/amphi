"""Génération de notes.md : partie par partie avec le LLM local, puis synthèse finale.

Garde-fous contre l'invention :
  - le LLM ne reçoit que le texte du support et la transcription de la partie ;
  - chaque phrase produite est vérifiée : ses mots porteurs de sens doivent se retrouver
    dans le texte source, sinon elle est écartée ;
  - les horodatages ne viennent jamais du LLM : ils sont recalculés sur la transcription ;
  - « pas dans le support » est décidé par comparaison avec le texte du support, pas par le LLM.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from .alignement import Partie
from .insistance import Insistance
from . import prompts
from .i18n import langue_notes, tn
from .llm import Ollama
from .progression import signal
from .texte import couverture as _couverture, hms, jetons, sans_accents

SEUIL_ANCRAGE = 0.6        # part minimale des mots d'une phrase présents dans la source
SEUIL_QUESTION = 0.5
SEUIL_DANS_SUPPORT = 0.45  # en dessous : l'idée n'est pas dans le support
MAX_INSISTANCES = 25
_ancrage = True


def ancrage(actif: bool):
    """Notes écrites dans une autre langue que le cours : leurs mots ne peuvent pas se retrouver dans
    l'audio, la vérification phrase par phrase est alors coupée."""
    global _ancrage
    _ancrage = actif


def couverture(affirmation: str, source) -> float:
    return _couverture(affirmation, source) if _ancrage else 1.0

MAX_QUESTIONS = 12

TEXTE = {"type": "string"}
LISTE = {"type": "array", "items": TEXTE}
# Champs communs à chaque partie, imposés au modèle (sortie structurée d'Ollama)
CHAMPS = {
    "definitions": {"type": "array", "items": {"type": "object", "required": ["terme", "definition"],
                                               "properties": {"terme": TEXTE, "definition": TEXTE}}},
    "notes": LISTE,
    "exemples": LISTE,
    "questions": LISTE,
    "noms_cites": {"type": "array", "items": {"type": "object", "required": ["nom", "type"], "properties": {
        "nom": TEXTE, "type": {"type": "string", "enum": ["personne", "autre"]}}}},
}
def consigne_noms_cites() -> str:
    return (tn("les noms propres CÉLÈBRES cités comme exemple ou référence : artiste, inventeur, scientifique, œuvre, "
              "monument, invention, entreprise, organisme connu (nom complet, type « personne » ou « autre »). Ni le "
              "prof, ni des élèves, ni des prénoms seuls, ni des mots courants. Liste vide s'il n'y en a pas"))


def schema(**champs) -> dict:
    return {"type": "object", "properties": champs, "required": list(champs)}


@dataclass
class Puce:
    texte: str
    t: float | None = None
    dans_support: bool = True


@dataclass
class NotesPartie:
    partie: Partie
    titre: str
    resume_support: str = ""
    oral: list[Puce] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    definitions: list[tuple[str, str]] = field(default_factory=list)
    exemples: list[str] = field(default_factory=list)
    cites: list[tuple[str, bool]] = field(default_factory=list)  # (nom, est-ce une personne ?)
    images: list = field(default_factory=list)                   # illustrations.Illustration


# ---------------------------------------------------------------------------
# Utilitaires
# ---------------------------------------------------------------------------

def lignes_oral(segments: list[dict], pas: float = 20.0) -> list[tuple[float, str]]:
    """Regroupe les segments en lignes horodatées d'environ 20 s (moins de jetons, garde le temps)."""
    out, cur, t0 = [], [], None
    for s in segments:
        if t0 is None:
            t0 = s["debut"]
        cur.append(s["texte"])
        if s["fin"] - t0 >= pas:
            out.append((t0, " ".join(cur)))
            cur, t0 = [], None
    if cur:
        out.append((t0, " ".join(cur)))
    return out


def decouper(lignes: list[tuple[float, str]], budget: int) -> list[list[tuple[float, str]]]:
    blocs, cur, taille = [], [], 0
    for l in lignes:
        n = len(l[1]) + 12
        if cur and taille + n > budget:
            blocs.append(cur)
            cur, taille = [], 0
        cur.append(l)
        taille += n
    if cur:
        blocs.append(cur)
    return blocs


def tronquer(texte: str, n: int) -> str:
    return texte if len(texte) <= n else texte[:n].rsplit(" ", 1)[0] + tn(" […]")


def propre(x) -> str:
    """Texte du modèle sur une ligne, sans restes de LaTeX (« $\\neq$ » arrive coupé en « $⏎eq$ »)."""
    t = re.sub(r"\$\s*\\?n?eq\s*\$", "≠", str(x))
    t = re.sub(r"\$\s*\\?(?:right|r)?arrow\s*\$", "→", t)
    return re.sub(r"\s+", " ", t).strip()


def liste_str(v) -> list[str]:
    if isinstance(v, str):
        v = [v]
    out = []
    for x in v or []:
        if isinstance(x, dict):
            x = x.get("texte") or x.get("text") or x.get("point") or next(iter(x.values()), "")
        x = propre(x).strip(" -•*")
        # un nom de champ recraché tel quel (« questions_revision_1_3_… ») : pas une phrase
        if x and not (" " not in x and "_" in x):
            out.append(x)
    return out


def ancrer(phrases: list[str], source: set[str], seuil: float) -> list[str]:
    return [p for p in phrases if couverture(p, source) >= seuil]


def ancrer_resume(resume: str, source: set[str]) -> str:
    phrases = re.split(r"(?<=[.!?])\s+", resume.strip())
    return " ".join(p for p in phrases if p and couverture(p, source) >= SEUIL_ANCRAGE)


_AUTEUR = re.compile(
    r"^(?:le |la |un )?(?:prof(?:esseur)?|enseignante?|intervenante?|cours)\b[^,:]{0,12}?\s"
    r"(?:explique|dit|précise|indique|rappelle|souligne|insiste|mentionne|aborde|présente|montre)\s*"
    r"(?:que |qu'|sur le fait que |:)?\s*", re.I)


_AUTEUR_EN = re.compile(
    r"^(?:the )?(?:teacher|professor|lecturer|instructor|class)\b[^,:]{0,12}?\s"
    r"(?:explains|says|states|notes|mentions|points out|stresses|emphasizes|presents|shows)\s*(?:that |:)?\s*", re.I)


def sans_auteur(phrase: str) -> str:
    """« Le professeur explique que X » → « X » : dans ses notes, un étudiant écrit X."""
    p = _AUTEUR_EN.sub("", _AUTEUR.sub("", phrase)).strip()
    return p[:1].upper() + p[1:] if p else phrase


def noms_cites(v, source: str) -> list[tuple[str, bool]]:
    """Noms propres que le modèle a relevés ET qui sont vraiment dans la transcription ou le support."""
    norm = lambda t: " " + re.sub(r"[\W_]+", " ", sans_accents(t.lower())).strip() + " "
    src, out = norm(source), []
    for x in v or []:
        if not isinstance(x, dict):
            continue
        nom, personne = str(x.get("nom", "")).strip(" .,«»\""), x.get("type") == "personne"
        if not nom or not nom[:1].isupper() or norm(nom) not in src:
            continue
        if personne and " " not in nom and len(nom) < 5:  # prénom seul : sûrement quelqu'un de la classe
            continue
        out.append((nom, personne))
    return out


def horodater(phrase: str, lignes: list[tuple[float, str]]) -> float | None:
    j = set(jetons(phrase))
    if not j or not lignes:
        return None
    meilleur = max(lignes, key=lambda l: len(j & set(jetons(l[1]))))
    return meilleur[0]


def deja_dit(phrase: str, autre: str) -> bool:
    """La phrase n'apporte presque aucun mot nouveau par rapport à l'autre."""
    j = set(jetons(phrase))
    return bool(j) and len(j & set(jetons(autre))) / len(j) >= 0.75


def dedoublonner_puces(puces: list[Puce]) -> list[Puce]:
    out: list[Puce] = []
    for p in puces:
        jp = set(jetons(p.texte))
        if any(jp and len(jp & set(jetons(o.texte))) / len(jp | set(jetons(o.texte))) > 0.6 for o in out):
            continue
        out.append(p)
    return out


def dedoublonner(textes: list[str]) -> list[str]:
    return [p.texte for p in dedoublonner_puces([Puce(t) for t in textes])]


# ---------------------------------------------------------------------------
# Génération
# ---------------------------------------------------------------------------

def generer_partie(llm: Ollama, partie: Partie, budget: int, jetons_support_total: set[str],
                   avec_support: bool, n: int, total: int, matiere: str = "",
                   vocabulaire: list[str] = ()) -> NotesPartie:
    titre = partie.titre
    print(f"  Partie {n}/{total} : {tronquer(titre, 70)}")
    signal("partie", i=n, n=total, titre=titre)
    lignes = lignes_oral(partie.segments)
    np_ = NotesPartie(partie, titre)

    support = tronquer(partie.texte_support, int(budget * 0.4)) if avec_support else ""
    j_support = set(jetons(partie.texte_support))
    blocs = decouper(lignes, budget - len(support) - 800) if lignes else []

    if avec_support and not blocs:
        # Slides dont le prof n'a pas parlé : pas d'appel au LLM (environ 4 min de calcul sur ce PC
        # pour résumer ce que le support montre déjà) : on liste leurs titres.
        titres = list(dict.fromkeys(s.titre.strip() for s in partie.sections if s.titre.strip()))
        if titres:
            plus = f" (+{len(titres) - 8})" if len(titres) > 8 else ""
            np_.resume_support = tn("Non commenté à l'oral. Slides : ") + " · ".join(titres[:8]) + plus + "."
        return np_

    # Le support n'est envoyé en entier qu'avec le 1er bloc d'oral ; pour les suivants, ses titres
    # suffisent pour ne pas le répéter, et le modèle a beaucoup moins de texte à relire.
    titres_support = tronquer("\n".join(dict.fromkeys(f"- {s.titre}" for s in partie.sections)),
                              int(budget * 0.1))

    questions: list[str] = []
    for k, bloc in enumerate(blocs):
        oral = "\n".join(f"[{hms(t)}] {txt}" for t, txt in bloc)
        j_oral = set(jetons(oral))
        taches, champs = [], {}
        if k == 0 and not avec_support:
            taches.append(tn('"titre" : le sujet de cette partie, en 2 à 7 mots'))
            champs["titre"] = TEXTE
        if k == 0 and avec_support:
            taches.append(f'"resume_support" : {prompts.get("resume_support")}')
            champs["resume_support"] = TEXTE
        taches += [
            f'"definitions" : {prompts.get("definitions")}',
            f'"notes" : {prompts.get("apports_oral" if avec_support else "apports_oral_sans_support")}',
            f'"exemples" : {prompts.get("exemples")}',
            f'"questions" : {prompts.get("questions")}',
            f'"noms_cites" : {consigne_noms_cites()}',
        ]
        champs.update(CHAMPS)
        consigne = (
            (tn('MATIÈRE : {0}. Les mots bizarres de la transcription sont souvent des termes de cette matière mal entendus : écris le bon terme si tu le reconnais, sinon laisse le passage de côté.\n\n', matiere)
             if matiere else "")
            + (tn('TERMES DE LA MATIÈRE, à reconnaître même déformés : {0}.\n\n', ', '.join(vocabulaire)) if vocabulaire else "")
            + (tn('SUPPORT DU PROF (slides/pages) :\n{0}\n\n', support) if support and k == 0 else "")
            + (tn('TITRES DES SLIDES DE CETTE PARTIE (support déjà résumé) :\n{0}\n\n', titres_support)
               if support and k > 0 else "")
            + tn("CE QUE LE PROF A DIT À L'ORAL (transcription horodatée) :\n{0}\n\n", oral)
            + ("" if avec_support else tn("Il n'y a pas de support écrit pour ce cours.\n"))
            + tn("Écris tes notes de cette partie, en JSON :\n- ") + " ;\n- ".join(taches) + "."
        )
        rep = llm.json(prompts.systeme(), consigne, schema=schema(**champs))

        source = j_oral | j_support | set(jetons(" ".join(vocabulaire)))
        if k == 0:
            np_.resume_support = ancrer_resume(str(rep.get("resume_support", "")), j_support)
            if not avec_support and rep.get("titre") and couverture(str(rep["titre"]), source) >= 0.34:
                np_.titre = str(rep["titre"]).strip(" .")[:80]

        for a in ancrer([sans_auteur(x) for x in liste_str(rep.get("notes"))], source, SEUIL_ANCRAGE):
            dans = (couverture(a, jetons_support_total) >= SEUIL_DANS_SUPPORT) if avec_support else False
            np_.oral.append(Puce(a, horodater(a, bloc), dans))
        for d in rep.get("definitions") or []:
            if isinstance(d, dict):
                terme, sens = propre(d.get("terme", "")).strip(" :."), propre(d.get("definition", ""))
                if terme and sens and couverture(f"{terme} {sens}", source) >= SEUIL_ANCRAGE:
                    np_.definitions.append((terme, sens))
        np_.exemples += ancrer([sans_auteur(x) for x in liste_str(rep.get("exemples"))], source, SEUIL_ANCRAGE)
        np_.cites += noms_cites(rep.get("noms_cites"), " ".join([oral, partie.texte_support, *vocabulaire]))
        questions += ancrer(liste_str(rep.get("questions")), source, SEUIL_QUESTION)

    np_.oral = sorted(dedoublonner_puces(np_.oral), key=lambda p: p.t or 0)
    # une idée déjà dans une définition (ou dans les notes) n'est pas réécrite plus bas
    np_.definitions = list({sans_accents(t.lower()): (t, d) for t, d in reversed(np_.definitions)}.values())[::-1]
    deja = [f"{t} {d}" for t, d in np_.definitions]
    np_.oral = [p for p in np_.oral if not any(deja_dit(p.texte, x) for x in deja)]
    deja += [p.texte for p in np_.oral]
    np_.exemples = [x for x in dedoublonner(np_.exemples) if not any(deja_dit(x, y) for y in deja)]
    np_.questions = dedoublonner(questions)[:2]
    return np_


def reformuler_insistances(llm: Ollama, ins: list[Insistance]) -> list[Insistance]:
    # Une idée redite deux fois, c'est souvent juste une hésitation : il faut une vraie formule
    # (« c'est important », « retenez »…) ou au moins trois répétitions.
    ins = [i for i in ins if any(r.startswith("formule") for r in i.raisons) or i.force >= 3]
    ins = sorted(ins, key=lambda i: -i.force)[:MAX_INSISTANCES]
    for k, i in enumerate(ins, 1):
        signal("insistance", i=k, n=len(ins))
        rep = llm.json(prompts.systeme(),
                       tn('PHRASE OÙ LE PROF INSISTE :\n« {0} »\n\nCONTEXTE AUTOUR (transcription) :\n{1}\n\n{2} JSON attendu : {{"a_retenir": "..."}}', tronquer(i.cible, 600), tronquer(i.extrait, 1500), prompts.get('insistance')), schema=schema(a_retenir=TEXTE))
        r = sans_auteur(propre(rep.get("a_retenir", "")))
        # une phrase du prof recopiée telle quelle (« je vais prendre… ») n'est pas une notion à retenir
        if len(r) > 220 or re.search(r"\b(je|j'|tu|moi)\b", r, re.I):
            continue
        if r and couverture(r, set(jetons(i.extrait))) >= SEUIL_ANCRAGE:
            i.resume = r
    # fusionne les insistances qui disent la même chose (le prof se répète)
    garde: list[Insistance] = []
    for i in sorted(ins, key=lambda i: i.debut):
        ji = set(jetons(i.resume))
        double = next((g for g in garde if ji and g.resume and
                       len(ji & set(jetons(g.resume))) / len(ji | set(jetons(g.resume))) > 0.6), None)
        if double:
            double.raisons += [r for r in i.raisons if r not in double.raisons]
            double.raisons.append(tn('redit à {0}', hms(i.t if i.t >= 0 else i.debut)))
            double.force += i.force
        else:
            garde.append(i)
    return garde


def definitions_uniques(notes: list[NotesPartie]):
    """Un terme n'est défini qu'une fois dans le cours : là où il apparaît, avec sa définition la plus complète."""
    def cles(terme: str) -> set[str]:  # « DMA (dépenses maximales autorisées) » = « DMA »
        t = sans_accents(terme.lower())
        return {x.strip() for x in re.split(r"[()]", t) if x.strip()}

    vus: list[list] = []  # [clés, partie, terme, définition]
    for n in notes:
        for terme, sens in n.definitions:
            k = cles(terme)
            v = next((v for v in vus if v[0] & k), None)
            if v is None:
                vus.append([k, n, terme, sens])
                continue
            v[0] |= k
            if len(sens) > len(v[3]):
                v[3] = sens
            if len(terme) > len(v[2]):
                v[2] = terme
    for n in notes:
        n.definitions = [(v[2], v[3]) for v in vus if v[1] is n]


def synthese(llm: Ollama, notes: list[NotesPartie]) -> list[str]:
    """L'essentiel du cours, en quelques lignes."""
    # Seulement les parties traitées en classe : la synthèse doit dire ce qu'a été le cours,
    # pas résumer tout le diaporama (dont une partie n'a pas été abordée).
    definitions_uniques(notes)
    traitees = [n for n in notes if n.oral] or notes
    matiere = "\n".join(
        f"- {n.titre} : " + " ".join([f"{t} = {d}." for t, d in n.definitions[:3]] + [p.texte for p in n.oral[:6]])
        + (f" (support : {n.resume_support})" if n.resume_support else "") for n in traitees)
    matiere = tronquer(matiere, 8000)
    rep = llm.json(prompts.systeme(), tn('TES NOTES DU COURS :\n{0}\n\n{1} JSON attendu : {{"essentiel": ["..."]}}', matiere, prompts.get('synthese')), schema=schema(essentiel=LISTE))
    lignes = [sans_auteur(x) for x in liste_str(rep.get("essentiel"))]
    return dedoublonner(ancrer(lignes, set(jetons(matiere)), SEUIL_ANCRAGE))[:8]


# ---------------------------------------------------------------------------
# Rendu Markdown
# ---------------------------------------------------------------------------

def rendre(meta: dict, notes: list[NotesPartie], insistances: list[Insistance], essentiel: list[str],
           avec_support: bool) -> str:
    from .illustrations import lien_sur
    L: list[str] = [f"# {meta['matiere_nom']} — {meta['date_fr']}", ""]
    infos = []
    if meta.get("cours"):
        c = meta["cours"]
        infos.append(f"{c['titre']} · {c['horaire']}" + (f" · {c['salle']}" if c.get("salle") else ""))
    infos.append(tn("Supports : ") + (", ".join(f"`{s['nom']}`" for s in meta["supports"]) or
                                  tn("aucun pour l'instant (notes faites à partir de l'oral)")))
    infos.append(tn('Audio : `{0}` ({1}) · notes faites par Amphi le {2:%d/%m/%Y} ({3}, {4})', meta['audio'], hms(meta['duree']), dt.datetime.now(), meta['whisper'], meta['llm']))
    L += ["> " + "  \n> ".join(infos), ""]

    if essentiel:
        L += [tn("## L'essentiel"), ""] + [f"- {x}" for x in essentiel] + [""]

    insistances = [i for i in insistances if i.resume]  # sans reformulation fiable : pas affiché
    if insistances:
        L += [tn("## ⚠️ Le prof a insisté"), ""]
        L += [f"- {i.resume} `{hms(i.t if i.t >= 0 else i.debut)}`" for i in insistances] + [""]

    L += ["## Notes", ""]
    for i, n in enumerate(notes, 1):
        plage = f" `{hms(n.partie.debut)}`" if n.partie.debut is not None else ""
        L += [f"### {i}. {n.titre}{plage}", ""]
        if avec_support:
            s0, s1 = n.partie.sections[0], n.partie.sections[-1]
            refs = ", ".join(sorted({s.source for s in n.partie.sections}))
            pages = f"{s0.numero}–{s1.numero}" if len(n.partie.sections) > 1 else f"{s0.numero}"
            L += [f"**Slides** _({refs}, p. {pages})_ : {n.resume_support or tn('voir le support')}", ""]
        if n.definitions:
            L += [f"- **{t}** : {d}" for t, d in n.definitions] + [""]
        if n.oral:
            # 🆕 : dit à l'oral, absent des slides
            L += [f"- {p.texte}" + ("" if p.dans_support or not avec_support else " 🆕") for p in n.oral] + [""]
        if n.exemples:
            L += [f"- **{tn('Ex.')}** {x}" for x in n.exemples] + [""]
        for im in n.images:
            legende = im.legende.replace("[", "(").replace("]", ")")
            if im.image:
                L += [f"![{legende}]({lien_sur(im.image)})", ""]
            L += [tn('{0} · [en savoir plus]({1})', legende, lien_sur(im.page)) + (f" · {im.credit}" if im.credit else ""), ""]

    qs = dedoublonner([q for n in notes for q in n.questions])
    if len(qs) > MAX_QUESTIONS:  # réparties sur tout le cours
        qs = [qs[k * len(qs) // MAX_QUESTIONS] for k in range(MAX_QUESTIONS)]
    if qs:
        L += [tn("## Pour réviser"), ""] + [f"{k}. {q}" for k, q in enumerate(qs, 1)] + [""]
    return "\n".join(L)

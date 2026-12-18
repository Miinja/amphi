# Amphi en détail

Pour installer et démarrer, voir le [README](../README.md).

## Lancer

Utilise le raccourci **Amphi** sur le Bureau.
- **Glisse un enregistrement** dans la fenêtre ou sur l'icône, ou clique sur la zone pour le choisir.
- Amphi retrouve le cours dans ton emploi du temps et coche les supports du prof. Tu vérifies, puis tu cliques sur **Lancer**.
- Pendant le traitement, la fenêtre affiche les étapes, la progression, l'heure de fin estimée et la
  transcription en direct. Le hibou et ses amis réagissent à chaque étape. Le PC ne se met pas en veille.
- À la fin, la fenêtre clignote dans la barre des tâches et un son est joué. Bouton **Ouvrir les notes**.
- **Écouter le cours** : Amphi enregistre avec le micro du PC et transcrit **en même temps**
  (moteur choisi dans les Paramètres). À la fin du cours, il ne reste que les
  dernières secondes à transcrire, puis les notes sont rédigées. Pendant l'écoute, un anneau affiche le
  temps restant jusqu'à la fin du cours.
- **Veille des supports** : au début de l'écoute, Amphi affiche le support du prof trouvé pour le cours
  (ou prévient qu'il n'y en a pas), revérifie toutes les 5 min pendant le cours et à la fin. Après coup,
  si le prof dépose un support après tes notes (jusqu'à 3 jours), une carte sur l'accueil propose de
  refaire les notes avec. En ligne de commande : `notes.ps1 verifier`.
- **Audio compressé** : une fois les notes faites, le WAV est converti en Opus (environ 12× plus
  petit, la voix reste nette). Pour les séances déjà faites : `.\notes.ps1 compresser`.
- **Écouter pendant un traitement** : bouton **Écouter un cours** sur l'écran du traitement. Un encart
  en haut permet de passer d'un écran à l'autre. Pour ne pas saturer les 8 Go de RAM, la transcription
  en direct se met en pause pendant la rédaction de l'autre cours, puis rattrape son retard.
- L'accueil montre les cours du jour et tes dernières séances. Le bouton **Refaire** relance les notes
  d'une séance, par exemple quand le support est arrivé après coup.
- **Rangement automatique** (désactivé par défaut) : avec `rangement: {actif: true}` dans
  `config.local.yaml`, les fichiers de cours posés en vrac sont déplacés dans le dossier de leur matière,
  au lancement d'Amphi puis toutes les 10 min. Les dossiers concernés se règlent avec
  `rangement.surveiller` et `rangement.destination`. Un fichier n'est rangé que si la matière est sûre :
  code du cours dans le nom ou le contenu, ou fichier téléchargé pendant un cours. Les sous-dossiers ne
  sont jamais touchés. Bouton **Annuler le dernier rangement**, ou `.\notes.ps1 ranger --annuler`.

## Utilisation en ligne de commande

```powershell
# Nouveau cours : la matière est trouvée dans l'emploi du temps d'après l'heure
# de l'enregistrement, puis le support déposé autour de la date du cours est retrouvé.
.\notes.ps1 nouvelle "C:\chemin\vers\enregistrement.m4a"
.\notes.ps1 nouvelle reseaux "C:\chemin\vers\enregistrement.m4a"   # en précisant la matière

# Options utiles
.\notes.ps1 nouvelle reseaux audio.m4a --date 2026-12-07        # si la date du fichier audio est fausse
.\notes.ps1 nouvelle reseaux audio.m4a --choisir                # toujours me proposer la liste des supports
.\notes.ps1 nouvelle reseaux audio.m4a --supports cours3.pdf    # imposer le support
.\notes.ps1 nouvelle reseaux audio.m4a --sans-support

# Refaire les notes d'une séance passée (ex. le prof a déposé le support après le cours)
.\notes.ps1 regenerer reseaux 2026-12-07                    # recherche le support si la séance n'en avait pas
.\notes.ps1 regenerer reseaux 2026-12-07 --chercher --retranscrire

.\notes.ps1 supports reseaux --date 2026-12-07   # voir quels supports seraient retenus
.\notes.ps1 planning --date 2026-12-08        # cours du jour et matière associée
.\notes.ps1 matieres                          # matières, dossiers trouvés, séances
.\notes.ps1 index                             # reconstruire les index
```

Au premier lancement, `notes.ps1` installe l'environnement Python dans
`%LOCALAPPDATA%\notes-auto\venv` (hors de OneDrive). Whisper télécharge son modèle une seule fois.
Ollama est démarré automatiquement s'il ne tourne pas.

## Résultat

```
cours/
  index.md                       ← index global
  reseaux/
    index.md                     ← séances de la matière
    2026-12-07/
      audio/…                    ← copie de l'enregistrement
      supports/…                 ← copie des supports utilisés
      transcription.json / .md   ← transcription horodatée
      alignement.json            ← quelle slide à quel moment
      notes.md                   ← les notes
      notes.precedent.md         ← version précédente (après un « regenerer »)
      seance.json                ← métadonnées
```

`notes.md` contient : **L'essentiel**, **Le prof a insisté** (avec le moment dans l'enregistrement), les
**Notes** partie par partie (résumé des slides, définitions, notes, exemples, images des noms cités ;
🆕 = dit à l'oral mais absent des slides) et **Pour réviser**.

## Fonctionnement

1. **Supports** : on cherche les PDF/PPTX/DOCX ajoutés ou modifiés entre J−7 et J+3 dans les
   dossiers de la matière. Les fichiers déjà utilisés pour une autre séance passent en dernier.
   Si le choix n'est pas évident, la liste t'est proposée.
2. **Transcription** : les termes techniques du support (acronymes, notions des titres…) sont
   donnés à Whisper (`initial_prompt` + `hotwords`) pour qu'il les reconnaisse mieux.
3. **Alignement** (sans LLM) : la transcription est découpée en fenêtres de 30 s, comparées à
   chaque slide (TF-IDF). Une programmation dynamique suit l'ordre du support.
4. **Insistances** (sans LLM) : formules comme « c'est important », « retenez », « pour
   l'examen », « je répète », ainsi que les répétitions rapprochées. Les horodatages sont donc exacts.
5. **Notes** : le LLM traite une partie à la fois (support + oral de ce moment-là, coupés si
   c'est trop long), puis une synthèse finale est faite à partir des notes des parties.
6. **Pas d'invention** : chaque phrase produite par le LLM est vérifiée. Ses mots porteurs de
   sens doivent figurer dans le support ou dans la transcription, sinon elle est supprimée.
   La marque 🆕 est décidée en comparant avec le texte du support, pas par le LLM.
7. **Images** : les personnes, œuvres et organismes connus cités en cours sont cherchés sur Wikidata. Pour une
   personne, l'image montre une de ses œuvres ou un de ses projets, son portrait à défaut. Seuls ces noms
   sont envoyés à Wikipédia, jamais les notes. Option `images.actif`, ou dans les Paramètres.

## Emploi du temps

Le lien iCal de ton planning (dans NetYParéo : Planning → export iCal) est personnel : il se met dans
`config.local.yaml`, qui n'est pas versionné :

```yaml
planning:
  ical_url: "https://…"
```

Chaque matière porte le code ou le mot qui l'identifie dans l'emploi du temps (`codes: [INF101]`). L'heure de
l'enregistrement est déduite du fichier audio : la date de modification correspond à la fin,
et on retire la durée pour obtenir le début. On cherche ensuite le cours qui recouvre ce
créneau. Si c'est ambigu, la liste des cours du jour est proposée.
Si le fichier a été copié plus tard (depuis un téléphone…), précise `--date` ou la matière.
Une copie du planning est gardée pour fonctionner hors ligne.

## Notion (partage avec la classe)

Après chaque séance, Amphi envoie les notes dans une base Notion « Notes de cours » : une fiche
par cours, avec la matière, la date, l'horaire, la salle et le nombre de points importants
(filtrable par matière). L'audio et la transcription ne sont jamais envoyés, seulement les notes.

1. Va sur https://www.notion.so/my-integrations → **Nouvelle intégration** (type « Interne »),
   donne-lui accès à ton espace et copie la **clé secrète** (`ntn_…`).
2. Dans Notion, crée une page vide « Amphi ». Menu **•••** en haut à droite → **Connexions** →
   ajoute ton intégration.
3. Dans `config.local.yaml` (jamais partagé), décommente et remplis :

```yaml
notion:
  token: "ntn_…"
  page: "https://www.notion.so/…"   # lien de la page Amphi (Partager → Copier le lien)
```

4. Teste : `.\notes.ps1 notion` → crée la base et affiche son lien.

Envoyer des notes déjà faites : `.\notes.ps1 notion reseaux` (toutes les séances de Réseaux) ou
`.\notes.ps1 notion reseaux 2026-12-07`. Une séance régénérée met à jour sa fiche au lieu d'en créer une autre.
Si Notion est injoignable, les notes restent en local et on relance plus tard.

Pour partager à la classe : sur la page Amphi, **Partager** → inviter les camarades en lecture,
ou **Publier** pour un lien public. Demande l'accord des profs avant : les notes citent leurs phrases.

## Brancher les fichiers Teams

Les fichiers d'une équipe Teams n'arrivent pas tout seuls dans OneDrive. Pour chaque équipe :
Teams → l'équipe → canal → onglet **Fichiers** → **Ajouter un raccourci à OneDrive** (ou
**Synchroniser**). Le dossier apparaît ensuite dans
`OneDrive - <ton école>` (raccourci) ou dans un dossier au nom de ton école (synchronisation).
Ajoute ce dossier dans `racines`, puis à la matière, dans `config.local.yaml` :

```yaml
racines:
  - "~/OneDrive - MON ECOLE"
matieres:
  reseaux:
    nom: "INF101 Réseaux"
    dossiers: ["INF101 Réseaux", "Licence - Réseaux - Documents/General"]
```

`.\notes.ps1 matieres` affiche les dossiers effectivement trouvés.

## Réglages (config.yaml)

Le plus simple : bouton **⚙ Paramètres** sur l'accueil d'Amphi (moteur de transcription, modèle de
rédaction, options, consignes données au modèle). Les choix sont écrits dans `reglages.yaml` (hors Git),
qui l'emporte sur `config.yaml` ; supprimer ce fichier revient aux valeurs de `config.yaml`.

- `whisper.moteur` : `parakeet` (NVIDIA Parakeet TDT 0.6B v3, ≈ 6× plus rapide que Whisper turbo, suit le
  cours en direct sans peine, mais sans vocabulaire des slides : le modèle de rédaction corrige les termes)
  ou `whisper`. `whisper.nombres_en_chiffres` remet en chiffres les nombres que Parakeet écrit en lettres.
  Parakeet devine la langue seul : sur un passage flou il part parfois en anglais. Ces phrases sont
  refaites par Whisper en français une fois Parakeet sorti de la mémoire (`whisper.parakeet_repli`) ;
  si plus de 20 % de la parole est partie dans une autre langue (`whisper.parakeet_seuil_douteux`),
  tout le cours est retranscrit avec Whisper.
- `whisper.modele` : modèle Whisper utilisé après le cours. `large-v3` est plus précis, mais compte 1 à 2 h de
  calcul par heure de cours sur un PC sans carte graphique dédiée.
- `ollama.modele` : `gemma4:e2b` par défaut, choisi pour tenir dans 8 Go de RAM. Avec plus de mémoire, un modèle
  plus gros écrit mieux, par exemple `qwen2.5:7b-instruct-q4_K_M` (environ 5 Go de RAM, plus lent) :
  `ollama pull <nom>`, puis choisis-le dans les Paramètres.
- `ollama.budget_caracteres` : quantité de texte par appel. Baisse-le si le modèle perd le fil.
- `ollama.timeout_s` : temps maximal sans aucune nouvelle d'Ollama avant de réessayer (une réponse lente
  mais qui avance ne coupe jamais). Chaque réponse est gardée dans `cache_llm/` : si le traitement
  s'arrête en route, un « Refaire » reprend là où il en était.
- Mémoire d'Ollama : les variables d'environnement Windows `OLLAMA_FLASH_ATTENTION=1` et
  `OLLAMA_KV_CACHE_TYPE=q8_0` divisent par deux la mémoire prise par le contexte. Amphi les passe quand
  il lance Ollama lui-même. Si Ollama démarre avec Windows, ajoute-les aux variables d'environnement de ton
  compte, puis redémarre Ollama.

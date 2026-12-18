# Amphi 🦉

Amphi écoute ton cours et rédige tes notes, en s'appuyant sur le support du prof (PDF, PowerPoint ou Word).

Tu obtiens l'essentiel du cours, les définitions, les exemples du prof, les points sur lesquels il a
insisté et des questions pour réviser. Quand le prof cite un artiste, un inventeur ou un projet connu,
une image et un lien Wikipédia sont ajoutés.

L'enregistrement et la rédaction restent sur ton PC : pas d'abonnement, pas de compte à créer.

## Il te faut

- Windows 10 ou 11
- 8 Go de RAM
- environ 15 Go de libre sur le disque

## Installer

1. Télécharge le projet : bouton vert **Code** → **Download ZIP**, puis décompresse-le dans un dossier
   que tu gardes (par exemple `Documents\Amphi`).
2. Double-clique sur **Installer.cmd**. Il télécharge et installe tout seul ce qui manque : Python, Ollama,
   le modèle de rédaction et les bibliothèques. Pas besoin d'être administrateur. Compte 15 à 45 minutes.
   Si Windows affiche un avertissement : **Informations complémentaires** → **Exécuter quand même**.
3. Un fichier s'ouvre à la fin : remplace les matières d'exemple par les tiennes et enregistre.

Le raccourci **Amphi** est maintenant sur ton Bureau.

## Utiliser

- **Pendant le cours** : clique sur **Écouter le cours**. Amphi enregistre avec le micro du PC et
  transcrit en même temps. À la fin, il rédige les notes.
- **Avec un enregistrement** : glisse le fichier audio dans la fenêtre, choisis la matière et le support
  du prof, puis clique sur **Lancer**.
- **Le prof a déposé son support après le cours ?** Clique sur **Support…** à côté de la séance : les notes
  sont refaites avec.

Les notes sont rangées dans le dossier `cours`, par matière et par date. Au premier cours, Amphi télécharge
aussi le modèle de transcription : lance-le une première fois avec une bonne connexion.

Demande l'accord du prof avant d'enregistrer. Et relis tes notes : la transcription se trompe parfois,
surtout si tu es loin du micro.

## Options

Tout se règle dans **⚙ Paramètres** : modèles, style des notes, images, envoi vers Notion.

| Si tu veux… | Fais ça |
|---|---|
| que le cours soit reconnu tout seul | mets le lien iCal de ton emploi du temps dans `config.local.yaml` |
| tes notes dans Notion | suis [ces étapes](docs/details.md#notion-partage-avec-la-classe) |
| que les termes du cours soient bien écrits | ajoute-les dans `vocabulaire`, sous la matière, dans `config.local.yaml` |
| de meilleures notes (16 Go de RAM ou plus) | choisis un modèle plus gros dans **Paramètres → Rédaction** |

Tes réglages personnels restent dans `config.local.yaml`. Ne partage pas ce fichier : il peut contenir
le lien de ton emploi du temps et ta clé Notion.

## Un problème ?

- **Ça rame** : ferme le navigateur et les jeux pendant la rédaction.
- **Le traitement s'est arrêté** : clique sur **Refaire**, il reprend où il en était.
- **Autre chose** : ouvre une [issue](../../issues) avec le message d'erreur.

Le fonctionnement complet et les commandes sont dans [docs/details.md](docs/details.md).

## Licence

[MIT](LICENSE) : tu peux utiliser, modifier et partager Amphi librement, en gardant la mention de licence.

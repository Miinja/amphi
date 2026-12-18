<div align="center">

# 🦉 Amphi

**Enregistre ton cours, récupère des notes propres. Tout tourne sur ton PC.**

[![Release](https://img.shields.io/github/v/release/Miinja/amphi)](https://github.com/Miinja/amphi/releases/latest)
[![Licence : MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)
![Windows](https://img.shields.io/badge/plateforme-Windows%2010%20%7C%2011-0078D6)

[English](README.md) · Français

</div>

Amphi écoute ton cours avec le micro de ton PC (ou part d'un enregistrement que tu as déjà), le croise
avec le support du prof et rédige des notes comme un étudiant : l'essentiel, les définitions, les
exemples du prof, ce sur quoi il a insisté et des questions pour réviser.

## Fonctionnalités

- **Transcription en direct** pendant l'enregistrement : les notes sont prêtes quelques minutes après le cours
- **Support du prof** (PDF, PowerPoint, Word) utilisé pour corriger les termes mal compris et repérer ce qui n'a été dit qu'à l'oral
- **Notes façon étudiant** : définitions, exemples, points importants horodatés, questions de révision
- **Images de ce qui est cité** : quand le prof parle d'un artiste, d'un inventeur ou d'un projet connu, les notes montrent une de ses œuvres avec un lien Wikipédia
- **Reconnaît tes cours** grâce à ton emploi du temps (iCal) et peut lancer l'enregistrement tout seul
- **Toutes les langues de cours** : français, anglais, espagnol, allemand… par matière ou par enregistrement
- **Privé par défaut** : l'audio, la transcription et les notes restent sur ton PC. Pas de compte, pas d'abonnement
- Interface en français et en anglais

## Il te faut

| | |
|---|---|
| Système | Windows 10 ou 11 |
| RAM | 8 Go minimum (16 Go pour des modèles plus gros, qui écrivent mieux) |
| Disque | environ 15 Go de libre |
| Internet | seulement pour l'installation (les modèles sont téléchargés une fois) |

## Installer

1. Télécharge **[AmphiSetup.exe](https://github.com/Miinja/amphi/releases/latest/download/AmphiSetup.exe)** depuis la [dernière version](https://github.com/Miinja/amphi/releases/latest).
2. Lance-le. Si Windows affiche « Windows a protégé votre ordinateur » : **Informations complémentaires → Exécuter quand même** (l'installateur n'est pas encore signé).
3. Suis l'assistant. Il ajoute ce qui manque : Python, [Ollama](https://ollama.com), le modèle de rédaction et les
   bibliothèques de transcription (15 à 45 minutes selon ta connexion). Pas besoin d'être administrateur.

Amphi est dans le menu Démarrer (et sur le Bureau si tu as coché la case). Pour mettre à jour, lance le nouvel
`AmphiSetup.exe` : tes notes et tes réglages sont gardés. Pour le retirer : **Paramètres → Applications → Applications installées → Amphi**.

## Utiliser

1. Ouvre Amphi, puis **⚙ Paramètres → Matières** et ajoute tes matières (nom, code de l'emploi du temps, dossier des supports, langue du cours).
2. En cours, clique sur **Écouter le cours**. À la fin, clique sur **Arrêter et faire les notes**.
3. Tu as déjà un enregistrement ? Glisse le fichier audio dans la fenêtre, vérifie la matière, la langue du cours et le support, puis clique sur **Lancer**.

Les notes sont rangées dans `Documents\Amphi\<matière>\<date>\notes.md`, dans la langue du cours.
Si le prof dépose son support après le cours, clique sur **Support…** à côté de la séance pour refaire les notes avec.

> Demande l'accord du prof avant d'enregistrer, et relis tes notes : la transcription automatique se trompe parfois.

## Paramètres

Tout se règle dans **⚙ Paramètres**, sans fichier à modifier :

| Onglet | Ce que tu règles |
|---|---|
| **Matières** | tes matières, leurs codes d'emploi du temps, dossiers des supports, vocabulaire et langue du cours |
| **Transcription** | moteur (Parakeet : rapide · Whisper : plus précis), langue des cours par défaut |
| **Rédaction** | le modèle local (Ollama) et ses options |
| **Connexions** | lien iCal de l'emploi du temps, Notion, images Wikipédia |
| **Options** | langue de l'application, enregistrement automatique, compression de l'audio |
| **Consignes** | ce qu'on demande au modèle d'écrire |

### Connexions

| | |
|---|---|
| 📅 **Emploi du temps (iCal)** | NetYParéo, ADE, Google Agenda, Outlook… Amphi reconnaît le cours et peut enregistrer tout seul |
| 📝 **Notion** | chaque cours devient une fiche dans une base Notion ([mise en place](docs/details.md#notion-partage-avec-la-classe)) |
| 🖼️ **Wikipédia** | images et liens des personnes et œuvres citées en cours |

## Comment ça marche

```
micro / fichier audio ─▶ transcription (Parakeet ou Whisper)
                               │
support du prof ──────────▶ alignement slide ↔ oral ─▶ repérage des points importants
                               │
                               ▼
                     notes par un LLM local (Ollama, Gemma 4) ─▶ notes.md ─▶ Notion
```

Chaque phrase écrite par le modèle est vérifiée avec l'audio et le support : si ses mots-clés n'y
sont pas, elle est supprimée.

## Confidentialité

L'enregistrement, la transcription et la rédaction se font sur ton PC. Ne sortent que, et seulement si tu
les actives : tes notes (vers Notion) et les noms cités en cours (vers Wikipédia, pour les images).

## Un problème ?

- **Ça rame** : ferme le navigateur et les jeux pendant la rédaction.
- **Le traitement s'est arrêté** : clique sur **Refaire** sur la séance, il reprend où il en était.
- **Autre chose** : [ouvre une issue](https://github.com/Miinja/amphi/issues) avec le message d'erreur.

Plus de détails (ligne de commande, toutes les options) dans [docs/details.md](docs/details.md).

## Licence

[MIT](LICENSE)

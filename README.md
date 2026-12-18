<div align="center">

# 🦉 Amphi

**Record your class, get clean study notes. Runs entirely on your PC.**

[![Release](https://img.shields.io/github/v/release/Miinja/amphi)](https://github.com/Miinja/amphi/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Windows](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6)

English · [Français](README.fr.md)

</div>

Amphi listens to your class through your laptop's microphone (or takes a recording you already have),
matches it with the teacher's slides, and writes notes the way a student would: key takeaways,
definitions, the teacher's examples, what they insisted on, and review questions.

## Features

- **Live transcription** while you record, so notes are ready minutes after class ends
- **Uses the teacher's slides** (PDF, PowerPoint, Word) to fix misheard terms and mark what was only said out loud
- **Student-style notes**: definitions, examples, key points with timestamps, review questions
- **Images for what's cited**: when the teacher mentions an artist, inventor or famous project, the notes show one of their works with a Wikipedia link
- **Recognizes your classes** from your timetable (iCal) and can start recording on its own
- **Any class language**: French, English, Spanish, German… set per subject or per recording
- **Private by default**: audio, transcripts and notes stay on your PC. No account, no subscription
- English and French interface

## Requirements

| | |
|---|---|
| OS | Windows 10 or 11 |
| RAM | 8 GB minimum (16 GB for bigger, better models) |
| Disk | about 15 GB free |
| Internet | for the first install only (models are downloaded once) |

## Install

1. Download **[AmphiSetup.exe](https://github.com/Miinja/amphi/releases/latest/download/AmphiSetup.exe)** from the [latest release](https://github.com/Miinja/amphi/releases/latest).
2. Run it. If Windows shows *“Windows protected your PC”*, click **More info → Run anyway** (the installer isn't code-signed yet).
3. Follow the wizard. It adds what's missing: Python, [Ollama](https://ollama.com), the writing model and the
   transcription libraries (15–45 minutes depending on your connection). No administrator rights needed.

Amphi is in the Start menu (and on your desktop if you ticked the box). To update, run the new
`AmphiSetup.exe`: your notes and settings are kept. To remove it: **Settings → Apps → Installed apps → Amphi**.

## Usage

1. Open Amphi, then **⚙ Settings → Subjects** and add your subjects (name, timetable code, slides folder, class language).
2. In class, click **Listen to the class**. When it ends, click **Stop and write the notes**.
3. Already have a recording? Drop the audio file in the window, check the subject, class language and slides, then click **Start**.

Notes are saved in `Documents\Amphi\<subject>\<date>\notes.md`, in the language of the class.
If the teacher posts the slides later, click **Slides…** next to the class to redo the notes with them.

> Ask your teacher before recording a class, and proofread your notes: automatic transcription makes mistakes.

## Settings

Everything is set in **⚙ Settings**, no config file to edit:

| Tab | What you set |
|---|---|
| **Subjects** | your subjects, their timetable codes, slides folders, vocabulary and class language |
| **Transcription** | engine (Parakeet: fast · Whisper: more accurate), default class language |
| **Writing** | the local model (Ollama) and its options |
| **Integrations** | timetable iCal link, Notion, Wikipedia images |
| **Options** | app language, auto recording, audio compression |
| **Instructions** | what the writing model is asked to write |

### Integrations

| | |
|---|---|
| 📅 **Timetable (iCal)** | NetYParéo, ADE, Google Calendar, Outlook… Amphi recognizes the class and can record automatically |
| 📝 **Notion** | each class becomes a page in a Notion database ([setup](docs/details.md#notion-partage-avec-la-classe)) |
| 🖼️ **Wikipedia** | images and links for people and works mentioned in class |

## How it works

```
microphone / audio file ─▶ transcription (Parakeet or Whisper)
                               │
teacher's slides ─────────▶ alignment slide ↔ speech ─▶ key points detection
                               │
                               ▼
                      notes by a local LLM (Ollama, Gemma 4) ─▶ notes.md ─▶ Notion
```

Every sentence the model writes is checked against the audio and the slides; sentences whose
keywords can't be found are dropped.

## Privacy

Recording, transcription and writing all run locally. Only these leave your PC, and only if you turn them on:
your notes (to Notion) and the names cited in class (to Wikipedia, for images).

## Troubleshooting

- **It's slow**: close your browser and games while notes are being written.
- **Processing stopped**: click **Redo** on the class, it resumes where it left off.
- **Something else**: [open an issue](https://github.com/Miinja/amphi/issues) with the error message.

More details (command line, every option) in [docs/details.md](docs/details.md) (in French).

## License

[MIT](LICENSE)

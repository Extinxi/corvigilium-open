# Corvigilium

An assistant that lives on your own Windows PC. You talk or write to **Corvus**. It knows your projects and notes, keeps a calendar, opens and steers programs, and gives larger jobs to helper agents that never start before you say yes.

**This is the open version**: the real code, without the author's notes, projects, names, settings or history. The folder `example` holds invented ones, so you can see it work.

It is one person's own tool, still being built. Expect rough edges.

## What it does

- **Understands your own words.** Surely known commands run at once in code. Everything else goes to a model that works with a small set of tools until it is done, and code checks each step. The model is local, through Ollama.
- **Does what you ask on the PC.** Files, documents, windows, sound and the calendar, with undo. It asks once before paying, installing, deleting for good, sending or publishing.
- **Remembers, and shows where from.** One search over facts, your talk, notes and chosen folders, by words and by meaning. When it finds nothing, it should say so.
- **Sees the window in front when you ask**, can show you where to click, and can take over the mouse and keyboard. Moving the mouse pauses it, and Esc twice ends it. Right in about four of five tasks, so watch it.
- **Works on later.** Reminders, goals, research where each claim has a source, and quizzes from your notes.
- **Has a code window** with files, search, Git, a terminal, and an agent's changes side by side.
- **Listens and speaks on the PC.** Hold a key to talk. Parakeet v2 writes what you said, Kokoro reads the answer aloud. No sound leaves the PC.
- **Knows your vaults.** Plain Markdown folders, such as Obsidian vaults. One file, `VAULTS/vaults.json`, holds the one name, place and symbol of each project.
- **Steers programs** through cards in `apps/cards.json`. Each command says how it checks its own result, and whether it needs a yes.
- **Gives jobs to agents** with fixed rights (`agents/access.json`). A guard written in code decides, never a model. Their programs run in a closed box made by Windows itself.
- **Shows it all in dots.** A dashboard with a living logo, and a universe where subjects are galaxies and projects are planets.

## Start

You need Windows 11, Python 3.13 and [Ollama](https://ollama.com). A graphics card with 12 GB memory is enough for the local model below.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen3.5:9b
$env:CORVIGILIUM_MAIN = "$PWD\example"
$env:CORVIGILIUM_DATA = "$PWD\example-data"
.venv\Scripts\python.exe app.py
```

Voice, Claude and your own vaults: [docs/SETUP.md](docs/SETUP.md).

## Read more

| | |
| --- | --- |
| [docs/SETUP.md](docs/SETUP.md) | Setting it up, with your own notes |
| [docs/GUIDE.md](docs/GUIDE.md) | How to use it: what to say, what it asks about, how to stop it |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | The parts, how a sentence travels, who may do what |
| [docs/WHY.md](docs/WHY.md) | Why it is built this way, what else was tried, and the sources |
| [docs/BUILDS.md](docs/BUILDS.md) | How it was built, step by step |
| [docs/NUMBERS.md](docs/NUMBERS.md) | What was measured, and what is weak or untried |
| [docs/PROBLEMS.md](docs/PROBLEMS.md) | What went wrong and how it was solved |
| [SECURITY.md](SECURITY.md) | What it protects, and what it doesn't |

## Good to know

- Windows only. The window, the voice key, the closed box and the app control use Windows' own parts.
- It speaks and hears English only. Holidays are Norway's, and the time zone is `Europe/Oslo` (`ZONE` in `core/calendar.py` and `ui/page/app.js`).
- The app cards fit the author's programs: Liner (music) and Zen Browser. Add your own in `apps/cards.json`.
- It runs on local models. This copy has no Claude sign-in, because Anthropic doesn't let other developers offer one.

Free for your own use. See [LICENSE.md](LICENSE.md) and [CREDITS.md](CREDITS.md).

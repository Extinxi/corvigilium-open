# Corvigilium

An assistant that lives on your own Windows PC. You talk or write to **Corvus**. It knows your projects and notes, keeps a calendar, opens and steers programs, and gives larger jobs to helper agents that never start before you say yes.

**This is a clean slate**: the real code, with nothing of the author's in it. No notes, no sorting, no taste. The first time you start it, it makes an empty vault for you and explains it in a note. From there you make it your own.

## The idea in one minute

- **Your notes are the memory.** They are plain text files in folders you own, and [Obsidian](https://obsidian.md) can open them. The app only keeps an index.
- **A model on your PC does the thinking.** It gets your sentence, what the search found, and a small set of tools.
- **Code decides what is allowed.** The model asks for a step, the code says yes, no, or "ask first", does it, and reads back whether it worked. A model can be fooled, so it never decides about rights.
- **Nothing is claimed that didn't happen.** What it says it has done is held against a record of what was really done.

It is one person's own tool, still being built. Expect rough edges.

![The dashboard: the time, the logo made of dots, and the field to write in](docs/pictures/dashboard.png)

![The universe: subjects as galaxies, projects as glass planets on thin orbits, and agents as small bubbles round the logo](docs/pictures/universe.png)

Both pictures show the invented example that comes with it.

## What it does

- **Understands your own words.** Short, surely known commands run at once in code. A longer sentence is first understood as a whole: a local model sees what is open and says what you mean, as a few ready steps, and code does them and checks each one. What no step fits goes to a model that works with a small set of tools until it is done. The models are local, through Ollama.
- **Begins while you talk.** Your words are shown as you say them, and at a short pause it already works out what you mean. Nothing is done before you let go of the key.
- **Draws graphs** from numbers you say or from a table in a file. Code draws them, and a number that nobody gave is refused.
- **Does what you ask on the PC.** Files, documents, windows, sound and the calendar, with undo. It asks once before paying, installing, deleting for good, sending or publishing.
- **Remembers, and shows where from.** One search over facts, your talk, notes and chosen folders, by words and by meaning. When it finds nothing, it should say so.
- **Sees the window in front when you ask**, can show you where to click, and can take over the mouse and keyboard. Moving the mouse pauses it, and Esc twice ends it. Right in about four of five tasks, so watch it.
- **Works on later.** Reminders, goals, research where each claim has a source, and quizzes from your notes.
- **Has a code window** with files, search, Git, and an agent's changes side by side.
- **Has PowerShell built in**, one button or "open PowerShell" away. It marks the command that failed, and a local model can explain why.
- **Listens and speaks on the PC.** Hold a key to talk. Parakeet v2 writes what you said, Kokoro reads the answer aloud. No sound leaves the PC.
- **Knows your vaults.** Plain Markdown folders, such as Obsidian vaults. One file, `VAULTS/vaults.json`, holds the one name, place and symbol of each project.
- **Steers programs** through cards in `apps/cards.json`. Each command says how it checks its own result, and whether it needs a yes.
- **Gives jobs to agents** with fixed rights (`agents/access.json`). A guard written in code decides, never a model. Their programs run in a closed box made by Windows itself.
- **Shows it as something alive.** A dashboard with a logo made of moving dots, and a smooth universe of glass planets, where subjects are galaxies and projects are planets.

## Start

You need Windows 11, Python 3.13 and [Ollama](https://ollama.com). A graphics card with 12 GB memory is enough for the local model below.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen3.5:9b
ollama pull embeddinggemma-2
.venv\Scripts\python.exe app.py
```

It makes `Documents\Corvigilium` with an empty vault called "My notes". Say **"make me an Obsidian vault called Garden"** for another one, and "add a project called ..." for your first project.

To look around first, with invented notes and projects:

```powershell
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
- It speaks and hears English only. The time zone is your PC's. Holidays are built in for Norway only; for another country, add a calendar file (.ics) with them.
- Web pages open in your usual browser, and "pause" and "next" work with whatever plays in Windows. The cards for Liner (music) and Zen Browser in `apps/cards.json` are examples of how a program gets commands of its own.
- It runs on local models. This copy has no Claude sign-in, because Anthropic doesn't let other developers offer one.

Two sister projects: [Vestigium](https://github.com/Extinxi/vestigium) is the small version that runs inside Claude Code and Codex, and [Spatium](https://github.com/Extinxi/spatium-zen) is the same look for Zen Browser.

Free for your own use. See [LICENSE.md](LICENSE.md) and [CREDITS.md](CREDITS.md).

# Setting it up

## What you need

| Program | Needed? | What for |
| --- | --- | --- |
| Windows 11 | Yes | The window, the voice key, the closed box and the control of programs use Windows' own parts |
| [Python 3.13](https://www.python.org/downloads/) | Yes | The app is written in it |
| [Ollama](https://ollama.com) | Yes | Runs the language models on your PC |
| A graphics card with 12 GB | Recommended | With less, choose a smaller model, or expect to wait |
| About 25 GB of free disk | Yes | Mostly for the models |
| [Git](https://git-scm.com) | For the code window and the builder | Shows and takes back changes |
| [Node.js](https://nodejs.org) | For its own browser, and some connectors | Runs the parts in step 5 |
| [Firefox](https://www.mozilla.org/firefox/) or a browser built on it | For work on web pages | It gets a profile of its own, so your sign-ins stay out of it |
| [LibreOffice](https://www.libreoffice.org) | No | Turns documents it makes into PDF, and lets it look at the result |
| [Obsidian](https://obsidian.md) | No | A good way to read the notes. They are plain Markdown, so any editor works |

The models:

| Model | Size | What for |
| --- | --- | --- |
| `ollama pull qwen3.5:9b` | 6.6 GB | Orders, questions and agents. What the [numbers](NUMBERS.md) were measured with |
| `ollama pull gemma4:12b` | 8 GB | Another good one for talking |
| `ollama pull embeddinggemma-2` | 1.3 GB | Search by meaning. Without it, only words are searched |
| `ollama pull hf.co/mradermacher/GUI-Owl-1.5-8B-Instruct-GGUF:Q4_K_M` | about 6 GB | Finding places in a picture, when it takes over the mouse |

## 1. The app
Follow "Start" in the [README](../README.md). Closing the window hides it; Quit is in the menu by the clock.
`python app.py --plain` opens a simple page without 3D. `python -m tools.shortcut` makes a shortcut on the desktop.

## 2. Your own notes
**You need to do nothing.** When it finds no notes, the app makes `Documents\Corvigilium` with one empty vault. In it stand `Home`, and `How this vault works`, which says what each folder is for:

| Folder | For |
| --- | --- |
| Inbox | What has no place yet |
| Notes | What you want to know again |
| Projects | One note for each project |
| Memory | What Corvus knows about you, one line for each fact |
| Private | A folder for each topic that must stay on this PC |
| Templates | The beginnings of new notes |

This is only a beginning. Rename, add and remove as you like, and write in `How this vault works` how you want it. `inbox` and `private` in `vaults.json` say which folders those two are.

**More vaults:** say "make me an Obsidian vault called Garden". **In Obsidian:** choose "Open folder as vault". **A vault you have already:** close the app, move the vault's folder into `VAULTS`, and add it to `vaults` in `vaults.json`: `{"name": "My vault", "folder": "My vault", "inbox": "Inbox"}`.

The main folder looks like this:

```
Main folder
├── VAULTS
│   ├── vaults.json      the list of vaults, subjects, groups and projects
│   ├── My notes         the first vault, called the hub
│   └── Garden           another one, if you want
└── PROJECTS             your code, one folder for each project
```

It can lie anywhere. Move it, and write the new place in `%LOCALAPPDATA%\Corvigilium\settings.json`:

```json
{ "main": "D:/My folder" }
```

`CORVIGILIUM_MAIN` and `CORVIGILIUM_DATA` win over that file, which is useful for trying things.

In `vaults.json`: `buildings` are subjects, `groups` lie inside them, and `projects` lie in either. Ids are never reused. `symbol` is an SVG in a vault; only its lines are drawn. `also` holds other words that should find it, and `means` is shown when you point at it. Home places (`home`) are given out by `registry.add`.

Dates in school notes come from a vault named `School`, folder `Subjects`. Change them in `core/calendar.py`.

## 3. Voice
1. Listening: `.venv\Scripts\python.exe tools\get_parakeet.py` (about 640 MB).
2. Speaking: put [kokoro-v1.0.onnx](https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx) (about 325 MB) and [voices-v1.0.bin](https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin) (about 28 MB) in `models\hf\kokoro`.
3. Hearing when you are done talking: `.venv\Scripts\python.exe -m voice.turn` (9 MB).
4. Hold the button or Right Ctrl and talk. Listening for its name is off until you turn it on.

## 4. The closed box
Optional. Scripts that a model writes run in a closed box with a Python of its own:
```powershell
py -3.13 -m venv $env:LOCALAPPDATA\CorvigiliumBox\venv
& $env:LOCALAPPDATA\CorvigiliumBox\venv\Scripts\python.exe -m pip install pillow==13.0.0 pillow_heif==1.9.0 pypdf==7.4.2 python-docx==1.2.0 openpyxl==3.1.5 python-pptx==1.0.2 lxml==6.2.1 xlsxwriter==3.3.7 pypdfium2==5.16.1
```
Try it with `.venv\Scripts\python.exe -m tools.box_check`.

## 5. Its own browser
Optional, for tasks on web pages. It needs Node.js and Firefox or Zen, and uses [Mozilla's own tool](https://firefox-source-docs.mozilla.org/ai-agent-tools/firefox-devtools-mcp.html):
```powershell
$to = "$env:LOCALAPPDATA\Corvigilium\tools\browser"
New-Item -ItemType Directory -Force $to
'{"private":true,"dependencies":{"@mozilla/firefox-devtools-mcp":"0.11.0"},"overrides":{"ws":"8.23.4","@modelcontextprotocol/sdk":"1.32.3","@hono/node-server":"2.2.0"}}' | Set-Content "$to\package.json" -Encoding ascii
npm install --prefix $to
```
The `overrides` replace three parts that had known security holes with the versions where they are closed. It runs without a window and with a profile of its own. Nothing from your own browser is used.

## 6. Claude
This copy has no Claude sign-in. [Anthropic's rules](https://code.claude.com/docs/en/legal-and-compliance) don't let other developers offer a claude.ai login in their own apps. The local models do the work. The code that talks to Claude is still here to read.

## 7. Tests
```powershell
.venv\Scripts\python.exe -m unittest
```
They use temporary folders and a fake PC, so nothing of yours is touched. For the page itself, install `playwright-core` and a Chromium, then:
```powershell
node tools\design_check\example.js out
```

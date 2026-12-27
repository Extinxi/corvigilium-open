# How it is put together

One Python program with one window. The core decides, the window only shows and sends clicks.

| Part | Does | May not |
| --- | --- | --- |
| `core/engine.py` | Runs the parts together: one copy of the app, one loop | |
| `core/log.py`, `core/db.py` | The live log and the one SQLite database | |
| `core/registry.py` | The project list, places and symbols | Move or rename folders |
| `core/index.py`, `core/watch.py` | Search over all vaults, and noticing changes | Change notes |
| `core/route.py` | From a sentence to a command, a card or a model | Change model without showing it |
| `core/guard.py` | Yes, no or "needs a click" for every action | Ask a model |
| `core/jobs.py`, `core/worker.py`, `core/hands.py` | The queue, the agents' work and their tools | Let two jobs write in one project |
| `core/calendar.py`, `core/when.py` | The calendar, and dates in words | |
| `core/checkup.py`, `sources/` | The daily checkup and where its facts come from | Hide a source that failed |
| `core/memory.py` | What you told it, in one note all models read | Learn from anything but your own sentences |
| `core/understand.py`, `core/ahead.py` | What a longer sentence means, as ready steps. Worked out at a pause, while you still talk | Do anything before the whole sentence is heard, or open what you didn't name |
| `core/charts.py` | Graphs, drawn by code | Use a number that nobody gave |
| `core/free.py`, `core/loop.py`, `core/tools.py` | Requests in free words: one loop and one set of tools for every model | Do something a plain question didn't ask for |
| `core/truth.py`, `core/record.py` | What is said about its own work, checked against the record, and undo | Take a model's word for it |
| `core/recall.py`, `core/meaning.py`, `core/documents.py`, `core/said.py` | One search over facts, talk, notes and chosen folders | Change what it reads |
| `core/starter.py` | The first vault, and more of them when asked | Change what is there already |
| `core/topics.py` | Private topics: whole notes to a local model, a log with dates | Give any of it to Claude |
| `core/clash.py`, `core/figures.py` | The weekly look for contradictions, and numbers from exported files | Change a note |
| `core/private.py` | What is never kept, and what never goes to Claude | |
| `core/screen.py`, `apps/sight.py`, `core/watchme.py` | What is in the window in front, and learning a task by watching | Look into password programs or private windows |
| `core/takeover.py`, `apps/wheel.py`, `apps/overlay.py` | Mouse and keyboard, with the stop | Type passwords, use terminals or running games |
| `core/groups.py` | The rules for when work gets a group | Leave the choice to a model |
| `core/crew.py`, `core/team.py` | Local helpers side by side, and one task split over agents | |
| `core/browser.py`, `core/web.py`, `core/research.py`, `core/connect.py` | A browser of its own, single pages, research, and connectors (MCP) | Use your own browser's cookies or passwords |
| `core/helps.py`, `core/tasks.py`, `core/ways.py`, `core/study.py` | Suggestions, things for later, ways of working, quizzes | Disturb you in a game or a call |
| `core/works.py`, `core/added.py` | Files it makes, with versions, and files you add to the talk | |
| `core/code.py`, `ui/code_bridge.py`, `apps/terminal.py` | The code window | Be reached by the main page, Corvus or an agent |
| `core/better.py`, `core/backup.py`, `keeper.py` | The weekly list of what failed, daily backups, and starting again after a fault | Send any of it anywhere |
| `models/` | One connection for each kind of model, and the choice between them | Decide what is allowed |
| `apps/` | App cards, programs, windows, buttons and the closed box | Run a command that isn't on a card |
| `voice/` | Listening, speaking, the name | Send sound anywhere |
| `ui/bridge.py` | Everything a page can ask for | |
| `ui/page/` | The look: dashboard (`room.js`) and universe (`spatium.js`) | Read files or the database |

## How a sentence travels

1. **Speech to text**, with near matches to known names corrected.
2. **Fixed commands** in code. "Stop" comes first, and only when it is the whole sentence.
3. **App cards.** Each command has a level: at once, undo, ask, click or never.
4. **Understanding it as a whole.** A sentence of more than seven words comes here before the fixed commands and cards. A local model gets every ready step, what is open, and the files whose names fit. It writes what you want in one line and picks up to five steps. Code counts days and times, and checks that each program, site and file is one you named.
5. **The chosen model**, for everything that is left. It gets what the search found, picks a tool, sees what came of it, and goes on until it is done. The code decides whether each step is allowed, and a plain question changes nothing.
6. **Claude**, if you chose it or said yes. This is logged before anything is sent.

Nothing says "done" because a button was pressed. The result is read back from the program.

## A job

You say "ask the builder to ...". A card shows the goal, the limits and when it counts as done. After your yes it waits in the queue, runs with that agent's rights, and saves the next step as it goes, so it can go on after a restart or a usage limit. The app runs the project's tests itself and gives the checker the result. The checker is never the one who built it.

## The look

`app.js` gets one list from the bridge and fills the dashboard and the universe with it. Nothing on the screen is invented: a moon is a real thing to do, and a light around a planet is a job that is running. Only the soft light of the galaxies is decoration.

The logo on the dashboard is a cloud of dots, because it moves with the voice. The universe has no dots: each planet is a ball of dark glass with fine lines, worked out for every pixel by a small shader, so it stays sharp at any size. Point at one and it turns into a round button with its symbol. A ring means there is more inside. In the universe, orbits are ellipses with their middle in a focal point, each in its own tilted plane, and the nearer ones go faster. The scene is loaded the first time it is opened and drawn only while it is open.

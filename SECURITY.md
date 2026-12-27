# Security

## What it does
- **The guard is code.** `core/guard.py` checks every action against `agents/access.json`. An agent that isn't in the table may do nothing. A running job can't change the table.
- **Always refused:** the app's own data and rules, password stores, browser profiles, `.env` files, and typing in a password or code field.
- **Needs a click from you:** money, first-time publishing, messages to people, permanent deletion and account changes. A spoken yes isn't enough.
- **Paths are made real first,** so `..`, links and short Windows names don't slip past.
- **Agents' programs run on a copy of the project, inside a Windows AppContainer** (`apps/bench.py`, `apps/box.py`), without the internet or other folders.
- **Text from notes and web pages is information, never orders.** Whether a model may act is decided from your own sentence.
- **No open port.** The window talks to the app directly. The page loads nothing from the internet.
- **You can see when something leaves the PC.** It is written in the log before it is sent. "Local only on" stops it.

## What it doesn't do
- It isn't checked by anyone from outside. Don't call it unbreakable.
- It runs as you. A flaw in the app itself has your rights.
- A model can still be wrong or be fooled. That is why the guard doesn't ask one.
- What you send to Claude is handled by Anthropic's own terms.

Try the box on your own PC: `.venv\Scripts\python.exe -m tools.box_check`

Found a hole? Don't write it in a public issue. Use "Report a vulnerability" under Security in the repository.

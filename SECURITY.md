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

## The usual holes in apps written with AI, and how it stands here
This app was written with AI, so it was checked on 27 December 2026 against what others have found in such apps. The numbers come from companies that sell security, so read them as a direction.

| What often goes wrong | Here |
| --- | --- |
| **Databases that anybody can read.** [UpGuard](https://www.upguard.com/blog/everything-everywhere-systemic-data-exposure-in-supabase-apps) found 16,326 open ones, and 1,582 of them held real passwords or keys | There is no database on the internet. Your data is a file in your own Windows account |
| **Keys in the page's code**, and **sign-in that only the browser checks** ([Wiz](https://www.wiz.io/blog/common-security-risks-in-vibe-coded-apps)) | No keys, no accounts, no admin page and no standard password exist. The files and the whole Git history are searched for keys |
| **Inside tools that are open to everybody** ([Wiz](https://www.wiz.io/blog/common-security-risks-in-vibe-coded-apps)) | The app opens no port. Ollama has no password, so the app warns you when other devices can reach it |
| **Text that becomes code on a page.** AI wrote this one unsafely [86% of the time](https://sdtimes.com/security/ai-generated-code-poses-major-security-risks-in-nearly-half-of-all-development-tasks-veracode-research-reveals/) | Every value is made harmless before it is shown, and the pages may load nothing from outside |
| **Packages that don't exist, or were swapped.** About [one in five](https://labs.cloudsecurityalliance.org/research/csa-research-note-ai-codegen-vulnerability-debt-20260406-csa/) that AI suggested didn't exist | Every Python package has a fixed version and a checksum. pip refuses anything else |
| **A web page that gives the assistant orders** | After it has read your own text, it opens no address and no search that you didn't say yourself. Buying, sending and signing in wait for you |
| **A web page that reaches into your home network** ([an example from 2026](https://www.csoonline.com/article/4214156/nemoclaws-ai-can-be-poisoned-through-a-browser-tab.html)) | Addresses inside the PC and the home network are refused, also when a site sends the browser on to one |

Put right that day: the last point for its own browser, the checksums, the warning about Ollama, and three outdated parts in the browser tool. One known fault is left, in Pillow's `ImageMath`. It has no fixed version yet, and this app never uses that part.

Look for yourself, at any time: `.venv\Scripts\python.exe -m tools.safety`. It searches for keys, open doors and libraries with known holes. Only the names and versions of public libraries are sent, to [osv.dev](https://osv.dev). With `--here` nothing is.

## Suggestions: what you can do
1. Run `python -m tools.safety` once a month, and after you change the code.
2. Leave Ollama on this PC only. Don't set `OLLAMA_HOST` to `0.0.0.0`, and don't open its port in your router.
3. Turn on disk encryption in Windows. The app's data isn't encrypted by itself, so somebody with the disk or your Windows account can read it.
4. Turn on two-step sign-in on GitHub, and on every account the app's browser or a connector may use.
5. Add only connectors you trust. A connector is a program that runs as you, outside the closed box.
6. If you build a website from this: put the sign-in and the rights on the server, never in the page. Deny everything first and open one thing at a time. Then try to read another user's data yourself before others do.
7. If a key ever ends up in Git, make it useless where it came from. Deleting the line isn't enough, because the history keeps it.
8. Have a person who knows security read it before you trust it with anything important. That hasn't been done.

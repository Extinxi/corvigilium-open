# User guide

What you can say or press, and what happens then. Set it up first: [SETUP.md](SETUP.md).

You can always use your own words. The sentences here are examples, not commands to learn.

## Talking to it
- **Write** in the field at the bottom, or **hold Right Ctrl** and talk. Your words show while you talk. Let go when you are done.
- **Ctrl+Alt+C** opens a small window over any program, for a quick question about what you are looking at.
- **"Stop"** ends whatever it is doing, also while it answers.
- **"Undo"** takes the last thing back: files, calendar entries, settings.
- Settings can turn on listening for its name. It is off until you do.

## What you can ask for

| You want | Say something like |
| --- | --- |
| Files | "Put all the PDFs in my downloads in a folder called School", "find the essay about bees", "throw away the old installer" |
| Programs and windows | "Open Paint", "put the browser on the left", "close everything except the music" |
| The PC | "Turn it down to 20", "set a timer for ten minutes", "what takes the most space?" |
| Calendar | "Dentist on Friday at two", "move the dentist to Monday", "what do I have this week?" |
| Notes | "What did I decide about the logo?" The answer says which note it comes from |
| A vault | "Make me an Obsidian vault called Garden" |
| Contradictions | "Look for contradictions in my notes", "what contradicts?" |
| Graphs | "Make a graph of what I spent: food 1200, games 300 and clothes 650", "make a graph of the numbers in money.csv" |
| Again, or a bit more | "Turn it down", then "a bit more", "less" or "again" |
| The page in front | "Scroll down", "zoom in", "find the word price on this page", "click Save" |
| Numbers | Add an exported file (CSV or Excel) and say "add these numbers to my game". Then "how are my numbers?" |
| Remembering | "Remember that the bike is at the workshop", "what do you know about the bike?", "forget that" |
| Later | "Remind me tomorrow at six", "every Friday, tell me what is left", "tell me when there is a new version of Blender" |
| The web | "Look up when the library closes", "research electric bikes under 10,000", "play rain sounds on YouTube" |
| Making things | "Make a Word document about volcanoes", "make a small app that counts my reps" |
| Studying | "Quiz me on chapter two", "make cards from my notes about cells" |
| The screen | "What does this mean?", "show me where I turn that off" |

## Letting it use the mouse
Say **"take over and ..."**, for example "take over and fill in this form". Only "click Save", or another button you name, presses that one button once. Without such words it never touches the mouse.
- Move the mouse to pause it. Press **Esc twice**, or say "stop", to end it.
- It stops and asks before it pays, sends, publishes, installs, signs in or deletes for good, also when that would happen with a key.
- It never writes passwords or codes, never uses terminals, and never plays a running game.
- It is right in about four of five tasks. See [NUMBERS.md](NUMBERS.md).

## Agents, for larger work
"Ask the builder to add a dark theme to the example project" shows a card with the goal, the limits and when it counts as done. **Nothing starts before you say yes.** Then it works by itself, and you can go on talking.
- "Show the agents", "pause the builder", "tell the builder to use blue".
- "Split this over three agents: ..." for tasks with parts that don't depend on each other.
- When it is finished you see what changed, and can take it back.

You don't have to choose how many. Easy questions are answered by one. Long reading, broad research and work in several projects get a group by themselves. In the universe, agents of the same kind stay near each other, a team at work is joined by threads, and helpers that read circle round Corvus.

| Agent | May read | May change |
| --- | --- | --- |
| Librarian | Your vaults | Your vaults |
| Builder | The project and the vaults | The project |
| Checker | The project | Nothing |
| Helper | Your own folders, such as Downloads | Moves files there |
| Researcher | What the order holds, and the web | Nothing |
| Analyst, guard | The files the order names | Nothing |

## When it asks you
It asks once, when everything else is ready, before it pays, sends to other people, publishes, installs, signs in or deletes for good. If more than 20 files would change, it shows the plan first. A plain question changes nothing.

## What it knows about you
- "What do you know about me?" shows the facts, with where they came from. "Forget ..." removes one.
- "Keep that private" means it is never sent to Claude. A note with `private: true` at its top, or a marked folder, works the same way.
- Passwords, card numbers and ID numbers are masked before anything is saved.
- **Local only**, in Settings, keeps every answer on this PC.

## Private topics
For what nobody else should ever get, such as money or a diary.
- **"Make a private topic called Money"** makes a folder in Private. Every note in it has `private: true` at its top.
- `asks:` at the top of a note holds the words in a question that open it, for example `asks: [budget, savings]`. "How much is in my budget?" then gets that whole note, and only a model on this PC reads it.
- **"Log savings 1200"** writes a line with the date in the topic's log, when `savings` is one of its words. "Undo" takes it away.
- **"Add this to my money notes: ..."** takes words, a file or a picture.
- Calendar entries whose details begin with "Private" are kept away from Claude too.

## Contradictions
Once a week, while you are away, it compares facts and notes that are about the same thing. It only tells you, and both quotes are looked up in the texts first. It changes nothing.

## The two views
- **The dashboard**: the day, what waits for you, and who is working.
- **The universe**: scroll down, or say "open the universe". Subjects are galaxies and projects are planets. Point at one to see its symbol, and click to open it. A ring means there is more inside. A moon is a real thing to do. The small bubbles are the agents.

## PowerShell
Press "PowerShell" on the dashboard, or say "open PowerShell". It opens in the app. "Open Windows PowerShell" opens the program instead.
- A red line marks a command that failed. Ctrl+Up and Ctrl+Down go from command to command.
- "Copy the last answer" copies what the last command wrote.
- "Explain" sends the lines you have marked, or the last command that failed, to a model on this PC. It runs nothing.
- Corvus and the agents can't write in it.

If 3D doesn't work on your PC, it opens a plain page with the same functions.

## When something is wrong
- "That's wrong" after an answer saves it on the list of things to improve. A weekly list shows what failed.
- It says "I don't know" when it finds nothing. That is meant.
- Closing the window hides it. Quit is on the sign by the clock.
- A backup is made each day and tested by restoring it. To get one back: `python -m core.backup restore <the backup> <an empty folder>`, and do what it says at the end.

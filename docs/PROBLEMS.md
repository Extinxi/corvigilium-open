# What went wrong, and how it was solved

Numbers are from one ordinary gaming PC and small tests.

## Models

| Problem | Cause | Solution |
| --- | --- | --- |
| "What is X?" made the model write a note | Local models use tools nobody asked for | Code reads your sentence. Unless it is an order, the model may only answer |
| A question was answered in Russian | The speech model, which knows many languages, wrote "Open YouTube" in Russian letters, and the model answered in kind | A speech model that knows only English, and `core/english.py` checks every answer before it is shown |
| The calendar lost the time you said | The model left out "at 6" | Your own words win: `core/when.py` reads day and time, and the model can't change them |
| "5 March 2028" landed in the wrong year | Years in dates were never read | `core/when.py` reads them |
| The whole PC lagged | Ollama kept three models loaded at once | Only one is loaded at a time, and a game gets the graphics card |
| A model said "done" when nothing had happened | It pressed the wrong thing, or nothing. One model got 0 of 3 tasks and said it was done | Every command reads its result back. Button work always goes to the model that got 3 of 3 |
| A model mixed up numbered choices | The numbers in the list looked like a calculator's digits | It picks things by name |
| The first answer took 17 to 19 s | The model was being loaded | It wakes when the window opens, and fixed commands work meanwhile |
| Fixed commands caught sentences they didn't understand | A pattern fitted half of the sentence | A fixed command must cover all of it, and each name in it must be one real thing. Otherwise a model gets it |
| "I'm working on it", while nothing ran | Models like to promise | `core/truth.py` finds such sentences and puts in what the record says |
| "I don't know", though the note was found | Only short pieces of the notes were given | Before it gives up, the nearest notes are read whole, once |
| It worked "until the folder has the signed contract", and wrote a contract itself | Making the file was the shortest way to the goal | When files are to be put in place, nothing may be made up |
| Research found nothing in pages that had the answer | Forms were filled in with full randomness | Little randomness, and one second look when an answer is empty |
| "Write a letter" was saved as a note, or as facts about you | The model took the tool for notes for the place to write | A text you ask for is shown in the answer, unless you ask to have it saved |
| "Set the oven to 200" was cut out as a false claim | The check took it for "I have set" | Only short sentences without a subject count as claims |
| A question began a quiz, and the quiz took the next fourteen questions as answers | It held the word "ask me" | A quiz begins only when you ask to study, and a new question leaves it |
| A model called a task stuck after it had finished it | It judged by one picture | It is asked once more, with what was done |
| The right note was in front of the model, and it said it couldn't find the file | It had tools for searching, so it searched | Questions about private topics get the notes and no tools |

## Voice

| Problem | Cause | Solution |
| --- | --- | --- |
| The app ended by itself twice in one night, both times while it spoke | Not proven. The microphone and the voice could open and close the sound device at the same moment, and the sound library doesn't guard against that | One at a time at the sound device, and `faults.log` names the place if it happens again |
| The app ended once more, without speaking | The writer of `faults.log` listed every thread while the others ran on, and that made the writer itself fault. It was also told about thousands of harmless faults in other programs, which hid the real ones | `core/faults.py` writes down only the thread with the fault, and takes out what was dealt with. A test does the same thing on purpose: the old way failed three of three times, the new way none |
| Own names came out wrong, also as two words | The speech model doesn't know them | Names from the project list are matched by sound, also across two words, and never inside ordinary sentences |
| Silence before a spoken answer | It waited for the whole text | It begins at the first natural pause while the rest is written |

## Programs

| Problem | Cause | Solution |
| --- | --- | --- |
| Some programs couldn't be opened | A fixed list of names never fits a PC | The Start menu is read, an exact name wins, and it asks if several fit |
| Files weren't found | Windows shows translated folder names | The real folder is asked for from Windows |
| Buttons weren't found | Windows was in another language | Buttons are found by their id, not their text, where they have one |
| Undo couldn't be sure of the right song in a long playlist | A song was looked for by what was easy to see | It looks for the exact song in the whole list |
| "Stop" didn't work for four minutes | A question to a program that hung held everything up | Such questions run by themselves with a time limit: `core/soon.py` |
| The terminal opened a local port | The usual way in the package does that | The level below it is used, which needs no port |
| A form with two fields went in circles for 40 s | The model clicked the right field and then gave the wrong field's number | The click counts, and the report says which field was written in: 11 to 16 s |
| A word stood in the search field, but was never sent | The model knew that Enter was missing, but pressed the field, and was told to write again | The answer to that says what presses Enter: 12 s and right, against stuck |
| The marks it draws couldn't be seen on a light window | They were white | A dark edge under the white line |
| Pointing took 10 s each time | Two models don't fit in 12 GB beside the screen's own memory, so they take turns | Named buttons and read text are used first, and the pointing model gets a small context |
| It clicked the same field again and again | It didn't see that a click in a field had worked | A click in a field counts as done, and it is told when it repeats itself |

## Agents

| Problem | Cause | Solution |
| --- | --- | --- |
| Reading a command's text can't show everything it will do | A shell command can be written in endless ways | Programs run on a copy, in an AppContainer. Windows holds the line |
| A model called failing work finished | It judged itself | The app runs the tests, and another agent checks |
| A small question waited 43 s while agents worked | They held the model | Background work lets go at once when you say something, and asks again afterwards |
| Every turn between an agent and the talk took 14 s extra | They asked for different context sizes, so the model was loaded again | One size for both |
| "Let agents work side by side" always failed in the real app, and no test saw it | A text and a function in the same class had the same name | The function has a name of its own, and a test goes the whole way from the sentence to the card |
| Eight long files were read one by one, for a minute, and the answer was wrong | The model chose the way itself | Code refuses single reading of such files and points to the helpers |
| An agent did the same step ten times | Nothing told it so | It is told what it has seen before, and that the answer won't change |

## Safety

Found by reading all the code again, and each now has a test in `tests/test_reviewed.py`.

| Problem | Cause | Solution |
| --- | --- | --- |
| A private text could leave inside a web address | One word of the address had to be in your sentence, not all of it | Once private text has been read, every part of the address must come from you |
| A file in a project could open a wide folder to the closed box | The box believed what `pyvenv.cfg` said about where Python is | Only folders where Python is really installed count, and agents can't write in `.venv` |
| Ctrl+Enter and Shift+Delete never asked | Only the names of buttons were checked | Keys that send, delete for good, or press a button that needs a yes, ask too |
| Words in a file could pose as yours | They looked the same to an agent | Your words come with a code that no file knows |
| A network path was looked at before it was refused | Looking came before the guard | The guard comes first, because only looking can send your sign-in |
| "Delete that" removed the only entry in the calendar | "That" was read as any entry | Such words are about the talk, and a calendar entry must be named |

## The look

| Problem | Cause | Solution |
| --- | --- | --- |
| Colours, names and groups didn't match | Each page had its own list | One list, and a check that reports what doesn't match |
| On a phone, clicks on a subject did nothing | An invisible box lay on top | The row lies above it, and the page check clicks like a person does |
| In the universe, dragging failed when it began on a name | The name took the pointer | A drag may begin on a name, and only a still press counts as a click |
| Names of planets behind the open one were drawn on top of it | Names lie on the page, not in the scene | A name is hidden when a nearer body covers it, and moves above its planet when there is no room below |
| Galaxies ran off a narrow screen | The camera was set for a wide one | The distance follows the shape of the screen |

## Not solved, or not tried

- Taking over still fails in about one of five tasks. See [NUMBERS.md](NUMBERS.md).
- The universe hasn't been used with a finger on a touch screen.
- Local models are still slow with long questions about notes.

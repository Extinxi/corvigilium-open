# What was measured

On one ordinary gaming PC: a graphics card with 12 GB, 31 GB RAM, Windows 11. All with the local model `qwen3.5:9b`, on pretend data unless it says otherwise. These are small tests by the people who built it, and a small model varies from run to run. The faults that were found have been put right since, so a number "after" is on tasks that were seen before.

| What | Result |
| --- | --- |
| Requests in free words | 38 of 40, nothing unasked, nothing falsely called done |
| **24 new requests, written by somebody who hadn't seen the code** | **16 of 24 the first time.** 22 after the kinds of mistakes were put right |
| **24 more, written after that** | **15 of 24 the first time.** 23 after |
| **The 30 requests among 40 spoken sentences, after a sentence is understood as a whole first** | **20 of 30 the first time**, 12 with the version before |
| **24 more, at the very end** | **21 of 24 the first time**, 15 with the version before. Nothing unasked, nothing falsely called done |
| Wait after letting go of the key, short spoken orders | 0.45 s in the middle, 1.46 s before it began while you talk |
| A graph from a table in a file | 3.3 s |
| Everyday jobs, each in three wordings | 32 of 33, and 29 with the newest version. Looking things up and comparing is the weak part |
| Questions about the window in front, ten programs | 19 of 20 (14 in the first run) |
| Questions about added pictures | 15 of 15 |
| Files, documents and pages | 13 of 14 |
| An answer rests on the right note (the author's own notes) | 28 of 30 |
| The same with 16 questions nobody had looked at before | 12 of 16 |
| "I don't know" when nothing is there | 10 of 10 |
| Questions answered from private notes (`gemma4:12b`) | 12 of 12, after the first try had 9 of 12 |
| Contradictions, 16 made-up pairs | 4 of 6 found, and no false alarm in 10 that fit together |
| Goals, research, two voices and web tasks | 8 of 8 (2 of 8 in the first run) |
| One agent or a group, 18 requests | 18 right (15 before the rules). All 9 easy ones stayed with one |
| **The same with 24 new requests from somebody who hadn't seen the rules** | **19 of 24 the first time.** 23 after |
| Three agents share one task | All parts right, 116 s with every check |
| Tasks in the code window | 4 of 4 (2 of 4 before it read the files first) |
| Taking over mouse and keyboard, hidden desktop | 16 of 20, middle 14 s |
| The same with the real mouse | 17 of 20, middle 16 s |
| Stop while a model hangs | 20 of 20, within half a second |

The bold lines say most. On wordings nobody had prepared for, between two of three and seven of eight come out right the first time. The others mostly end in a wrong answer or a question. Expect those numbers, and not the high ones, on your first day.

## Weak
- **Taking over**: a calculator that draws its own small buttons, sliders that show no number (one that shows its number is slow, about 100 s, but was right 2 of 2 times), and anything where the graphics memory is full, because two models then take turns.
- **Long, hard thinking and large changes in code.** A local 9B model is clearly weaker than a large one here.
- **Your own notes are not the author's notes.** Expect the search to find less at first when notes are short or have vague titles.

## Not tried
- Another PC, another graphics card, or Windows 10.
- A touch screen, and more than two screens.
- A week of real use with every part on.

## Try it yourself
Set `CORVIGILIUM_DATA` to a temporary folder first.

| Program | Measures |
| --- | --- |
| `python -m tools.try_free qwen3.5:9b` | Requests in free words. `--daily` for the everyday jobs, `--fresh`, and `--fresh2` to `--fresh6`, for the new wordings. `--plan --real` runs it as the window does |
| `python -m tools.try_talk qwen3.5:9b` | The wait after letting go of the key |
| `python -m tools.try_screen qwen3.5:9b` | Questions about the window in front |
| `python -m tools.try_pictures qwen3.5:9b` | Questions about pictures |
| `python -m tools.try_long qwen3.5:9b` | Goals, research, two voices, web tasks |
| `python -m tools.try_split qwen3.5:9b` | One agent against several helpers |
| `python -m tools.try_groups qwen3.5:9b` | Whether the right work gets a group. `--fresh` for the new wordings |
| `python -m tools.try_sayings` | Thousands of ways to say the same orders, without a model |

# Why it is built this way

Each choice, what else was tried or looked at, and where the knowledge came from. When someone had already measured the same thing on a similar PC, that was used instead of a new test.

## Language models

| Choice | Instead of | Why |
| --- | --- | --- |
| Local models first | A cloud model for everything | It costs nothing for each question, works without the internet, and your notes stay on the PC |
| [Ollama](https://ollama.com) | [llama.cpp](https://github.com/ggml-org/llama.cpp)'s own server | Tried side by side with the same model file on a 12 GB card. Speed was about the same (58 and 61 tokens a second), Ollama's first word came sooner in a talk (0.10 to 0.19 s against 0.15 to 0.57 s), and it loads and changes models by itself |
| [qwen3.5:9b](https://huggingface.co/QWEN/Qwen3.5-9B) for orders | Larger and smaller ones | It fits a 12 GB card with room for a 16,000 token talk, and used tools best of those tried. A 27B model in 9 GB wrote 17 tokens a second against 61. Another 9B got 14 of 15 pictures right against 15, and once needed 59 s for a question about the screen |
| One loop with thirteen tools | A command for each thing you can ask | Fixed commands caught sentences they only half understood. They are kept as short cuts, for sentences they cover completely |
| A longer sentence is understood as a whole first | A pattern for each new wording | Each pattern helped only the wording it was made for. With new sentences from somebody who hadn't seen the code, right the first time went from 12 to 20 of 30, and the wait from 10 to 3 seconds |
| The model picks from ready steps, and code does them | A model that writes every tool call | One short answer instead of several long ones, and it can't count a date wrong or make up a file name |
| Tool calls without a forced format at the same time | Both together | A [published test](https://pub.towardsai.net/ollama-0-34-4-lets-qwen-think-before-json-then-blocks-the-tool-call-5-of-6-parsers-tested-8313c8dfb089) found that the format blocks the tool call for most model types |
| Little randomness (0.2) when a form is filled in | The usual 1.0 | With full randomness, research said "nothing found" about pages that had the answer |
| The same context size for every call | A larger one for agents | Ollama loads the whole model again when the size changes: 14 s, at every turn between an agent and the talk |

## Several helpers at once
On one card, helpers side by side share the same speed. Measured with eight texts of 2,100 words and 24 facts:

| Way | Time | Facts found |
| --- | --- | --- |
| One agent reads everything | 151 s, out of time | 0 |
| Helpers one after another | 48 s | 23 |
| Three helpers side by side | 59 s | 23 |

So long work is divided, but one part at a time, and short texts aren't divided at all (18.8 s alone against 34.1 s with two helpers). What you say goes first: background work lets go of the model at once, and goes on afterwards. A small question then waits 0.1 to 0.5 s instead of 43 s.

## When one agent, and when a group
More agents aren't better by themselves. In [a study of 180 set-ups](https://arxiv.org/abs/2512.08296), a group with a leader did about 81% better on work that can be done in parallel, and every kind of group did 39 to 70% worse on work where each step needs the one before. [Anthropic's research system](https://www.anthropic.com/engineering/multi-agent-research-system) did 90% better than one agent on broad research, with about 15 times the tokens.

So code decides this, by rules you can read in `core/groups.py`. The model doesn't choose by mood:

| Work | Who does it |
| --- | --- |
| A question, one file, short texts, steps that build on each other | One, always |
| Three or more files to read, 40,000 letters or more | Reading helpers, a part each, and one that puts it together |
| Thorough research | Up to five searches, a reader for each page, and code that looks up every quote before one writer answers |
| Parts that belong to different projects | A team, one agent a part, with one yes from you |
| Two parts that change the same project | One agent. Two would write over each other |
| Finished code | Always looked at by another agent than the one that wrote it |

Measured with `tools/try_groups.py` on 18 requests: 15 right before these rules, 18 after them. The rules were written after seeing the first misses. On 24 new wordings from somebody who hadn't seen the rules, 19 were right the first time and 23 after those kinds were added. The nine easy ones went to one agent both times.

## Memory and search

| Choice | Why |
| --- | --- |
| Words and meaning in one search | On 30 real questions, words alone had the right note among the first eight 16 times, meaning alone 27, and both together 29 |
| [EmbeddingGemma 2](https://regolo.ai/embeddinggemma-2-vs-qwen3-embedding-benchmarks/) | The right note first 21 times against 20 for Qwen3 Embedding 0.6B, and faster |
| Notes stay plain Markdown | You can read and change them with any program. The app only keeps an index |
| Facts have a source, a date and a history | A changed fact must give the new answer, and "forget" must really remove it |
| Code checks what the model says it did | A model once got 0 of 3 tasks and said all were done |
| A private note is given whole, and the model gets no tools | With only pieces it missed the answer. With tools it went looking for a file with the note's name, though the text was in front of it. Afterwards twelve of twelve questions were right, in 1 to 5 s |
| Contradictions are asked about twice, with the texts swapped, then once more whether both are about the very same thing. Both quotes must stand in the texts | Without the last question, the only find in real notes was a false alarm. With it, two of six real ones are missed, which is better than a list nobody trusts |
| A new vault starts with six plain folders and a note about how it works | A sorting that fits one person rarely fits another. Everybody can change six folders |

## Seeing and using the screen

| Choice | Why |
| --- | --- |
| Windows' own names for buttons first, then its text recognition, then a picture | The first two are exact and take under 0.1 s. A model that points in a picture takes seconds, and longer when the graphics memory is full |
| [GUI-Owl 1.5 8B](https://huggingface.co/mPLUG/GUI-Owl-1.5-8B-Instruct) for pointing | A model made for it. Together with qwen it got 14 of 20 tasks at a time when qwen alone got 7 |
| No video of the screen | A local model needs about a second for each new picture. The window is read when you ask, or when something happens in it |
| A [separate browser](https://firefox-source-docs.mozilla.org/ai-agent-tools/firefox-devtools-mcp.html) for work on web pages | It never sees the sign-ins and cookies of your own browser |

## Voice

| Choice | Why |
| --- | --- |
| It plans at a pause, before you let go of the key | It takes 0.45 s instead of 1.46 s after you let go. The plan is thrown away if you say more. The idea is from [Freefall](https://github.com/walidboulanouar/freefall) (MIT), and none of its code is used |
| Parakeet TDT 0.6B v2, English only | A model with many languages once wrote an English sentence in Russian letters, and the answer came in Russian |
| [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) | Good English voices on the processor, so the graphics card stays free |
| [Smart Turn v3](https://www.daily.co/blog/announcing-smart-turn-v3-with-cpu-inference-in-just-12ms/) | Tells a pause for thought from the end of a sentence, in milliseconds on the processor |

## Safety

| Choice | Why |
| --- | --- |
| The guard is code and never asks a model | A model can be fooled by a text it reads |
| Programs from a model run in a Windows AppContainer, on a copy | Reading a command can't show everything it will do. Windows holds the line instead |
| The step that reads a page has no tools | A page can't give orders to something that can't act |
| An address must come from your own sentence once private text has been read | Text can leave a PC inside an address, without anything being "sent" |
| No open port | Nothing on the network can talk to the app |

## How it is written
- **Python and Windows' own parts, not Rust.** Nearly all the waiting is for the model, and Ollama already runs that outside Python. Fixed commands answer in under 0.16 s in 11 of 12 tries.
- **[three.js](https://threejs.org) for the logo and the universe**, drawn only while they are seen. The universe takes about 0.7 ms for a picture at 1920 x 1080 on a desktop graphics card.
- **Tests use pretend folders, a pretend PC and scripted models.** They take about a minute and touch nothing of yours. Real models are measured apart, with the programs in `tools`.
- **Orders are said in thousands of ways** to a pretend PC in `tools/try_sayings.py`. The idea is from [hassil](https://github.com/home-assistant/hassil) and [CheckList](https://github.com/marcotcr/checklist).

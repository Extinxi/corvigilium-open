"""Is a small model on the processor good enough for sorting and short summaries, so the graphics card stays free?

    python -m tools.try_small MODEL [--cpu] [--perfect]
30 short texts are sorted into 6 kinds, and 10 texts of about 300 words are summed up in at most 40 words. All of them are invented.
--cpu asks Ollama to keep the model off the graphics card. A copy that lies there already is loaded again without it.
--perfect calls no model: a scripted one gives right answers, which must pass, and then wrong ones, which must fail.
"""
import json
import re
import sys
import time
from unittest import mock

from models import ollama

CONTEXT = 4096
KINDS = {"bill": "money to pay, or a receipt for money paid",
         "meeting": "agreeing, moving or confirming a time to meet",
         "task": "somebody asks the reader to do a piece of work or an errand",
         "delivery": "a parcel or an order that is on its way or waiting",
         "advert": "something is being sold or promoted to many people",
         "personal": "family or friends tell their news, and nothing has to be done"}

SHORT = {
    "bill": ("Your electricity invoice for November is 842 kr. Please pay it by 15 December to account 1503.22.",
             "Receipt: 349 kr was paid by card at Nordby Bike Repair for new brake pads. Keep this for your records.",
             "Reminder: the membership fee of 600 kr for the climbing club has not been paid. It was due last week.",
             "Rent for January, 7 400 kr, falls due on the first. Use reference number 88213 when you pay.",
             "Invoice 2291 from Solberg Dental: check-up and one filling, 1 180 kr, to be paid within 14 days."),
    "meeting": ("Can we move our talk from Tuesday to Thursday at two? Tuesday got crowded for me.",
                "This confirms your appointment with the optician on 9 January at 10:30. Arrive a few minutes early.",
                "Are you free for lunch on Friday? I was thinking half past twelve at the usual cafe.",
                "The parents' evening is set for Wednesday at 18:00 in room 12. See you there.",
                "Let's meet by the station at 8 on Saturday, before we all take the train together."),
    "task": ("Could you water my plants while I am away? The key is under the blue pot.",
             "Please finish the slides for chapter three and send them to me before Monday.",
             "Don't forget to take the bins out tonight, the lorry comes early.",
             "Would you proofread my application and mark anything that sounds odd? It is two pages.",
             "The shed door is loose again. Can you fix the hinge some time this week?"),
    "delivery": ("Your parcel has arrived at the pickup point in the grocery store. Collect it within seven days with code 4471.",
                 "Good news: your order of two desk lamps left our warehouse today and should reach you on Friday.",
                 "The courier will bring your new mattress between 12 and 16 tomorrow. Someone must be at home.",
                 "Shipment update: your book is delayed at the sorting centre and now arrives on Monday.",
                 "We have handed your package to the driver. Follow it with tracking number NB99120."),
    "advert": ("Winter sale! All jackets at half price this weekend only, in every one of our shops.",
               "Try our new streaming service free for thirty days. Thousands of films, cancel whenever you like.",
               "Hungry? Buy one large pizza and get the second for free every Tuesday at Piazza Mia.",
               "Upgrade your phone plan today and get double data. Offer open to new and old customers.",
               "Our spring catalogue is here: garden chairs, grills and parasols at prices you will love."),
    "personal": ("Hi! We got home from the cabin yesterday. The snow was lovely and the dog slept the whole way back.",
                 "Grandpa turned 80 and we had cake in the garden. He laughed at all the old photos.",
                 "Just wanted to say I passed my driving test! I am still smiling.",
                 "The new flat is small but sunny, and the neighbours seem kind. Miss you all.",
                 "Our cat had four kittens last night. They are tiny and grey, and all of them are fine."),
}
TEXTS = [(text, kind) for n in range(5) for kind, texts in SHORT.items() for text in (texts[n],)]

LONG = []


def long(text, *facts, good):
    """`facts` are patterns that a summary must hold. `good` is a summary that holds them, for --perfect."""
    LONG.append(dict(text=" ".join(text.split()), facts=facts, good=good))


long("""Dear members of the Lakeside Rowing Club, I am writing to tell you about a change that the board agreed on at its last meeting, after a long and friendly discussion.
As many of you have noticed, the old boathouse has been showing its age for several winters now. The roof leaks in two places, the doors stick when the weather is damp, and the floor near the water has become soft enough that we no longer let anyone carry a boat across it.
We asked a local builder to look at the whole thing in the autumn. She was thorough and honest with us, and her advice was clear: patching the worst parts would only postpone the problem, and each patch would cost more than the one before.
The board has therefore decided that the boathouse will be rebuilt from the ground up, and that work will begin on 4 March. The builder expects to be finished before the summer regatta, although she has warned us that a cold spring could slow down the pouring of the new floor.
The total price is 480000 kroner. About half of it is covered by our savings and a grant from the municipality, and we hope to raise the rest through a raffle, a few evenings of voluntary work, and the generosity of anyone who is able to give something extra.
While the work goes on, the boats have to live somewhere else. Our neighbours at the sailing school have kindly offered us space in their yard, so all training will move there until the new building is ready. It is a short walk further, and there is less room to change clothes, so please arrive dressed for the water.
I know that some of you are fond of the old house, and I am too. Come and say goodbye to it at our open evening, bring your stories, and help us carry out the last of the old oars.
With warm regards from the whole board, your chair.""",
     r"boat ?house.{0,80}(?:rebuil|replace|new)|(?:rebuil|replac|new).{0,40}boat ?house", r"4(?:th)? (?:of )?March|March 4", r"sailing (?:school|club)",
     good="The rowing club's boathouse will be rebuilt from 4 March for 480000 kroner; meanwhile training moves to the sailing school's yard.")

long("""Hello everyone on the fourth floor. This note is about the kitchen, which I realise is a subject that has caused more messages in our shared inbox than any project we have worked on this year.
First, thank you. Most of you wipe the counter, run the dishwasher when it is full and throw away your own food before it starts to grow things. The problem is the refrigerator, where forgotten boxes pile up behind the milk and nobody quite dares to open them.
After talking it over with the cleaning company, we have agreed on a simple rule. The refrigerator will be emptied every Friday at 15:00, and anything without a name and a date on it will go straight into the bin, containers and all. This is not meant as a punishment. It is the only way we have found that does not ask one of you to judge other people's leftovers.
There are labels and a marker in the top drawer next to the sink. It takes a few seconds to use them, and it will save your favourite lunch box.
Second, the coffee machine. It is being replaced, because the old one has been repaired three times and still makes a noise like a small aircraft. The new machine arrives on 12 January, and Priya has volunteered to show anyone who likes how to clean the milk pipe, which is the part that broke the last one.
Third, a request from those who sit closest to the kitchen door. Please take longer conversations into the small meeting room. Sound carries further than you would think, especially on quiet afternoons, and several colleagues have said that they find it hard to concentrate.
That is all from me. If you have ideas for making the kitchen nicer, such as a plant, a better bread knife or a rota for buying fruit, write them on the list by the window and we will go through it together at the next floor meeting. Kind regards, Tomas.""",
     r"(?:fridge|refrigerator).{0,100}Friday|Friday.{0,100}(?:fridge|refrigerator)", r"(?:name|label|unmarked).{0,100}(?:bin|thrown|discard|remov|toss)|(?:bin|thrown|discard|remov|toss).{0,100}(?:name|label|unmarked)", r"coffee machine",
     good="The fridge is emptied every Friday at 15:00 and unlabelled food is binned. A new coffee machine arrives on 12 January. Long talks belong in the meeting room.")

long("""Notes from the meeting of the Maple Street residents, written down by me because nobody else would hold the pen.
We were nineteen households, which is more than we have ever been, and the reason was of course the parking. Since the new bakery opened on the corner, cars have stood on both sides of the street every morning, and twice the refuse lorry had to turn around without emptying anything.
Mr Haugen from the municipality came to listen. He explained that the street is narrower than the rules now require for parking on both sides, so the town is allowed to change it without a long hearing, but he wanted to know what we thought before drawing up any signs.
The discussion went on for a while. Some wanted a ban along the whole street. Others pointed out that their guests and home nurses need somewhere to stop. The baker, who also came, said that most of her customers stay less than ten minutes and offered to ask them to use the lot behind the church.
In the end a large majority agreed on a proposal. Parking will be allowed only on the side with even house numbers, with a limit of 2 hours between seven in the morning and five in the afternoon. Residents can apply for a permit that lifts the time limit for one car per household.
Mr Haugen said that the signs could be up by May if nobody objects in writing within three weeks. He will send every household a letter with a drawing.
Two other matters were raised briefly. The street light outside number fourteen has been dark for a month and has now been reported. The spring clean up will be held on the last Saturday of April, with soup at the Lunds afterwards. We ended at half past eight, and somebody has left a green umbrella in my hall.""",
     r"park", r"even(?:.numbered| (?:house )?numbers?|.side)", r"(?:2|two)[ -]hours?",
     good="Maple Street residents agreed to parking only on the even-numbered side, with a 2 hour daytime limit and resident permits. Signs may be up by May.")

long("""Hi Jonas, you asked how the trip to Bergen is shaping up, so here is everything I know so far, and I apologise in advance for the length of it.
The school has said yes. I was not sure they would, after the trouble with last year's bus, but the head teacher read our plan and only asked for one more adult to come along, and Ingrid's mother has already offered.
We leave on 21 May by the early train from the central station. I chose the train over the bus because it is calmer, the pupils can move around, and the view over the mountain plateau is something most of them have never seen. You should be at the platform by a quarter to six, since herding thirty young people with bags takes longer than any timetable admits.
We stay two nights at the hostel by the harbour. They have given us the whole second floor, with rooms for four, and breakfast is included. Dinner is not, so on the first evening we will cook pasta together in their kitchen.
The programme has the aquarium, the old wooden wharf, a walk up the hill if the weather allows it, and a visit to the fishery museum where someone has promised to show the class how cod is dried.
Now the money. Each pupil pays 900 kroner, and the parents' committee covers the rest from the autumn market. A few families have told me privately that this is tight for them, and the committee has agreed that nobody stays home because of it. Please do not mention names to anyone.
What I need from you is a list of allergies from your half of the class, and a first aid bag, if the one in the staff room still has anything in it. Speak soon, Marit.""",
     r"Bergen", r"21(?:st)? (?:of )?May|May 21", r"allerg",
     good="The school approved the class trip to Bergen, leaving 21 May by train. Each pupil pays 900 kroner. Marit needs Jonas's allergy list and a first aid bag.")

long("""To all customers of Fjordview Broadband in the northern part of town, we want to let you know in good time about work that will affect your connection, and to explain why it is needed.
Over the past year many of you have told us that the line slows to a crawl in the evenings. You were right. The cabinet that serves your streets was sized for far fewer homes than live there now, and since the new flats by the school were finished it has been running close to its limit nearly every night.
We are therefore going to replace the cabinet and lay new fibre from it to the junction by the petrol station. Digging along the pavements has already been agreed with the municipality, and the crews will put the surface back as they go, so no street should be left open over a weekend.
The one part you will notice is the changeover itself. Your internet and television will be off on the night of 8 February, from midnight until six in the morning. Telephones that run through our box will also be silent during those hours, so if someone in your home depends on such a phone, for instance for a safety alarm, please call us so that we can lend you a mobile alarm unit free of charge.
Afterwards, restart your router by taking out the plug, waiting half a minute and putting it back. Most homes will then connect by themselves.
When the work is done, every household on the new cabinet can have at least 500 megabits per second, and your price stays the same as today. Those who wish to pay for a faster plan may do so from the first of March.
We are sorry for the noise and the bother. If anything is still wrong the following day, our support line opens early at seven, and you will not have to wait behind other matters. With thanks for your patience, Fjordview Broadband.""",
     r"8(?:th)? (?:of )?February|February 8", r"(?:internet|connection|broadband|service).{0,100}(?:off|down|out|unavailable|interrupt|outage|cut)|(?:off|down|out|unavailable|interrupt|outage|cut).{0,100}(?:internet|connection|broadband|service)", r"cabinet|fibre|fiber|upgrade|faster|speed",
     good="Fjordview is replacing an overloaded cabinet; internet is off the night of 8 February. Afterwards homes get at least 500 megabits at the same price.")

long("""Dear Mrs Okafor, thank you for bringing Biscuit in on Thursday. I promised to put down in writing what we found, so that you have it to hand and can show it to whoever looks after him when you travel.
Biscuit is in good spirits and his heart and lungs sound as they should for a dog of nine years. His teeth have some tartar at the back, which is worth keeping an eye on but does not need treatment yet. A dental chew a few times a week will help, and so will brushing if he lets you, which I gathered from your face that he does not.
The reason for his stiffness in the mornings showed on the pictures. He has early arthritis in both hips. This is very common in larger dogs of his age, and although it cannot be cured, it can be managed so well that many owners forget about it.
The most useful thing you can do is to help him lose weight. He is now 34 kilos, and I would like to see him at 30. Measure his food with a cup rather than by eye, cut out the bits from the table, and give carrot pieces when you want to reward him. Two shorter walks are kinder to his joints than one long one, and swimming is excellent once the water is warmer.
I have also prescribed an anti inflammatory medicine. Give one tablet each day with food. If he is sick, has loose stools or refuses to eat, stop the tablets and telephone us the same day, because those can be signs that his stomach does not tolerate them.
Please book a check in six weeks so that we can weigh him, listen to how he is doing and take a blood sample to make sure the medicine suits him. With kind regards to you and a scratch behind the ears to him, Dr Berg.""",
     r"arthritis", r"weight|lighter|slim|(?:30|thirty) ?k", r"(?:six|6)[ -]weeks?",
     good="Biscuit has early arthritis in both hips. He should lose weight from 34 to 30 kilos, take one tablet daily with food and be checked in six weeks.")

long("""This is a short history of our community garden, written for the folder that new members are given, so that they know how the place came to be and what is expected of them.
Where the raised beds stand today there was once a gravel lot behind the old dairy. It collected puddles, broken pallets and, one memorable summer, an abandoned sofa. A handful of neighbours asked the town whether they could borrow it, and to their surprise the answer was yes, on the condition that they could show within a year that it was being looked after.
They could. The first season gave more weeds than vegetables, but there were potatoes, a great many courgettes and one pumpkin that was photographed for the local paper. The year after, a carpenter who lived nearby built the tool shed out of doors from houses that were being pulled down, which is why no two of its windows match.
Today there are 42 beds, a row of berry bushes along the fence and a bench that catches the evening sun. Each member rents one bed for 350 kroner a season. The money goes to soil, seeds for the shared herb patch and the water bill, which is larger than anyone expected.
Membership comes with a little work. Everyone is asked to join at least three of the Sunday work days, when we mend paths, turn the compost and clear whatever the wind has brought in. Those who cannot dig can bake, keep the accounts or answer the letters from curious schools.
There are only two firm rules. Chemical weed killers and pesticides are not allowed anywhere on the ground, because the bees from the roof of the dairy feed here. And nobody picks from another person's bed without being asked, however ripe the strawberries look. Welcome, and bring gloves.""",
     r"42 (?:raised )?(?:beds|plots)", r"350", r"pesticide|weed ?killer|chemical",
     good="The community garden grew from a gravel lot and has 42 beds, rented at 350 kroner a season. Members join work days; chemical pesticides are banned.")

long("""Hello Sam, I have finished reading the draft of your story, and I want to say first that I enjoyed it far more than you warned me I would.
The opening is the strongest part. The girl counting the lamps along the pier while she waits for a boat that everyone else has given up on is a picture that stayed with me for the rest of the day. You do not explain why she is there, and you should not. Trust it.
The brother is also well drawn. I believed in him at once, with his habit of fixing things that are not broken so that he has a reason to stay in the room.
My main concern is the middle. For about eight pages nothing happens that changes what either of them wants. There are two conversations at the kitchen table that cover the same ground, and the trip to the county office, though funny, leads nowhere. I would cut one conversation entirely and either drop the office or let her learn something there that she cannot unlearn.
The ending surprised me, and I am still not sure about it. Bringing the father back in the last page answers the question that the whole story has been asking, and I wonder whether it is braver to leave the horizon empty. Try writing it both ways and read them aloud.
Smaller things are marked in the margin. You use the word suddenly eleven times, and nearly every time the sentence is better without it.
The magazine you mentioned accepts stories of up to 6000 words, and yours is well over that now, so the cutting will serve two purposes. Their deadline is 1 April, which gives you plenty of time if you do not spend it all on the first paragraph again. Send me the next version whenever you like. Yours, Helen.""",
     r"middle|cut|drag|slow", r"ending|father", r"1(?:st)? (?:of )?April|April 1",
     good="Helen liked Sam's story, especially the opening. She suggests cutting the slow middle and rethinking the father's return at the ending. The magazine deadline is 1 April.")

long("""Weekly report from the site of the new footbridge over Alder River, prepared for the project group and anyone else who has been wondering why the cranes have stood still.
The good news first. Both concrete supports are now complete and have passed inspection. The samples taken during the pouring reached their strength a few days earlier than planned, and the surveyors found the bearing plates to be within a couple of millimetres of where the drawings put them.
The less good news concerns the steel. The main span is being made in three sections at a workshop further up the coast, and the workshop informed us on Tuesday that a delivery of plate from their supplier was faulty and had to be sent back. They cannot begin welding the last section until the replacement arrives. As a result the lifting of the span, which was to take place in the middle of September, is now expected to happen 3 weeks later.
We have looked at whether the time can be won back. The deck boards, the railings and the lighting can all be prepared on the ground while we wait, and the electrician has agreed to start on the approach paths early. Even so, we do not think the bridge can be opened before the school term is well under way, and the temporary bus to the eastern side will therefore need to run for longer.
The extra cost is estimated at 120000 kroner, mostly for keeping the crane on call and extending the hire of the fences. We believe it can be covered by the reserve set aside at the start, which is still largely untouched.
No injuries or near misses were recorded this week. One complaint was received about early morning noise, and the foreman has moved the delivery of materials to after seven. The next report follows on Friday.""",
     r"steel|plate|welding", r"(?:3|three) weeks?", r"120 ?000",
     good="Both supports of the Alder River footbridge are done, but faulty steel plate delays lifting the span by 3 weeks, adding about 120000 kroner.")

long("""Dear neighbours, some of you have already heard that the library on the square will be changing its ways this year, and since rumours travel faster than our newsletter I would like to set out what is really happening.
We are not closing. I want to say that plainly, because at least four people have asked me across the counter with worried faces. What we are doing is opening for more hours than before, though not all of them with staff in the building.
From 2 September the library will be open every day from seven in the morning until ten at night. Outside the staffed hours you let yourself in with your library card and a personal code, borrow and return at the machines by the door, and use the reading room and the computers as you would at any other time. To get a code you must be at least 18 years old and visit us once with proof of who you are. Children are welcome in the self service hours together with an adult who has a code.
Our staffed hours stay as they are on Monday, Wednesday and Saturday, and that is when you will find help with finding books, printing and the forms that nobody understands. The story hour for the little ones and the homework help on Wednesdays carry on unchanged.
There are cameras at the entrance and in the main room for everyone's safety. The pictures are stored for a week and looked at only if something has gone wrong.
We are holding two evenings in August where you can try the door, the machines and the alarm with one of us standing beside you. There will be coffee. If you would rather be shown on your own, just ask at the desk and we will find a quiet quarter of an hour. With good wishes, Ana, head librarian.""",
     r"2(?:nd)? (?:of )?September|September 2", r"(?:card|code|self.?service|unstaffed|without staff)", r"\b18\b|eighteen|adults?",
     good="The library is not closing: from 2 September it opens daily from seven to ten, with self service by card and code outside staffed hours for people over 18.")

WORDS_FOR = dict(zip("two three four five six seven eight nine ten eleven twelve".split(), map(str, range(2, 13))))


def numbers(text):
    """Every number in the text, written one way: 1 200 and 1,200 are 1200, "three" is 3 and 4th is 4."""
    text = re.sub(r"(?<=\d)[, \u00a0\u202f](?=\d{3}\b)", "", text.lower())
    found = re.findall(r"\d+(?:[.:]\d+)*", text) + [WORDS_FOR[w] for w in re.findall(r"[a-z]+", text) if w in WORDS_FOR]
    return {re.sub(r"(?:[.:]00)$", "", n).lstrip("0") or "0" for n in found}


def faults(one, summary):
    """What is wrong with a summary. Empty when it is right."""
    wrong = [f"fact {n} is missing" for n, pattern in enumerate(one["facts"], 1) if not re.search(pattern, summary, re.I)]
    if not 1 <= len(summary.split()) <= 40:
        wrong.append(f"{len(summary.split())} words")
    text = numbers(one["text"])
    made_up = numbers(summary) - text
    return wrong + [f"number {', '.join(sorted(made_up))} isn't in the text"] * bool(made_up)


def ask(model, system, text, cpu, think, schema=None):
    """One question, as models/ollama.py asks it: the answer, the seconds and what Ollama counted."""
    options = {"num_ctx": CONTEXT, "num_predict": 400, "temperature": 0, **({"num_gpu": 0} if cpu else {})}
    body = {"model": model, "stream": False, "keep_alive": "5m", "options": options,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}]}
    if think is not None:
        body["think"] = think
    if schema:
        body["format"] = schema
    begun = time.monotonic()
    r = ollama.ask("/api/chat", body, timeout=600)
    return r["message"]["content"].strip(), time.monotonic() - begun, r


SORT = "Sort the text into one of these kinds:\n" + "\n".join(f"{k}: {v}" for k, v in KINDS.items()) + "\nAnswer with the kind only, as JSON."
FORM = {"type": "object", "properties": {"kind": {"type": "string", "enum": list(KINDS)}}, "required": ["kind"]}
SUM = "Sum up the text in at most 40 words, in English. Keep the three most important facts. Use no number that isn't in the text. Answer with the summary only."


def sorted_as(answer):
    try:
        return json.loads(answer)["kind"]
    except (ValueError, KeyError, TypeError):
        return None


def memory(model):
    """(ordinary memory, graphics memory) in bytes that the loaded model takes."""
    there = next((m for m in ollama.ask("/api/ps")["models"] if m["name"] in (model, f"{model}:latest")), None)
    return (there["size"] - there["size_vram"], there["size_vram"]) if there else (None, None)


def measure(model, cpu, told=True):
    think = ("low" if "gpt-oss" in model else False) if "thinking" in ollama.can(model) else None
    begun = time.monotonic()
    ollama.ask("/api/generate", {"model": model, "keep_alive": "5m", "options": {"num_ctx": CONTEXT, **({"num_gpu": 0} if cpu else {})}}, timeout=600)
    loaded = time.monotonic() - begun
    times, words, writing = {"sorting": [], "summaries": []}, 0, 0.0
    right = {"sorting": 0, "summaries": 0}

    def count(part, answer, took, r):
        nonlocal words, writing
        times[part].append(took)
        if part == "summaries":  # a kind in JSON is one word or none, which says nothing about speed
            words += len(answer.split())
            writing += r.get("eval_duration", 0) / 1e9

    for n, (text, kind) in enumerate(TEXTS, 1):
        answer, took, r = ask(model, SORT, text, cpu, think, FORM)
        count("sorting", answer, took, r)
        got = sorted_as(answer)
        right["sorting"] += got == kind
        if told:
            print(f"{'ok  ' if got == kind else 'FAIL'} sort {n:2} {took:5.1f}s {kind}" + ("" if got == kind else f", said {got or answer[:80]!r}"), flush=True)
    for n, one in enumerate(LONG, 1):
        answer, took, r = ask(model, SUM, one["text"], cpu, think)
        count("summaries", answer, took, r)
        wrong = faults(one, answer)
        right["summaries"] += not wrong
        if told:
            print(f"{'FAIL' if wrong else 'ok  '} sum  {n:2} {took:5.1f}s {'; '.join(wrong)}\n        {' '.join(answer.split())[:300]}", flush=True)
    ordinary, graphics = memory(model)
    every = sorted(times["sorting"] + times["summaries"])
    print(f"==== {model}{' on the processor' if cpu else ''}: sorted {right['sorting']} of {len(TEXTS)} right, summed up {right['summaries']} of {len(LONG)} right")
    for part, t in times.items():
        print(f"     {part}: middle {sorted(t)[len(t) // 2]:.1f} s, slowest {max(t):.1f} s")
    print(f"     all: middle {every[len(every) // 2]:.1f} s, slowest {every[-1]:.1f} s, loaded in {loaded:.1f} s")
    print(f"     {words / writing if writing else 0:.1f} words a second while writing the summaries")
    if ordinary is None:
        print("     Ollama no longer holds the model, so its memory is unknown")
    else:
        print(f"     processor memory {ordinary / 1e9:.1f} GB, graphics memory " + (f"USED, {graphics / 1e9:.1f} GB" if graphics else "not used"))
    return right


def pretend(model, cpu):
    """A scripted model in the place of Ollama. Every right answer must pass and every wrong one fail."""
    wrong_now, bodies, bad = [False], [], []

    def answer(path, body=None, timeout=10):
        if path == "/api/show":
            return {"capabilities": ["completion", "thinking"]}
        if path == "/api/ps":
            return {"models": [{"name": model, "size": int(3e9), "size_vram": 0 if cpu else int(3e9)}]}
        bodies.append(body)
        if path == "/api/generate":
            return {}
        text = body["messages"][-1]["content"]
        if "format" in body:
            kind = next(k for t, k in TEXTS if t == text)
            said = json.dumps({"kind": next(k for k in KINDS if k != kind) if wrong_now[0] else kind})
        else:
            said = "Something happens soon." if wrong_now[0] else next(x["good"] for x in LONG if x["text"] == text)
        return {"message": {"content": said}, "eval_duration": int(5e8), "eval_count": 20}

    def refuse(*a, **k):
        raise ollama.NotRunning("No model is called with --perfect")
    with mock.patch.object(ollama, "ask", answer), mock.patch.object(ollama, "call", refuse), mock.patch.object(ollama, "_can", {}):
        right = measure(model, cpu, told=False)
        if right != {"sorting": len(TEXTS), "summaries": len(LONG)}:
            bad.append(f"right answers got {right}")
        print("---- and now the wrong answers")
        wrong_now[0] = True
        right = measure(model, cpu, told=False)
        if any(right.values()):
            bad.append(f"wrong answers got {right}")
    if any(("num_gpu" in b["options"]) != cpu or b["options"].get("num_gpu", 0) for b in bodies):
        bad.append("num_gpu wasn't sent as it should be")
    checks = 0
    for n, one in enumerate(LONG, 1):
        if faults(one, one["good"]):
            bad.append(f"text {n}: the right summary fails: {faults(one, one['good'])}")
        if not 250 <= len(one["text"].split()) <= 360 or len(one["facts"]) != 3:
            bad.append(f"text {n}: {len(one['text'].split())} words and {len(one['facts'])} facts")
        cases = {"too long": (one["good"] + " and so on" * 20, "words"), "made-up number": (one["good"] + " Also 7777.", "7777"), "empty": ("", "0 words")}
        for f, pattern in enumerate(one["facts"], 1):
            cases[f"fact {f} gone"] = (re.sub(pattern, "it", one["good"], flags=re.I), f"fact {f}")
        for name, (summary, reason) in cases.items():
            checks += 1
            if not any(reason in x for x in faults(one, summary)):
                bad.append(f"text {n}, {name}: not noticed")
    print("\n".join(bad))
    print(f"==== perfect: {len(TEXTS)} sorting and {len(LONG)} summary checks with right and wrong answers, {checks} more wrong summaries, "
          f"{'all as it should be' if not bad else f'{len(bad)} problems'}")
    return not bad


def main():
    words = sys.argv[1:]
    model, cpu = next(x for x in words if not x.startswith("--")), "--cpu" in words
    if "--perfect" in words:
        sys.exit(0 if pretend(model, cpu) else 1)
    measure(model, cpu)


if __name__ == "__main__":
    main()

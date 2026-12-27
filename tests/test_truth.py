"""Corvus may only say what is so. The false sentences are from the real talk, where a local model was "drafting" for 45 minutes."""
import json
import sqlite3
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from core import db, jobs, orders, route, said, truth
from tests.test_registry_index import World
from tests.test_route import FakeSession, RouteWorld

SAID = json.loads(Path(__file__).with_name("said_falsely.json").read_text(encoding="utf-8"))
TEXT = "Goal: one place for code, files and talk. " + "Each part opens fast, says what it does and never makes anything up. " * 8


class ClaimTest(World):
    def test_any_verb_of_work_is_a_claim(self):
        for t in ("I've converted your physics notes into a PDF called \"Physics\" in Documents.", "I've exported your essay.", "Your notes are now a PDF in Documents.", "I muted the PC.",
                  "I've put the number on your clipboard.", "I've dimmed the screen.", "I have archived the old ones.", "I've quietly transformed the file."):
            self.assertEqual([k for k, _ in truth.check(t)[1]], ["finished"], t)
            self.assertEqual(truth.check(t, {"command"})[1], [], t)
        for t in ("I've listed the three cheapest ones.", "I have explained both.", "Split the dough in two.", "Put the shoes away first.", "The file is in your Documents folder.",
                  "I've summarised it in two lines.", "I've noticed that you play a lot.", "Converted to kilometres it is 16.", "I've assumed you mean Monday."):
            self.assertEqual(truth.check(t)[1], [], t)

    def test_every_false_sentence_from_the_talk_is_found(self):
        for text in SAID["false"]:
            kept, wrong = truth.check(text)
            self.assertTrue(wrong, text)
            shown, _ = truth.correct(self.db, kept, wrong)
            self.assertEqual(truth.check(shown)[1], [], shown)
            self.assertRegex(shown, "Nothing is running|haven't", text)

    def test_ordinary_answers_are_left_alone(self):
        for text in SAID["fine"]:
            self.assertEqual(truth.check(text), (text, []), text)

    def test_what_really_happened_may_be_said(self):
        for text, did in (("I opened Liner.", "open_program"), ("I've added it to your calendar.", "command"), ("Saved in your inbox.", "write_inbox"),
                          ("I'll remember that.", "remember"), ("I looked in your notes and found two tests.", "notes")):
            self.assertEqual(truth.check(text, {did})[1], [], text)
            self.assertTrue(truth.check(text)[1], text)
        self.assertTrue(truth.check("I've added it to your calendar.", {"open_program"})[1])

    def test_a_text_that_was_asked_for_keeps_its_own_words(self):
        letter = "Dear teacher,\n" + "I am working on my essay and I will send it to you soon. " * 8 + "\nBest regards"
        self.assertEqual(truth.check(letter, draft=True)[1], [])
        kept, wrong = truth.check("I'll draft it now.\n" + letter + "\nI'll let you know when it's done.", draft=True)
        self.assertEqual((kept, len(wrong)), (letter, 2))

    def test_only_checked_sentences_are_shown_while_it_writes(self):
        shown, whole = [], "It is Friday. I'm drafting it now. It will be ready soon."
        stream = truth.Stream(shown.append)
        for n in range(1, len(whole) + 1):
            stream(whole[:n])
        self.assertEqual(shown[-1].strip(), "It is Friday.")
        self.assertFalse([s for s in shown if "I'm" in s or "ready" in s])

    def test_questions_about_the_work(self):
        for text in ("Are you doing?", "Are you doing it?", "Are you still working on that?", "Why is it taking so long?", "Have you done it?", "what are the agents doing",
                     "Okay, well what's happening? Have you sent it out? Have you made it? What seconds are going?", "How would I know when you when I when you're done and you send it to me?",
                     "Uh what happened to the thing you were going to build a draft? Are you done or wa wh it it can't you need to check if you're actually working, cause it can't be taking this long."):
            self.assertTrue(truth.asks_status(text), text)
        for text in ("Are you doing well with the new voice?", "How long is the film?", "What is Sonoramen?", "Have you done anything fun?", "fix the arrow in Zen", "what's happening on Friday"):
            self.assertFalse(truth.asks_status(text), text)


class RecordTest(World):
    def job(self, agent="builder", project="p-0001"):
        return jobs.add(self.db, project, agent, "ollama:x", "Fix the arrow", "It is fixed", approved_by="owner", max_steps=9, max_minutes=9)

    def row(self, n):
        return jobs.get(self.db, n)

    def setUp(self):
        super().setUp()
        self.add("Game")

    def test_the_six_states(self):
        n = self.job()
        self.assertEqual(truth.state(self.row(n)), "queued")
        jobs.start_next(self.db, {})
        self.assertEqual(truth.state(self.row(n)), "queued")  # picked up, but no worker has shown itself
        jobs.beat(self.db, [n])
        self.assertEqual(truth.state(self.row(n)), "running")
        self.assertIn("The builder is working on: Fix the arrow", truth.status(self.db)[0])
        later = datetime.now(timezone.utc) + timedelta(seconds=60)
        self.assertEqual(truth.state(self.row(n), later), "no sign of life")
        self.assertIn("don't count it as running", truth.line(self.row(n), later))
        jobs.needs_you(self.db, n, "Go on")
        self.assertEqual(truth.state(self.row(n)), "waiting for you")
        jobs.stop(self.db, n)
        self.assertEqual(truth.state(self.row(n)), "stopped")
        self.assertIn("Nothing is running right now", truth.status(self.db)[0])

    def test_done_needs_proof(self):
        for proof, state in (("", "failed"), ("a.py is changed", "done")):
            n = self.job()
            jobs.start_next(self.db, {})
            jobs.finish(self.db, n, "All done!", proof=proof)
            self.assertEqual(truth.state(self.row(n)), state)

    def test_an_old_database_is_copied_and_goes_on(self):
        file = Path(self.db.execute("PRAGMA database_list").fetchone()["file"]).with_name("old.db")
        base = db.connect(file)
        base.execute("ALTER TABLE job_runs DROP COLUMN beat")
        base.execute("ALTER TABLE job_runs DROP COLUMN proof")
        base.execute("DROP TABLE skills")
        for name in ("said_new", "said_gone", "said_changed"):
            base.execute(f"DROP TRIGGER {name}")
        base.execute("DROP TABLE talk")
        for name in ("facts", "docs", "doc_files", "seen", "seen_words"):
            base.execute(f"DROP TABLE {name}")
        for name in ("tasks", "offers", "watches", "flash", "deeds", "went", "team_jobs", "teams", "job_words", "work_versions", "works"):
            base.execute(f"DROP TABLE {name}")
        base.execute("ALTER TABLE said DROP COLUMN private")
        base.execute("PRAGMA user_version=1")
        base.execute("INSERT INTO said(at,who,text) VALUES('2026-12-26','you','hello')")
        base.close()
        base = db.connect(file)
        self.assertEqual(base.execute("SELECT text FROM said").fetchone()[0], "hello")
        base.execute("SELECT beat, proof FROM job_runs")
        base.execute("SELECT * FROM skills")
        base.execute("INSERT INTO seen(first,last,program,title,text) VALUES('a','a','p','t','new words')")
        self.assertEqual(base.execute("SELECT rowid FROM seen_words WHERE seen_words MATCH 'words'").fetchone()[0], 1)
        self.assertEqual([r["text"] for r in said.search(base, "hello")], ["hello"])
        base.close()
        copy = sqlite3.connect(file.parent / "copies" / "corvigilium-before-version-13.db")
        self.assertEqual(copy.execute("PRAGMA user_version").fetchone()[0], 1)
        copy.close()


class TalkTest(RouteWorld):
    def test_no_model_is_asked_how_the_work_goes(self):
        for text in ("Are you still working on that?", "Have you done it?", "Why is it taking so long?"):
            self.assertIn("Nothing is running right now", self.say(text).text)
        self.assertIn("There was no job to stop", self.say("I know you're lying. You can stop this task and just wait for further instructions.").text)
        self.assertEqual(FakeSession.sent, [])

    def test_the_last_thing_that_was_done(self):
        self.say("add the choir to my calendar tomorrow at 6")
        self.assertIn("The last thing I did", self.say("have you done it?").text)
        self.assertIn("Choir", self.say("have you done it?").text)

    def test_a_promise_is_asked_again_and_then_the_text_is_there(self):
        r = self.say("Can you draft up a text for me to paste into Claude Code?", ("answer", "I am drafting the prompt for you now."), ("answer", TEXT))
        self.assertEqual(r.text, TEXT.strip())
        self.assertIn("nothing goes on after an answer", FakeSession.sent[1][0])

    def test_an_offer_to_write_it_is_not_a_text(self):
        r = self.say("write me a short poem about snow", ("answer", "I can certainly write that for you."), ("answer", "Snow falls, and the town is quiet."))
        self.assertEqual(r.text, "Snow falls, and the town is quiet.")

    def test_a_model_that_goes_on_promising_is_corrected(self):
        for text in SAID["false"][:15]:
            r = self.say("What do you think about that?", ("answer", text), ("answer", text))
            self.assertEqual(truth.check(r.text)[1], [], r.text)
            self.assertTrue(any("nothing backs it" in s for s in r.steps))

    def test_the_models_that_only_chat_are_checked_too(self):
        self.say("use deepseek")
        r = self.say("what about the text from before", "I'm still drafting it.", "It will be ready shortly.")
        self.assertIn("Nothing is running", r.text)
        r = self.say("ask qwen to tell me about the plan", "I'm still drafting it.", "I'm still drafting it.")
        self.assertIn("Nothing is running", r.text)

    def test_a_form_nobody_asked_for_is_read_as_words(self):
        self.say("use deepseek")
        self.assertEqual(self.say("what about snow", '{"action": "answer", "text": "It is cold."}').text, "It is cold.")

    def test_what_a_command_did_is_not_touched(self):
        r = self.say("could you see to it that the choir is in there on Friday at 6, put it in", ("calendar", {"do": "add", "title": "Choir", "day": "2030-01-01"}), ("answer", "I put the choir in your calendar"), ("answer", "I put the choir in your calendar"))
        self.assertEqual(r.text, "I put the choir in your calendar")

    def test_where_an_answer_comes_from(self):
        self.note("School", "Math.md", "The test about fractions is on Friday in room twelve")
        self.sync()
        r = self.say("When is my math test?", ("answer", "It is on Friday, in room twelve, and it is about fractions"))
        self.assertEqual(r.source, "From your notes: Math")
        r = self.say("Why is the sky blue?", ("answer", "Because air scatters short waves of light more than long ones, so blue comes from everywhere"))
        self.assertEqual(r.source, route.UNCHECKED)

    def test_a_made_up_date_is_not_shown(self):
        r = self.say("When is my physics exam?", ("answer", "Your physics exam is on Friday, 01 January 2031."), ("answer", "I don't know. Your notes don't say."))
        self.assertEqual(r.text, "I don't know. Your notes don't say.")
        r = self.say("When is my physics exam?", ("answer", "Your physics exam is on 14 March 2031."), ("answer", "It is on 14 March 2031."))
        self.assertTrue(r.text.startswith("I don't know"), r.text)
        self.assertEqual(self.say("When did the war end?", ("answer", "It ended in 1945.")).text, "It ended in 1945.")
        self.assertEqual(self.say("Tell me about Steam", ("answer", "It is from 2003.")).text, "It is from 2003.")

    def test_a_day_and_a_month_must_stand_together(self):
        given = "Written 5 March 2026. It ends on 16 May 2031. The trip is from 4 to 8 June. January was cold"
        ask = "until when can I use my old account"
        for good in ("Until 16 May 2031", "Until May 16, 2031", "It is 2031-05-16", "The trip begins 4 June"):
            self.assertEqual(truth.made_up(ask, good, given + " 2031-05-16"), [], good)
        with mock.patch.object(truth, "_soon", lambda day: False):
            self.assertEqual(truth.made_up(ask, "Until January 5, 2026", given), ["January 5"])

    def test_may_is_also_an_ordinary_word(self):
        given = "Step 1 may cause it, and step 2 fixes it."
        self.assertEqual(truth.made_up("why does my browser repeat?", "Step 1 may cause it. Setting 1 may help.", given), [])
        self.assertEqual(truth.made_up("when is my exam?", "It is on 1 May.", given), ["1 May"])

    def test_what_uses_the_pc_is_only_for_questions_about_the_pc(self):
        from core import skills
        for text in ("my pc is so slow today", "why is everything lagging", "what is eating my memory", "why is it so slow?"):
            self.assertEqual(skills.ready_tool(text)[0], "look", text)
        for text in ("Når bør spillerdata lagres, og hvor ofte bør det autolagres?", "kan du lage en liste", "why does my ship turn so slowly", "how do I slow an animation down?"):
            self.assertEqual(skills.ready_tool(text)[0], "", text)

    def test_a_rounded_number_is_not_made_up(self):
        given = "14.2 of 31.0 GB memory in use. The most: blender.exe 6200 MB, zen.exe 2900 MB. 1,234 files"
        for good in ("Blender uses 6.2 GB", "Zen takes about 3 GB", "about 14 of 31 GB is used", "1234 files"):
            self.assertEqual(truth.made_up("why is my PC slow", good, given), [], good)
        self.assertEqual(truth.made_up("why is my PC slow", "Blender uses 9.4 GB", given), ["9.4"])

    def test_what_owner_has_done_stays_in_a_short_letter(self):
        draft = truth.draft("i need a message to a game company, mention what i can do")
        self.assertEqual(truth.check("Hi! I've also made two board games. Bye.", frozenset(), draft)[1], [])
        for claim in ("I've sent the message to them.", "I've saved it in Documents.", "I've added a reminder for Friday."):
            self.assertTrue(truth.check(claim, frozenset(), draft)[1], claim)

    def test_a_promise_in_a_letter_is_owners(self):
        ask = "write an answer to this mail that says yes i can come"
        self.assertEqual(truth.check("Hi Hanna! Yes, I can come and I'll bring my laptop.", set(), truth.draft(ask))[1], [])
        self.assertTrue(truth.check("I'll write the answer and get back to you.", set(), truth.draft(ask))[1])

    def test_a_time_in_words(self):
        self.assertEqual(truth.made_up("do i have time for the choir at five", "Yes, you are free at 17:00", ""), [])

    def test_sizes_may_be_added(self):
        given = "blender.exe 6.2 GB, zen.exe 2.9 GB"
        self.assertEqual(truth.made_up("why is my PC slow", "Blender and Zen use about 9 GB together", given), [])
        self.assertEqual(truth.made_up("why is my PC slow", "They use 12 GB", given), ["12"])

    def test_claude_is_not_sent_for_a_pizza(self):
        r = self.say("Order me a pizza for tonight please", ("answer", "I can't order food. A delivery site can."))
        self.assertEqual((r.text, r.needs_claude), ("I can't order food. A delivery site can.", False))

    def test_a_card_waits_until_yes(self):
        self.add("Zen")
        number = orders.order(self.db, "builder", "p-0002", "Fix the arrow", model="ollama:x")
        r = self.say("are you working on it?")
        self.assertEqual(r.ask, number)
        self.assertIn("Not started yet", r.text)


if __name__ == "__main__":
    unittest.main()

"""What Corvus says about its own work comes from the job record, never from a model's wording.

On 2026-12-26 a local model said for 45 minutes that it was drafting a text, while nothing ran. So:
`status` answers from the record, and `check` takes sentences out of a model's answer that claim work nothing backs.
It reads English sentences by pattern. What it catches and misses is measured in tests/test_truth.py and tools/try_truth.py.
"""
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone

from . import registry

FRESH = 20  # seconds. The engine writes a heartbeat every five
STATES = {"waiting": "queued", "paused": "queued", "running": "running", "needs_you": "waiting for you", "done": "done",
          "partly": "failed", "failed": "failed", "stopped": "stopped"}

_ADV = r"(?:(?:now|still|currently|already|just|actively|almost|nearly|also|right now|successfully|gone ahead and|both|then|immediately|certainly|definitely|gladly|happily|quickly|first|personally) )*"
_THING = r"(?:prompts?|drafts?|texts?|files?|jobs?|tasks?|fix(?:es)?|work|plans?|documents?|code|page|list|summary|results?|reports?|changes?|calendar|notes?|reminders?|event|entry|everything)"
_IT = rf"(?:it|that|this|they|everything|(?:the|your|this|that) (?:\w+ )?{_THING})"
_OPEN = r"opened|launched"
_SAVE = r"saved|noted|stored|logged|recorded|written|wrote|remembered|forgotten"
_LOOK = r"searched|looked|read|checked|reviewed|found|gone|verified|tested|confirmed|scanned|analy[sz]ed"
_DO = (r"fixed|changed|started|begun|began|added|created|made|built|drafted|sent|closed|stopped|paused|finished|completed|updated|moved|removed|deleted|renamed|set|turned|scheduled"
       r"|booked|run|ran|installed|downloaded|prepared|generated|implemented|adjusted|corrected|played|connected|cancelled|canceled|cleaned|sorted|organi[sz]ed|copied|pasted|uploaded|committed|pushed|queued|assigned|asked the|told the|converted|exported|imported|muted|unmuted|resized|shrunk|merged|combined|split|extracted|unpacked|unzipped|zipped|compressed|swapped|replaced|dimmed|lowered|raised|put|placed|duplicated|cropped|rotated|minimi[sz]ed|maximi[sz]ed|locked|restarted|emptied|cleared|edited|rescheduled|enabled|disabled|activated|transferred")
# After "I've" every other verb is a claim of work too, but for those of thinking and talking. A list of work verbs is never whole: "I've converted your notes" once stood though nothing was made.
_TALK = (r"noticed|decided|considered|understood|learned|tried|answered|listed|explained|mentioned|described|included|assumed|based|used|received|summari[sz]ed|translated|compared|calculated|counted|figured|worked|thought|wanted|needed|liked|loved"
         r"|enjoyed|suggested|recommended|outlined|highlighted|estimated|rounded|identified|determined|interpreted|treated|offered|asked|provided|shared|showed|skipped|ignored|failed|missed|refused|attempted|reached|happened|lived|heard|marked|tailored|kept|limited|shortened|simplified|phrased|rephrased|reworded|called|named|promised|claimed|apologi[sz]ed|misunderstood|confused|repeated|stated|noted|concluded|covered|focused|picked|selected|avoided|omitted|structured|formatted|grouped|ordered|ranked|ended|stayed|remained|expected|hoped|planned|imagined|trained|designed|programmed|allowed|experienced|loaded|given|located|spotted|viewed|examined|inspected|evaluated|assessed|double-checked|cross-checked|gathered|collected|obtained|retrieved|pulled|matched|broken")
_STATE = re.compile(r"\b(?:your|the) (?:[\w'-]+ ){1,5}(?:is|are) now (?:an?|on|in|off|at|part of) |\b(?:has|have) been (?:\w+ed|sent) (?:to|on|in|into) your ", re.I)  # "Your notes are now a PDF in Documents"
_NOT_WORK = r"waiting|asking|assuming|thinking|guessing|talking|referring|saying|missing|having|being|running (?:on|locally|as)|listening|speaking|using|hoping|wondering|trying|willing|suggesting|telling|learning|going"
_CALM = r"be|need|not|never|have to|assume|say|admit|keep (?:it|this|my)|stay|answer|explain|wait|always|only|probably|try|tell|help|do my best|leave (?:it|that|this)|stop here|stick|go with|ask"
_SHOWS = r"give|show|provide|share|list|walk|present|start with|begin with"
SOON = re.compile(r"\b(?:shortly|soon|in a (?:moment|minute|bit|second|few \w+)|in (?:just )?a few|momentarily|any (?:moment|minute)|as soon as|when(?:ever)? (?:i'm|i am|it's|it is|they're)|once (?:i'm|i am|it's|it is|that's|i've)|a moment|hang on|bear with|right away|now)\b", re.I)
_CONDITION = re.compile(r"\b(?:if|when|whenever|once|unless|until|after) you\b|\b(?:tell|give|send|show|let) me\b.*\bi(?:'ll| will)\b|\bsay\b.*\bi(?:'ll| will)\b|\?\W*$", re.I)
_ONGOING = re.compile(rf"\bi(?:'m| am) {_ADV}(?!(?:{_NOT_WORK})\b)(?P<verb>\w+ing)\b|\bi(?:'ve| have) been (?!{_NOT_WORK})\w+ing\b|\bi was {_ADV}(?!(?:{_NOT_WORK})\b)\w+ing\b"
                      rf"|\b(?:the|an|my|your) (?:\w+ )?(?:builder|helper|checker|researcher|librarian|agents?|local models?) (?:is|are) {_ADV}(?!{_NOT_WORK})\w+ing\b"
                      rf"|\b{_IT}(?:'s| is| are) (?:still |now |currently )*(?:in progress|underway|being \w+ed|being (?:built|written|made)|on (?:its|the) way)\b|^\W*(?:still )?(?:working on (?:it|that|this)|on it)\b|\bsorry for the (?:delay|wait)|\bapologi[sz]e for the (?:delay|wait)", re.I)
_PROMISED = re.compile(rf"\b(?:i(?:'ll| will| shall)|i(?:'m| am) (?:now )?(?:going to|about to)|let me) {_ADV}(?P<verb>(?!(?:{_CALM})\b)\w+(?: with)?)", re.I)
_FIRST = re.compile(r"\bi (?:need|have) to (?:first )?(?:check|look|find|read|see|open|search)\b", re.I)  # "I need to check the clipboard first", and then nothing
_READY = re.compile(rf"\b{_IT}(?:'ll| will| should| is going to) (?:\w+ )?be (?:\w+ )?(?:ready|done|finished|complete|completed|there)\b|\bi(?:'ll| will) be (?:right )?back\b|\bgive me (?:just )?a (?:moment|minute|second|sec|bit)\b", re.I)
_FINISHED = re.compile(rf"\bi(?:'ve| have|) {_ADV}(?:(?P<open>{_OPEN})|(?P<save>{_SAVE})|(?P<look>{_LOOK})|(?P<do>{_DO}))\b(?! (?:a |some |my )?(?:mistakes?|errors?|wrong|sense|sure|up my mind))"
                       rf"|\b{_IT}(?:'s| is| are| has| have) (?:now |already |all |been )+(?:(?P<open2>{_OPEN}|open)|(?P<save2>{_SAVE})|(?P<do2>{_DO}|done|ready|complete|set up|live|in place))\b"
                       rf"|^\W*(?!(?:set|run|put|split|built|turned)\b(?! ?[.!]))(?!\w+ in (?:the )?\d)(?!converted (?:in)?to (?!an?\b|pdf|word|excel|png|jpe?g|mp3|text|html))(?:all )?(?:(?P<open3>{_OPEN})|(?P<save3>{_SAVE})|(?P<do3>{_DO}|done))(?=[.!:,]| (?:it|that|this|your|the|to|for|in|into)\b|$)", re.I)
_MEMORY = re.compile(r"\bremember|\bkeep (?:that|this|it) in mind|\bmake (?:a )?note\b", re.I)
# What each kind of claim needs to have happened in this same turn.
BACKED_BY = {"open": {"open_program", "command"}, "save": {"write_inbox", "remember", "command"}, "look": {"search_notes", "read_note", "command", "notes"}, "do": {"command"}}

# Asking for words, not for work in files. That has to be in the answer itself.
DRAFT = re.compile(r"\b(?:draft|compose)\b(?! (?:mode|folder|file)\b)|\b(?:write|make|create|give|build|building|making|writing|do|generate|prepare|need|help me with)\b[^.!?\n]{0,50}?\b(?:prompts?\b|(?:an?|some|me|another|one|short|long)\s(?:\w+\s){0,3}?"
                   r"(?:text|message|e-?mail|letter|application|reply|answer|review|post|invitation|complaint|summary|poem|story|caption|title|speech|plan|list|description|essay|paragraph|outline|ideas?)\b(?!\s+(?:box|field|size|colou?r|file|page|button|view)))", re.I)
# A text in the owner's own name. "I'll bring my laptop" is then the owner's promise, not Corvus's.
LETTER = re.compile(r"\b(?:write|draft|compose|make|need|give|help)\b.{0,60}\b(?:reply|answer to|message|letter|application|mail|e-?mail|text to|invitation)\b|\b(?:reply|respond|answer)\b.{0,20}\b(?:mail|e-?mail|message|letter)\b", re.I)
_OWN_WORK = re.compile(r"\b(?:write|draft|prepare|send|get back|let you know|look|check|find|start|make|create|work on)\b", re.I)
_ON_THE_PC = re.compile(r"\b(?:it|that|this|them|draft|text|message|letter|e-?mail|mail|application|reply|files?|folders?|documents?|notes?|calendar|reminders?|desktop|attachments?|copy|clipboard|pc|computer|window|sent|saved|opened)\b", re.I)
_STALL = re.compile(r"\bi can (?:certainly |definitely |absolutely |also )?(?:draft|write|make|create|build|prepare|do|put together|generate) (?:that|it|this|one|a|an|the|those|them)\b", re.I)

_ABOUT_WORK = r"(?:it|that|this|them|the (?:\w+ )?(?:job|work|fix|builder|helper|task|draft|prompts?|text))"
STATUS = re.compile(rf"(?:are|r) (?:you|u) (?:still |actually |really |even )*(?:doing|working|done|finished|fixing|busy|making|building|writing|drafting)(?: (?:on|with))?(?: (?:{_ABOUT_WORK}|anything|something))?(?: (?:yet|now|right now))*"
                    rf"|(?:is|are) (?:{_ABOUT_WORK}|they) (?:still )?(?:doing|working|running|done|finished|ready|going)(?: (?:yet|now|well))*|is (?:anything|something) (?:running|happening)(?: (?:now|right now))?"
                    rf"|did you (?:do|fix|finish|make|start|send) {_ABOUT_WORK}(?: yet)?|have you (?:done|finished|started|made|sent|fixed|built|written) {_ABOUT_WORK}(?: (?:yet|out|now))*"
                    rf"|how(?:'s| is) {_ABOUT_WORK} (?:going|coming along)|how far (?:are you|is it)(?: (?:along|now))*|what happened (?:to|with) (?:{_ABOUT_WORK}|the thing\b.*)"
                    rf"|why is (?:it|this|that) taking (?:so|this|that) long|how long (?:will|is|does) (?:it|this|that) (?:take|going to take|gonna take)|when (?:will|is) {_ABOUT_WORK} (?:be )?(?:ready|done|finished)"
                    r"|how (?:would|will|do|can|should) i know when (?:you|it|that|u)\b.*|what(?:'s| is) (?:happening|going on|the status|running|being worked on)(?: (?:now|right now))?"
                    r"|what are (?:you|the agents|my agents|they) (?:doing|working on)(?: (?:now|right now))?|how much is left(?: of (?:it|that))?(?: (?:now|then))?|(?:any|what(?:'s| is) the) (?:progress|updates?|news on (?:it|that))|status"
                    r"|what (?:are|is) (?:the |my )?(?:agents?|jobs?)(?: doing| working on)?|(?:show|list)(?: me)? (?:the |my )?jobs", re.I)
_IN_A_LONGER_ONE = re.compile(r"\bif you(?:'re| are) (?:actually|really|even) (?:working|doing)", re.I)
_LEAD = re.compile(r"^(?:(?:uh+m*|um+|er+m*|okay|ok|well|so|and|but|hey|corvus|yes|yeah|no|now|please|then)\b[\s,.]*)+", re.I)
STOP_WORK = re.compile(r"(?:(?:you can|please|just|can you|could you|now) )*(?:stop|cancel|end|abort) (?:(?:doing|working on) )?(?:this|that|the|your|all|every|all the)(?: \w+)? ?(?:tasks?|jobs?|work|agents?)(?: (?:now|please|and\b.*))?|stop working(?: on (?:it|that|this))?", re.I)


def asks_status(text: str) -> bool:
    """Whether the owner asks how the work goes. Also when it is one of a few sentences, as in speech."""
    text = _plain(text)
    if _IN_A_LONGER_ONE.search(text):
        return True
    parts = [_LEAD.sub("", p.strip()).strip(" ,") for p in re.split(r"[.?!\n]+", text)]
    return len(text.split()) < 45 and any(p and STATUS.fullmatch(p) for p in parts)


def alive(row, moment: datetime | None = None) -> bool:
    """A job runs only when its worker gave a sign of life just now, not because the record once said so."""
    if row["state"] != "running" or not row["beat"]:
        return False
    return ((moment or datetime.now(timezone.utc)) - datetime.fromisoformat(row["beat"])).total_seconds() < FRESH


def state(row, moment: datetime | None = None) -> str:
    """queued, running, waiting for you, done, failed or stopped. A job that has just been picked up is still queued."""
    if row["state"] == "running" and not alive(row, moment):
        return "queued" if not row["beat"] else "no sign of life"
    return STATES[row["state"]]


def _ago(at: str, moment: datetime) -> str:
    s = max(0, int((moment - datetime.fromisoformat(at)).total_seconds()))
    n, unit = (s, "second") if s < 90 else (s // 60, "minute") if s < 5400 else (s // 3600, "hour") if s < 129600 else (s // 86400, "day")
    return f"{n} {unit}{'s' * (n != 1)} ago"


def line(row, moment: datetime | None = None) -> str:
    """One job in plain words, all of it read from the record."""
    moment = moment or datetime.now(timezone.utc)
    now, goal = state(row, moment), " ".join(row["goal"].split())
    goal = goal if len(goal) < 90 else goal[:90].rsplit(" ", 1)[0] + " …"
    who = f"The {row['agent']}"
    if now == "running":
        steps = f"{row['steps']} step{'s' * (row['steps'] != 1)} so far" + (f", the last one {_ago(row['begun'], moment)}" if row["steps"] else "")
        return f"{who} is working on: {goal} ({steps})"
    if now == "queued":
        why = ""
        if row["resume_at"] and datetime.fromisoformat(row["resume_at"]) > moment:
            why = ", paused by you" if row["resume_at"].startswith("9999") else f", and can go on at {datetime.fromisoformat(row['resume_at']).astimezone():%H:%M}"
        elif row["project"] in registry.paused():
            why = ", because its project is paused"
        return f"{who}'s job waits in the queue{why}: {goal}"
    if now == "waiting for you":
        return f"{who}'s job waits for your answer: {goal}"
    if now == "no sign of life":
        return f"{who}'s job has given no sign of life since {_ago(row['beat'], moment)}, so I don't count it as running: {goal}"
    did = {"done": "is done", "stopped": "was stopped"}.get(now, "did only a part" if row["state"] == "partly" else "couldn't do it")
    return f"{who} {did}, {_ago(row['ended'], moment)}: {goal}"


def status(db: sqlite3.Connection, last_did: tuple[str, str] | None = None) -> tuple[str, int | None]:
    """The answer to "are you doing it?", and the question that waits for a yes, if there is one."""
    moment = datetime.now(timezone.utc)
    rows = db.execute("SELECT * FROM jobs JOIN job_runs ON job=id WHERE state IN ('running','needs_you','paused','waiting')"
                      " ORDER BY state<>'running', state<>'needs_you', id LIMIT 4").fetchall()
    asked = db.execute("SELECT id, action, question FROM asks WHERE answer IS NULL AND job IS NULL ORDER BY id DESC LIMIT 1").fetchone()
    said = [line(r, moment) for r in rows]
    if asked:
        first = asked["question"].split("\n")[0]
        said.append(f"{'Not started yet, because' if not rows else 'And'} this waits for your yes: {first[:200]}")
    if said:
        return ". ".join(said), asked["id"] if asked else None
    ended = db.execute("SELECT * FROM jobs JOIN job_runs ON job=id WHERE ended IS NOT NULL ORDER BY ended DESC LIMIT 1").fetchone()
    answer = "Nothing is running right now, and nothing is waiting in the queue"
    if last_did and (not ended or last_did[1] > ended["ended"]):
        return f"{answer}. The last thing I did, {_ago(last_did[1], moment)}: {last_did[0]}", None
    if ended:
        what = " ".join((ended["answer"] or "").split())
        return f"{answer}. The last job: {line(ended, moment)}" + (f". It answered: {what[:300]}" if what else ""), None
    return answer, None


# The program's own words when something was done, and when it wasn't.
DID = re.compile(r"(?:in the calendar|i will remind you|moved|renamed|removed|added|written|opened|playing|started|closed|set|turned|paused|unpaused|saved|remembered|forgot|i put back|stopped: |\w+(?: \w+){0,3} is (?:open|closed|paused|on|off|active))\b", re.I)
REFUSED = re.compile(r"\s*(?:not done|owner didn't|i can't|i couldn't|i didn't|i don't|there(?: i|')s no|there is nothing|no notes found|that isn't|that doesn't|that time|that project|the app didn't|the memory is|known already|the card is shown|what |which |shall |say |it isn't|you aren't|local only)", re.I)


# --- a model's answer ---

def _plain(text: str) -> str:
    return text.replace("’", "'").replace("‘", "'")


def _sentences(text: str) -> list[str]:
    """Whole sentences with the space after them, so that joining them gives the text back. A block of code is one piece."""
    out = []
    for n, piece in enumerate(re.split(r"(```.*?(?:```|\Z))", text, flags=re.S)):
        out += [piece] if n % 2 else re.findall(r".+?(?:[.!?]+[\"”')*]*(?=\s|\Z)\s*|\n+|\Z)", piece, re.S)
    return [s for s in out if s]


def claim(sentence: str, did: set[str] = frozenset(), words: int = 0) -> str | None:
    """ongoing, promised, finished or remember, when the sentence claims work that `did` doesn't back. `words` is how long the whole answer is."""
    s = re.sub(r"“[^”]*”|\"[^\"]*\"|`[^`]*`", "“”", _plain(sentence)).strip()
    if s.startswith((">", "```")):
        return None
    m = _ONGOING.search(s)
    if m and not (re.match(r"look|read|search|check", m["verb"] or "", re.I) and did & BACKED_BY["look"] and not SOON.search(s)):
        return "ongoing"
    if _READY.search(s) and not _CONDITION.search(s):
        return "promised"
    if _FIRST.search(s) and not _CONDITION.search(s) and not did & BACKED_BY["do"]:
        return "promised"
    m = _PROMISED.search(s)
    if m and not _CONDITION.search(s):
        if _MEMORY.search(s):
            return None if "remember" in did else "remember"
        shows = re.fullmatch(_SHOWS, m["verb"], re.I)
        if not shows or SOON.search(s) and words < 40 or words < 25 and not s.endswith(":"):
            return "promised"
    for m in _FINISHED.finditer(s):
        kind = next((k.rstrip("23") for k, v in m.groupdict().items() if v), "do")
        if not did & BACKED_BY[kind]:
            return "remember" if kind == "save" and not re.search(r"\bfile|\bcalendar", s, re.I) else "finished"
    if not did & BACKED_BY["do"] and (_STATE.search(s) or re.search(rf"\bi(?:'ve| have) {_ADV}(?:\w+ly )?(?!(?:{_TALK}|{_LOOK}|{_OPEN}|{_SAVE})\b)\w+ed\b", s, re.I)):
        return "finished"
    return None


_POLITE = re.compile(r"\W*(?:(?:i understand|understood|okay|ok|sure(?: thing)?|certainly|of course|yes|no problem|absolutely|great|got it|perfect|alright|all right|very well)\W*)*", re.I)


def _around(parts: list[str], did: set[str] = frozenset()) -> set[int]:
    """The sentences before and after a text that was asked for. What is inside it isn't said by Corvus."""
    own = set()
    for order in (range(len(parts)), range(len(parts) - 1, -1, -1)):
        for n in order:
            own.add(n)
            if not _POLITE.fullmatch(parts[n]) and not claim(parts[n], did):
                break
    return own


def draft(question: str):
    """"letter", True or False: whether a text was asked for, and whether it is written as the owner."""
    return bool(DRAFT.search(question) or LETTER.search(question)) and ("letter" if LETTER.search(question) else True)


def check(text: str, did: set[str] = frozenset(), draft: bool | str = False) -> tuple[str, list[tuple[str, str]]]:
    """The answer without the claims nothing backs, and those claims. In a text the owner asked for, only its first and last sentences are Corvus's own."""
    parts, wrong, kept = _sentences(text), [], []
    count = len(text.split())
    own = _around(parts, did) if draft and count > 60 else range(len(parts))
    for n, s in enumerate(parts):
        kind = claim(s, did, count) if n in own else None
        if kind == "promised" and draft == "letter" and not _OWN_WORK.search(s):
            kind = None
        if kind == "finished" and draft == "letter" and not _ON_THE_PC.search(s):  # "I have made three games" is the owner's own past
            kind = None
        if kind:
            wrong.append((kind, s.strip()))
        else:
            kept.append(s)
    return "".join(kept).strip(), wrong


_OWN = re.compile(r"\b(?:my|mine|our)\b|\b(?:do|did|am|was|have|had|will|should|must|can) i\b", re.I)
_FACTS = re.compile(r"\b(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day|january|february|march|april|june|july|august|september|october|november|december|\d+(?:[:.,]\d+)*)\b", re.I)


AGAIN = """Your answer said “{claim}”. Nothing backs that: nothing was started or done, and nothing goes on after an answer. Answer again.
If a text was asked for, write all of it now. If something on the PC should happen, use an action for it if you have one. Otherwise say plainly that you can't, why, and what you can do instead. The owner said: {question}"""


_MONTHS = {m: n for n, m in enumerate("january february march april may june july august september october november december".split(), 1)}
_MONTHS |= {m: n for n, m in enumerate("januar februar mars april mai juni juli august september oktober november desember".split(), 1)}
_MONTH = "|".join(_MONTHS)
_DATE = re.compile(rf"\b(?:(?P<d>\d{{1,2}})(?:st|nd|rd|th|\.)? (?:of )?(?P<m>{_MONTH})|(?P<m2>{_MONTH}) (?P<d2>\d{{1,2}})(?:st|nd|rd|th)?(?!\d)|\d{{4}}-(?P<m3>\d\d)-(?P<d3>\d\d))(?![\d])", re.I)


def _dates(text: str, typed: bool = False) -> list[tuple[str, tuple[int, int]]]:
    """Each date with a day and a month, as it is written and as (month, day). "Step 1 may help" has none, but the owner may type "1 may"."""
    return [(m[0], (_MONTHS.get((m["m"] or m["m2"] or "").casefold()) or int(m["m3"] or 0), int(m["d"] or m["d2"] or m["d3"]))) for m in _DATE.finditer(text) if typed or (m["m"] or m["m2"]) not in ("may", "march")]


def _days(text: str, typed: bool = False) -> set[tuple[int, int]]:
    found = {day for _, day in _dates(text, typed)} | {(int(b), int(a)) for a, b in re.findall(r"\b(\d{1,2})[./](\d{1,2})\b", text)}
    for m in re.finditer(rf"\b((?:\d{{1,2}}(?:st|nd|rd|th|\.)?(?: ?[-–,] ?| (?:to|and|or|until|til|og) ))+)\d{{1,2}}(?:st|nd|rd|th|\.)? ({_MONTH})\b", text, re.I):
        found |= {(_MONTHS[m[2].casefold()], int(n)) for n in re.findall(r"\d+", m[1])}  # "from 4 to 8 January"
    return found


def _soon(day: tuple[int, int], within: int = 31) -> bool:
    """A day near today can be worked out from "next Friday", so it needs no source."""
    today = date.today()
    return any((today + timedelta(n)).timetuple()[1:3] == day for n in range(-within, within + 1))


def made_up(question: str, answer: str, given: str) -> list[str]:
    """Days, dates and numbers in an answer about the owner's own things that stand in nothing the model was given.

    On 2026-12-27 qwen3:8b gave a day for an exam that is in no note and no calendar."""
    if not _OWN.search(question):
        return []
    known = {w.casefold().lstrip("0") for w in _FACTS.findall(given)}
    for n, word in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1):
        if re.search(rf"\b{word}\b", f"{question} {given}", re.I):
            known |= {str(n), str(n + 12), f"{n}:00", f"{n + 12}:00"}  # "at five" is also 17
    asked = [int(n) for n in re.findall(r"\b\d{1,9}\b", question)]
    seen = [int(n) for n in re.findall(r"\b\d{1,9}\b", given)][:400]
    worked_out = {str(abs(a + sign * b)) for a in asked for b in seen for sign in (1, -1)}  # "157 GB free, so 57 is left after a 100 GB game"
    plain = lambda t: re.sub(r"(?<=\d)[, \u00a0\u202f](?=\d{3}\b)", "", t)
    amounts = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", plain(given))][:2000]
    sizes = [float(n) for n in re.findall(r"(\d+(?:\.\d+)?) (?:GB|MB|kr|kroner|hours|minutes)\b", plain(given))][:40]
    amounts += [abs(a + sign * b) for i, a in enumerate(sizes) for b in sizes[:i] for sign in (1, -1)]  # "Blender and Zen use 9 GB together"

    def rounded(w):  # 6200 MB is 6.2 GB, and 14.2 is about 14
        if not re.fullmatch(r"\d+(?:\.\d+)?", w):
            return False
        places = len(w.partition(".")[2])
        return any(round(a / unit, places) == float(w) and (unit == 1 or a >= 500) for a in amounts for unit in (1, 1000, 1024))
    days = _days(given) | _days(question, True)
    alone = [w for w, day in _dates(answer) if day not in days and not _soon(day)]  # "January" and "5" may both be there, and "5 January" still be made up
    return alone + [w for w in dict.fromkeys(_FACTS.findall(plain(answer))) if w.casefold().lstrip("0") not in known | worked_out and not rounded(w)]


def stalls(text: str) -> bool:
    """It offers to write what was just asked for, instead of writing it."""
    return len(text.split()) < 60 and bool(_STALL.search(_plain(text)))


def correct(db: sqlite3.Connection, kept: str, wrong: list[tuple[str, str]]) -> tuple[str, int | None]:
    """The rest of the answer, with the true state where the claims were."""
    kinds, ask = {k for k, _ in wrong}, None
    if _POLITE.fullmatch(kept):
        kept = ""
    say = []
    if kinds & {"ongoing", "promised"}:
        words, ask = status(db)
        say.append(words if ask or not words.startswith("Nothing is running") else "Nothing is running, and I can't go on with something after I have answered. "
                   "What I can do is write it here in one answer, or give it to an agent as a job")
    if "finished" in kinds:
        say.append("I haven't done anything on the PC for this. No command ran")
    if "remember" in kinds and not say:
        say.append("I haven't saved anything. Say “remember that …” or “write in my inbox: …” and I do")
    return "\n".join(x for x in (kept, ". ".join(say)) if x), ask


class Stream:
    """Lets the answer through while it is written, but only sentences that have been checked. After a wrong one it waits for the end."""

    def __init__(self, show, did=lambda: frozenset(), draft: bool = False):
        self.show, self.did, self.draft, self.last = show, did, draft, ""

    def __call__(self, so_far: str) -> None:
        parts, good = _sentences(so_far), []
        own = _around(parts, self.did()) if self.draft else range(len(parts))
        for n, s in enumerate(parts):
            whole = n < len(parts) - 1 or bool(re.search(r"[.!?:][\"”')*]*\s+$|\n$", s))
            if (n in own or not whole) and claim(s, self.did(), 0):
                break
            if not whole and (n in own and n < 3 or not self.draft) and re.search(r"\bi\b|\b(?:it|that|this|the|your|let|still|on)\b|^\W*\w*$", _plain(s), re.I):
                break
            good.append(s)
        text = "".join(good)
        if text.strip() and text != self.last:
            self.last = text
            self.show(text)

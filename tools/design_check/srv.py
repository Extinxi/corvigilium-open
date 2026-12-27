"""The real Bridge with a fake PC behind it, for page.js. Reads one question a line and writes one answer a line."""
import copy
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
assert os.environ.get("CORVIGILIUM_DATA"), "only with temporary data"
out = os.fdopen(os.dup(1), "w", encoding="utf-8")
sys.stdout = sys.stderr

from apps import run
from core import checkup, crew, db, index, jobs, record, registry, works
from tests.test_apps import FakePC
from ui.bridge import Bridge

# The real project list, but changes stay in memory: a click in the check must never change it.
data = registry.load()
registry.load = lambda: copy.deepcopy(data)


def edit(change):
    change(data)
    registry.check(data)
    return registry.load()


registry.edit = edit
base = db.connect()
index.sync(base, registry.vault_dirs(registry.load()))
ui = Bridge(run.Programs(FakePC()))
LEFT_OUT = {"hear", "ask_claude", "sign_in", "talk_start", "talk_stop", "wake", "restart", "quit", "models"}
ANSWER = {"text": "This is a test answer, long enough to see how the words sit under the logo.", "show": None, "source": "From your notes: Fractions"}
for line in sys.stdin:
    number, name, args = json.loads(line)
    if name == "test_job_start":  # through the real queue, without a worker behind it
        jobs.add(base, args[1], args[0], "ollama:test", args[2], "It is done", approved_by="schedule", max_steps=5, max_minutes=5)
        reply = {"ok": True, "data": jobs.start_next(base, {})[-1]["id"]}
        jobs.beat(base, [reply["data"]])  # only what gives a sign of life is shown at work
    elif name == "test_job_end":
        reply = {"ok": True, "data": jobs.finish(base, args[0], "Done", proof="test")}
    elif name == "test_crew":  # helpers that read, as core/crew.py shows them
        crew.LIVE[:] = args[0]
        reply = {"ok": True, "data": None}
    elif name == "test_checkup":  # what is on this PC. Nothing is asked on the internet
        checkup.run(base, only=["projects", "backup", "posts"])
        reply = {"ok": True, "data": None}
    elif name == "test_work":  # a page that tries every way out: the internet, the app, and another address
        evil = """<h1 id=h>Try</h1><script>const out=[];const say=(n,v)=>{out.push(n+':'+v);h.textContent=out.join(' ')};
fetch('https://example.com/a').then(()=>say('fetch','OUT'),()=>say('fetch','no'));
const i=new Image();i.onload=()=>say('img','OUT');i.onerror=()=>say('img','no');i.src='https://example.com/b.png?x';
try{say('parent',parent.document.title)}catch(e){say('parent','no')}
try{say('api',parent.pywebview?'OUT':'none')}catch(e){say('api','no')}
try{say('store',localStorage.length)}catch(e){say('store','no')}
setTimeout(()=>{const f=document.createElement('iframe');f.src='https://example.com/c';document.body.append(f)},300);
setTimeout(()=>{try{open('https://example.com/d')}catch(e){}},500);</script>"""
        reply = {"ok": True, "data": works.keep(base, "page", "Breaks out", evil)["id"]}
    elif name == "test_deed":  # as if Corvus had done something
        record.write(base, args[0], why=args[1], model=args[2])
        reply = {"ok": True, "data": None}
    elif name in LEFT_OUT and not (name == "hear" and args[0].startswith("open ")):  # those never reach a model
        reply = {"ok": True, "data": {**ANSWER, "by": "ollama:test", "text": "## Oslo\nTwo **good** things & <b>no tags</b>:\n- the `fjord`\n- the forest\n\n| Year | People |\n|---|---|\n| 2024 | 717 000 |\n\n```\nprint(1 < 2)\n```"} if args and args[0] == "format" else ANSWER if name == "hear" else {"models": [], "chosen": None, "problems": []} if name == "models" else None}
    else:
        reply = getattr(ui, name)(*args)
    out.write(json.dumps([number, reply], default=str) + "\n")
    out.flush()

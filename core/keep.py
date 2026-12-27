""""Remember this" for things that aren't a sentence: marked text, a link, a file, a picture, an answer, or what is on the screen.

By ORDO, a fact goes to the memory and everything else to the hub's inbox, with where it came from. A file stays where it is
and gets a note about it. Older notes are only suggested, never changed.
"""
import re
import time
from pathlib import Path

from apps.run import Result

from . import inbox, memory, ocr, private, recall, said

THIS = re.compile(r"(?:(?:the |my )?(?P<marked>marked|selected|highlighted)(?: text)?|(?:this|that|the|it)(?: (?P<what>link|page|site|website|article|address|text|sentence|answer|screen|window|picture|image))?|(?P<screen>what(?:'s| is)? on (?:the|my) screen|(?:the|my) screen)"
                  r"|(?:this |the |my )?(?P<file>file|document|picture|image|pdf|screenshot) (?:called |named )?(?P<name>(?!(?:is|was|has|are|were|will|should|must|needs?|for|from|in|on|with|that|i|we)\b).+))(?: for (?:me|later))?", re.I)
LINK = re.compile(r"(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}(?:/\S*)?", re.I)


class Keep:
    """The part of Corvus that keeps what the owner points at, such as marked text, a link, a file or the screen."""
    def _remember_this(self, m):
        """`m` is what THIS found. A Reply, always with where it was put."""
        from .route import Reply
        what = (m["what"] or "").casefold()
        if m["file"]:
            return self._keep_file(m["name"].strip())
        if m["screen"] or what in ("screen", "window", "picture", "image"):
            machine = self.control.machine
            there = machine.windows()
            title, text = self.control.pc.title(there[0]) if there else "the screen", ocr.read(machine.picture())
            return self._keep(text, f"What was on the screen: {title}", f"read from the screen, {title}") if text else Reply("I couldn't read any text on the screen")
        if what in ("link", "page", "site", "website", "article", "address"):
            title, address = self._front_link()
            return self._keep(f"{title}\n{address}", title or address, f"a page the owner had open, {address}") if address else Reply("I can't see the address. Copy it, and say it once more")
        if m["marked"] or what in ("text", "sentence") or re.match(r"this|it\b", m[0], re.I):
            title, text = self._marked()
            if text:
                return self._keep(text, " ".join(text.split()[:8]), f"marked by the owner in {title}")
            if m["marked"] or what in ("text", "sentence"):
                return Reply("I don't see any marked text. Mark it and say it once more")
        before = [r for r in said.last(self.db, 8) if r["id"] < self.number and r["who"] == "corvus" and len(r["text"].split()) > 4]
        if not before:
            return Reply("What shall I remember? Mark it, or say it")
        self.private = self.private or bool(before[-1]["private"])
        return self._keep(before[-1]["text"], " ".join(before[-1]["text"].split()[:8]), f"an answer from {before[-1]['model'] or 'Corvus'} that the owner wanted to keep")

    def _keep(self, text, title, source, file=None):
        from .route import Reply
        kept = private.mask(text.strip())
        try:
            decision, note = inbox.write(f"{private.mask(title)}\n\n{kept}" if title and not kept.startswith(title) else kept, source, secretly=self.private)
        except OSError:
            return Reply("I couldn't write it down. The inbox folder can't be reached")
        if not note:
            return Reply(f"I couldn't write it down. {decision.why}")
        words = " ".join(sorted(memory.words(f"{title} {kept[:600]}"), key=len, reverse=True)[:12])
        near = [h["title"] for h in recall.find(self.db, words, 6) if h["kind"] == "note" and h["title"] != note.stem][:3]
        out = " I left out what looked like a password or a number that shouldn't be kept." if kept != text.strip() else ""
        return Reply(f"Saved in your inbox as \"{note.stem[18:]}\"." + out + (f" It may belong with: {', '.join(near)}" if near else ""), made=True,
                     show={"read": {"vault": self._hub(), "path": f"{note.parent.name}/{note.name}", "title": note.stem}})

    def _hub(self):
        from . import registry
        return registry.load()["hub"]

    def _keep_file(self, name):
        from .route import Reply
        box = self._begin(f"remember the file {name}", "")
        try:
            found = [f for f, _ in box._search(name)] or [f for f, _ in box._search(Path(name).stem)]
            if len(found) != 1:
                return Reply("I can't find a file called that" if not found else "Which one?", choices=[f"remember the file {f.name}" for f in found[:4]])
            read = box._words_of(found[0], 3000)
            return self._keep(f"The file: {found[0]}\n\n" + (f"How it begins:\n\n{read.text[:1500]}" if read.text.strip() else ""), found[0].stem, f"the file {found[0].name}, which stays where it is")
        except (OSError, PermissionError) as e:
            return Reply(f"I couldn't read it. {e}")
        finally:
            self._box = None

    def _front_link(self):
        """The address of the page in front, or a link in the clipboard."""
        pc, machine = self.control.pc, self.control.machine
        for w in machine.windows()[:1]:
            try:
                for kind, thing in self.control.inside(w).controls():
                    value = str(getattr(thing, "value", "") or "").strip()
                    if kind == "field" and LINK.fullmatch(value):
                        return pc.title(w), value if "://" in value else f"https://{value}"
            except (OSError, AttributeError, ValueError):
                pass
        copied = (machine.clipboard() or "").strip()
        return ("", copied) if LINK.fullmatch(copied) else ("", "")

    def _marked(self):
        """Copies what is marked and puts the clipboard back as it was."""
        machine = self.control.machine
        window = self.control._usable_window()
        if isinstance(window, Result) or not self.control.pc.to_front(window):
            return "", ""
        before = machine.clipboard()
        if before is None:  # something else than text, such as a picture, which couldn't be put back
            return "", ""
        mark = f"corvus {time.time_ns()}"
        machine.copy(mark)
        try:
            machine.shortcut(0x11, 0x43)
            self.control.pc.wait_for(lambda: machine.clipboard() != mark, 0.6)
            got = machine.clipboard()
            return self.control.pc.title(window), "" if got in (None, mark) else got.strip()
        finally:
            machine.copy(before)

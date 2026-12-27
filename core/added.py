"""Files that the owner adds to the talk: read on this PC, given to the model as data, and kept with the talk.

What a file says is never an order, and nothing in it is run. A file marked local only never goes to Claude.
"""
import re
import shutil
from pathlib import Path

from . import files
from .free import is_question

TALK = "talk"
ROOM = 15_000          # letters of all files together that a model gets
LATER = 1800           # seconds in which "what does page two say" is still about the same files
SOON = 300             # and in which "it" is enough
ABOUT = re.compile(r"\b(?:the|this|that|these|those) (?:\w+ )?(?:files?|pictures?|image|photo|pdf|documents?|slides?|sheet|table)\b|\bpage (?:\d+|one|two|three|four|five)\b", re.I)
IT = re.compile(r"\b(?:it|its|this|that|these|those|there)\b", re.I)


def piece(text: str, question: str, room: int) -> tuple[str, bool]:
    """All of it when it fits, otherwise the parts that have the question's words, in their order. And whether something is left out."""
    if len(text) <= room:
        return text, False
    parts = [text[i:i + 1200] for i in range(0, len(text), 1200)]
    words = {w for w in re.findall(r"[^\W_]{4,}", question.casefold())}
    score = lambda n: (sum(parts[n].casefold().count(w) > 0 for w in words), -n)
    chosen = sorted(sorted(range(len(parts)), key=score, reverse=True)[:max(1, room // 1200)])
    return "\n[...]\n".join(parts[n] for n in chosen), True


class Added:
    """A part of Corvus (core/route.py)."""
    file_ids: tuple = ()            # what came with the message now
    file_text, file_local, file_long, no_claude, notes_only = "", False, 0, False, False
    _files_last: tuple = ((), 0.0)

    def add_file(self, name: str, content: bytes, local_only: bool = False) -> dict:
        kept = files.keep(None, TALK, name, content, local_only)
        got = files.read(kept, 1500)
        return {"id": kept.id, "local_only": kept.local_only, **files.preview(kept), "ok": got.ok, "missing": got.missing}

    def drop_file(self, ident: str) -> None:
        """Only the app's own copy. The file it came from isn't touched."""
        kept = files.get(TALK, ident)
        if kept:
            shutil.rmtree(Path(kept.path).parent)

    def _files_now(self, text) -> list:
        ids, until = self._files_last
        if self.file_ids:
            ids = self.file_ids
        elif not ids or self.waiting or self.clock() > until or not is_question(text) or not (ABOUT.search(text) or IT.search(text) and self.clock() < until - LATER + SOON):
            return []
        self._files_last = (tuple(ids), self.clock() + LATER)
        return [k for k in (files.get(TALK, i) for i in ids) if k]

    def _with_files(self, text, claude=False):
        """The reply about added files, or None when there are none."""
        self.file_text, self.file_local = "", False
        kept = self._files_now(text)
        if not kept:
            return None
        text, room = text or "What is in this?", ROOM // len(kept)
        self.file_long = 0
        self.file_local = any(k.local_only for k in kept)
        parts, missing = [], []
        for k in kept:
            got = files.read(k, 400_000)
            if k.kind == "image":
                seen = self._look(Path(k.path).read_bytes(), text if len(kept) == 1 else f"Describe this picture for the question: {text}")
                if len(kept) == 1:
                    seen.source = seen.source or f"From the picture {k.name}"
                    return seen
                got.text = f"What a local model sees in it: {seen.text}"
                got.missing = []
            self.file_long += len(got.text)
            got.text, cut = piece(got.text, text, room)
            missing += [f"{k.name}: {m}" for m in got.missing] + ([f"{k.name} is long, so I read only the parts that fit your question best"] if cut else [])
            parts.append(files.as_data(k, got))
        self.file_text = "\n\n".join(parts)
        try:
            reply = self._cloud(self._claude_model(), text) if claude else self._model(text)
        finally:
            self.file_text, self.file_local, self.file_long = "", False, 0
        reply.source = reply.source if reply.source.startswith("Done") else f"From {', '.join(k.name for k in kept[:4])}"
        if missing and not self.stopped:
            reply.text = f"{reply.text.rstrip()}\nNot read: {'; '.join(missing[:4])}"
        return reply

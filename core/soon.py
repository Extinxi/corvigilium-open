"""Asks something that may never answer. Another program can hang, and Corvus must not hang with it."""
import threading
import time

_stuck: list[threading.Thread] = []


def soon(work, otherwise, seconds: float = 3, look=lambda: None):
    """What work() gives, or `otherwise` when it takes too long. Its own faults come through. `look` is called while it waits, and may raise."""
    _stuck[:] = [t for t in _stuck if t.is_alive()]
    if len(_stuck) >= 8:  # so many programs that hang: no more is started until some let go
        return otherwise
    got, there = [], threading.Event()

    def run():
        try:
            got.append((work(), None))
        except Exception as e:
            got.append((None, e))
        there.set()
    t = threading.Thread(target=run, name="asks a program", daemon=True)
    t.start()
    until = time.monotonic() + seconds
    while not there.wait(0.03):
        look()
        if time.monotonic() > until:
            _stuck.append(t)
            return otherwise
    if got[0][1]:
        raise got[0][1]
    return got[0][0]

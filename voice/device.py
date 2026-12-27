"""One at a time at the sound device. The library for sound keeps one list of everything that is open and doesn't guard it,
and the microphone and the voice are opened and closed by different threads. Two at once can damage the program's memory.
"""
import threading
from contextlib import contextmanager

ONE = threading.RLock()   # held while something is opened, started, stopped or closed, never while it plays or records


@contextmanager
def opened(make):
    """An open stream that is opened and closed alone. What happens in between holds nothing back."""
    with ONE:
        stream = make()
        try:
            stream.start()
        except BaseException:
            stream.close()
            raise
    try:
        yield stream
    finally:
        with ONE:
            stream.stop()
            stream.close()

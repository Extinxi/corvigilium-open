"""Reads the text in a picture with Windows' own recognition. Nothing leaves the PC."""
import asyncio
import re
from pathlib import Path

MOST = 12_000_000  # pixels. Larger pictures are made smaller first


def _best(data: bytes, where: bool = False):
    """Read as English, which misses the least, and as Norwegian only when its letters are there."""
    norwegian = asyncio.run(_read(data, where, ("nb",)))
    if re.search("[æøå]", str(norwegian), re.I):
        return norwegian
    return asyncio.run(_read(data, where, ("en-GB", "en-US"))) or norwegian


def read(picture: Path | bytes) -> str:
    """The lines of text, or "" when there are none or Windows can't read the picture."""
    try:
        return _best(picture if isinstance(picture, bytes) else Path(picture).read_bytes())
    except (OSError, ImportError, RuntimeError, ValueError):
        return ""


def places(picture: bytes) -> list[tuple[str, tuple[int, int, int, int]]]:
    """The lines of text, each with where it stands in the picture: left, top, right, bottom."""
    try:
        return asyncio.run(_read(picture, True, ("en-GB", "en-US", "nb")))
    except (OSError, ImportError, RuntimeError, ValueError):
        return []


def page(picture: bytes) -> str:
    """The text laid out as it stands in the picture. In a calendar or a table, the lines alone don't say which column a word is in."""
    try:
        found = [(t, b) for t, b in _best(picture, True) if t.strip()]
    except (OSError, ImportError, RuntimeError, ValueError):
        return ""
    if not found:
        return ""
    letter = sorted((b[2] - b[0]) / len(t) for t, b in found)[len(found) // 2] or 1
    left, rows = min(b[0] for _, b in found), []
    for text, box in sorted(found, key=lambda f: (f[1][1] + f[1][3]) / 2):
        middle = (box[1] + box[3]) / 2
        if rows and rows[-1][0] <= middle <= rows[-1][1]:
            rows[-1][2].append((box[0], text))
        else:
            rows.append((box[1], box[3], [(box[0], text)]))
    lines = []
    for *_, row in rows:
        line = ""
        for x, text in sorted(row):
            line += " " * max(2 if line else 0, round((x - left) / letter) - len(line)) + text
        lines.append(line)
    return "\n".join(lines)


async def _read(data: bytes, where: bool = False, languages=("en-GB", "en-US")):
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapDecoder, BitmapPixelFormat, BitmapTransform, ColorManagementMode, ExifOrientationMode
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream
    engine = next((e for e in (OcrEngine.try_create_from_language(Language(t)) for t in languages if OcrEngine.is_language_supported(Language(t))) if e), None) or OcrEngine.try_create_from_user_profile_languages()
    if not engine:
        return [] if where else ""
    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(data)
    await writer.store_async()
    stream.seek(0)
    decoder = await BitmapDecoder.create_async(stream)
    wide, high, side = decoder.pixel_width, decoder.pixel_height, OcrEngine.max_image_dimension
    small = min(1.0, side / max(wide, high), (MOST / (wide * high)) ** 0.5)
    change = BitmapTransform()
    change.scaled_width, change.scaled_height = max(1, int(wide * small)), max(1, int(high * small))
    bitmap = await decoder.get_software_bitmap_transformed_async(BitmapPixelFormat.BGRA8, BitmapAlphaMode.PREMULTIPLIED, change, ExifOrientationMode.RESPECT_EXIF_ORIENTATION, ColorManagementMode.DO_NOT_COLOR_MANAGE)
    lines = (await engine.recognize_async(bitmap)).lines
    if not where:
        return "\n".join(line.text for line in lines)
    found = []
    for line in lines:
        r = [w.bounding_rect for w in line.words]
        found.append((line.text, tuple(round(v / small) for v in (min(b.x for b in r), min(b.y for b in r), max(b.x + b.width for b in r), max(b.y + b.height for b in r)))))
    return found

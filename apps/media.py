"""Pause, next and what is playing, for one program at a time, through Windows' own media control. Only runs on Windows."""
import asyncio

from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager


def _run(work):
    return asyncio.run(asyncio.wait_for(work, 5))


async def _session(app_id):
    """The program's own, or without a name the one Windows would pause itself."""
    if app_id is None:
        return (await Manager.request_async()).get_current_session()
    return next((s for s in (await Manager.request_async()).get_sessions() if s.source_app_user_model_id == app_id), None)


def now(app_id: str | None) -> dict | None:
    """{title, artist, playing, since}, `since` changes when a song starts. None when that program has played nothing since it was opened."""
    async def look():
        s = await _session(app_id)
        if not s:
            return None
        p = await s.try_get_media_properties_async()
        return {"title": p.title or "", "artist": p.artist or "", "since": s.get_timeline_properties().last_updated_time.timestamp(),
                "playing": s.get_playback_info().playback_status.name == "PLAYING"}
    return _run(look())


def tell(app_id: str | None, what: str) -> bool:
    """pause, play, next or previous."""
    async def do():
        s = await _session(app_id)
        if not s:
            return False
        return await {"pause": s.try_pause_async, "play": s.try_play_async, "next": s.try_skip_next_async,
                      "previous": s.try_skip_previous_async}[what]()
    return bool(_run(do()))

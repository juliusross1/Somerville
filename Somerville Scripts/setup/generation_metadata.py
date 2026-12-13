"""Most recent successful generation time for each Somerville generator."""
from datetime import datetime
from zoneinfo import ZoneInfo

USER_DATA_KEY = 'com.somerville.lastGenerated'


def generation_time():
    return datetime.now(ZoneInfo('America/Chicago')).isoformat(timespec='seconds')


def record_generation(glyph, script, timestamp=None):
    glyph.tags = list(dict.fromkeys(
        [str(tag) for tag in (glyph.tags or []) if str(tag).casefold() != 'generated']
        + ['Generated']))
    times = dict(glyph.userData[USER_DATA_KEY] or {})
    times[script] = timestamp or generation_time()
    glyph.userData[USER_DATA_KEY] = times

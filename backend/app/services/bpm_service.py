"""BPM of a song, worked out by listening to it (see bpm_worker)."""
import asyncio
import json
import sys
from pathlib import Path

from app.models.responses import LookupResult

_WORKER = Path(__file__).with_name("bpm_worker.py")
_TIMEOUT_SECONDS = 120
# Two minutes from the middle are enough, and skip a slow start or end
_LISTEN_SECONDS = 120
# Longer files are mixes, concerts or audiobooks, without one BPM
_MAX_MINUTES = 15

# One song at a time leaves the rest of the server for playing and saving
_lock = asyncio.Lock()


class BpmUnavailableError(Exception):
    """The BPM library is not installed."""


async def find_bpm(path: str, duration: float) -> LookupResult:
    """Raises BpmUnavailableError, or ValueError if the song can't be played."""
    if duration > _MAX_MINUTES * 60:
        return LookupResult(note=f"Skipped, longer than {_MAX_MINUTES} minutes")
    start = max(0.0, (duration - _LISTEN_SECONDS) / 2)
    async with _lock:
        process = await asyncio.create_subprocess_exec(
            "nice", sys.executable, str(_WORKER),
            path, str(start), str(start + _LISTEN_SECONDS),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            output, _ = await asyncio.wait_for(process.communicate(), _TIMEOUT_SECONDS)
        except TimeoutError:
            raise ValueError("Listening to this song took too long") from None
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()

    try:
        result = json.loads(output.splitlines()[-1])
    except (IndexError, ValueError):
        result = {"error": "The analysis stopped"}
    if result.get("error") == "missing":
        raise BpmUnavailableError
    if "error" in result:
        raise ValueError("This song can't be played, so it has no BPM")
    if result["bpm"] is None:
        return LookupResult(note="No clear beat")
    return LookupResult(value=str(result["bpm"]))

"""
Work out the BPM of one song. Run by bpm_service as a separate program:
python bpm_worker.py <file> <start second> <end second>

The analysis blocks everything else in its process, and a damaged file could crash it.
"""
import json
import sys

# Silence or a very short sound can give an absurd tempo
SLOWEST, FASTEST = 40, 220
# Essentia: 0-1 very low, 1-1.5 low, 1.5-3.5 good, above that excellent
MIN_CONFIDENCE = 1


def main(path: str, start: str, end: str) -> dict:
    try:
        import essentia

        essentia.log.infoActive = False
        essentia.log.warningActive = False
        from essentia.standard import EasyLoader, RhythmExtractor2013
    except ImportError:
        return {"error": "missing"}
    try:
        audio = EasyLoader(
            filename=path, sampleRate=44100, startTime=float(start), endTime=float(end)
        )()
        bpm, _, confidence, *_ = RhythmExtractor2013(method="multifeature")(audio)
    except RuntimeError as e:
        return {"error": str(e)}
    clear = confidence >= MIN_CONFIDENCE and SLOWEST <= bpm <= FASTEST
    return {"bpm": round(float(bpm)) if clear else None}


if __name__ == "__main__":
    print(json.dumps(main(*sys.argv[1:])))

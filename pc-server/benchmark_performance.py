"""Offline reproducible benchmark on a user-supplied mono PCM WAV and its transcript.
Uses a random localhost engine port; never captures audio or starts the LAN server.
"""
import argparse
import json
from pathlib import Path
import re
import statistics
import threading
import time
import wave
import numpy as np
from desktop import SpeechFragment, resample
from performance import PROFILES
from server import Models, translation_pieces

def words(value):
    return re.findall(r"[a-z']+", value.lower())

def wer(reference, actual):
    ref, hyp = words(reference), words(actual)
    row = list(range(len(hyp) + 1))
    for i, a in enumerate(ref, 1):
        next_row = [i]
        for j, b in enumerate(hyp, 1):
            next_row.append(min(row[j] + 1, next_row[j-1] + 1, row[j-1] + (a != b)))
        row = next_row
    return row[-1] / max(1, len(ref))

def summary(values):
    return round(statistics.median(values), 3) if values else None

def main():
    parser = argparse.ArgumentParser()
    for name in ("models", "runtime", "llama", "wav", "reference"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--gpu-llama", type=Path)
    parser.add_argument("--backends", nargs="+", choices=("cpu", "gpu"), default=["cpu"])
    parser.add_argument("--profiles", nargs="+", choices=tuple(PROFILES), default=list(PROFILES))
    args = parser.parse_args()
    args.runtime.mkdir(parents=True, exist_ok=True)
    with wave.open(str(args.wav), "rb") as wav:
        assert wav.getnchannels() == 1 and wav.getsampwidth() == 2
        rate = wav.getframerate()
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    reference = args.reference.read_text(encoding="utf-8-sig")
    cache = {}
    for backend in args.backends:
        started = time.monotonic()
        model = Models(args.models, args.runtime, args.llama, threading.Event(),
                       lambda status: print(status, flush=True), backend=backend,
                       gpu_llama=args.gpu_llama)
        print(f"Requested {backend}; actual {model.backend_detail}; startup {time.monotonic()-started:.3f}s", flush=True)
        try:
            # Warm the ASR and MT independently before collecting times.
            model.recognize(resample(pcm[:rate * 2], rate))
            with model.completion("This is a test.", True) as upstream:
                list(translation_pieces(upstream))
            for profile in args.profiles:
                captures, capture_times = [], []
                cursor = 0
                def collect(chunk):
                    captures.append(chunk)
                    capture_times.append(cursor / rate)
                fragment = SpeechFragment(rate, collect, profile)
                block = rate * 30 // 1000
                for pos in range(0, len(pcm), block):
                    chunk = pcm[pos:pos+block]
                    cursor = pos + len(chunk)
                    fragment.accept(chunk)
                fragment.flush()
                if profile not in cache:
                    asr, translated_input = [], []
                    for chunk in captures:
                        then = time.monotonic()
                        recognized = model.recognize(resample(chunk, rate))
                        asr.append(time.monotonic()-then)
                        translated_input.append(recognized)
                    cache[profile] = (asr, translated_input)
                asr, translated_input = cache[profile]
                first, complete, output = [], [], []
                for recognized in translated_input:
                    if not recognized:
                        continue
                    then = time.monotonic()
                    pieces = []
                    with model.completion(recognized, True) as upstream:
                        for piece in translation_pieces(upstream):
                            if not pieces:
                                first.append(time.monotonic()-then)
                            pieces.append(piece)
                    complete.append(time.monotonic()-then)
                    output.append("".join(pieces))
                print(json.dumps({"profile":profile,"backend":model.backend_detail,"chunks":len(captures),
                    "first_capture_s":round(capture_times[0],3) if captures else None,
                    "empty_asr":sum(not x for x in translated_input),
                    "wer":round(wer(reference, " ".join(translated_input)),3),
                    "asr_median_s":summary(asr),"first_token_median_s":summary(first),
                    "translation_median_s":summary(complete),
                    "recognized":" ".join(translated_input), "translation":" | ".join(output)},
                    ensure_ascii=True), flush=True)
        finally:
            model.close()
if __name__ == "__main__":
    main()

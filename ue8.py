"""Offline, receive-only FT8 decoder. One UTC-aligned WAV per invocation."""
import argparse
import json
import re
import sys

def decode(pcm, mode="joint", *, executor=None):
    import numpy as np
    from joint import receive, extra
    if mode not in ("base", "joint", "cq", "solo", "rc3", "rc4"):
        raise ValueError("Unknown mode")
    if pcm.shape != (180000,) or pcm.dtype != np.int16:
        raise ValueError("Expected 15 s of mono signed 16-bit PCM at 12000 Hz")
    if executor is not None and mode not in ("rc3","rc4"):
        raise ValueError("parallel execution requires rc3 or rc4")
    peaks = []
    rows = receive(pcm,initial=peaks,initial_limit=480 if mode in ("solo","rc3","rc4") else 0,executor=executor)
    if mode != "base":
        rows += extra(pcm, rows, assist=(mode == "cq"),initial=peaks[:230],executor=executor)
    if mode in ("solo","rc3","rc4"):
        from solo import supplement
        rows += supplement(pcm,rows,peaks)
        if mode in ("rc3","rc4"):
            from refine import extend
            rows += extend(pcm,rows,peaks,coherent=mode=="rc4")
        rows = [r for r in rows if "<..." not in r["msg"]]
    return [r for r in rows if r["msg"] and not re.search(
        r"^(I3=|N3=|<UNKNOWN|UNPACK)|<\.\.\.>|\?", r["msg"], re.I)]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("wav")
    p.add_argument("--mode", choices=["base", "joint", "cq", "solo", "rc3", "rc4"], default="joint")
    p.add_argument("--json", action="store_true")
    p.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    args = p.parse_args()
    try:
        from scipy.io import wavfile
        rate, pcm = wavfile.read(args.wav)
        if rate != 12000:
            raise ValueError("Expected 12000 Hz")
        if args.workers == 1:
            rows = decode(pcm, args.mode)
        else:
            from ordered import OrderedSearch
            with OrderedSearch(args.workers) as search:
                rows = decode(pcm, args.mode, executor=search)
    except (ImportError, OSError, ValueError, EOFError) as exc:
        p.error(f"{exc} (check WAV, dependencies and build.py)")
    if args.json:
        print(json.dumps(rows))
    else:
        for r in rows:
            print(f"{r['hz']:8.2f} Hz  DT {r['dt']:+.3f} s  {r['mode']:>8}  {r['msg']}")

if __name__ == "__main__":
    main()

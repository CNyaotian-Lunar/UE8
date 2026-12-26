"""Offline, receive-only FT8 decoder. One UTC-aligned WAV per invocation."""
import argparse
import json
import re
import sys

def decode(pcm, mode="joint"):
    import numpy as np
    from joint import receive, extra
    if mode not in ("base", "joint", "cq", "solo"):
        raise ValueError("Unknown mode")
    if pcm.shape != (180000,) or pcm.dtype != np.int16:
        raise ValueError("Expected 15 s of mono signed 16-bit PCM at 12000 Hz")
    peaks = []
    rows = receive(pcm,initial=peaks,initial_limit=480 if mode=="solo" else 0)
    if mode != "base":
        rows += extra(pcm, rows, assist=(mode == "cq"),initial=peaks[:230])
    if mode=="solo":
        from solo import supplement
        rows += supplement(pcm,rows,peaks)
        rows = [r for r in rows if "<..." not in r["msg"]]
    return [r for r in rows if r["msg"] and not re.search(
        r"^(I3=|N3=|<UNKNOWN|UNPACK)|<\.\.\.>|\?", r["msg"], re.I)]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("wav")
    p.add_argument("--mode", choices=["base", "joint", "cq", "solo"], default="joint")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    try:
        from scipy.io import wavfile
        rate, pcm = wavfile.read(args.wav)
        if rate != 12000:
            raise ValueError("Expected 12000 Hz")
        rows = decode(pcm, args.mode)
    except (ImportError, OSError, ValueError, EOFError) as exc:
        p.error(f"{exc} (check WAV, dependencies and build.py)")
    if args.json:
        print(json.dumps(rows))
    else:
        for r in rows:
            print(f"{r['hz']:8.2f} Hz  DT {r['dt']:+.3f} s  {r['mode']:>8}  {r['msg']}")

if __name__ == "__main__":
    main()

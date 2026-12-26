"""Synthesize a local FT8 receiver fixture. No sound device or radio access."""
import sys
import numpy as np
from scipy.io import wavfile
from frontend import phase

def fixture():
    tones = "3140652032247523504061147005134325373140652464557561564770300376175462233140652"
    ref = phase([int(t) for t in tones], 1920)
    y = np.random.default_rng(8).normal(0, 300, 180000)
    y[6000:6000+len(ref)] += 3000*(ref*np.exp(2j*np.pi*1500*np.arange(len(ref))/12000)).real
    return np.rint(y).astype(np.int16)

if __name__ == "__main__":
    with open(sys.argv[1] if len(sys.argv)>1 else "demo.wav", "xb") as f:
        wavfile.write(f,12000,fixture())

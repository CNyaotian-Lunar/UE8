"""Stage-local speculation for RC3. Use one context per sequential stream."""
from concurrent.futures import ProcessPoolExecutor, as_completed
import multiprocessing as mp
import os
import numpy as np
import frontend as front
import joint


def _views(storage):
    return np.frombuffer(storage, np.complex128).reshape(2, 90001)


def _init(storage):
    global spectra
    spectra = _views(storage)
    spectra.flags.writeable = False
    if os.name == "nt":
        front.native.single_worker8.restype = None
        front.native.single_worker8()
    else:
        front.native.omp_set_num_threads.restype = None
        front.native.omp_set_num_threads(1)
    probe = front.native.probe8
    probe.argtypes = front.decoder.argtypes
    front.decoder = probe


def _possible(stage, peak):
    t, f, score = peak
    if stage == 2:
        return any(joint.rescue(s, t, f, False) for s in spectra)
    _, _, obs, y, center = front.extract(spectra[0], t, f)
    return bool(front.attempt(obs) or
                front.coherent(y, t, center, obs, stage == 0 and score >= 5))


def _batch(stage, items):
    return [rank for rank, peak in items if _possible(stage, peak)]


def retire(completed):
    """Release contiguous batches only. Empty batches advance the cursor."""
    pending = {}
    cursor = 0
    for index, hits in completed:
        pending[index] = hits
        while cursor in pending:
            yield from pending.pop(cursor)
            cursor += 1
    if pending:
        raise RuntimeError("missing search batch")


class OrderedSearch:
    def __init__(self, workers):
        if workers not in range(1, 5):
            raise ValueError("expected 1 to 4 workers")
        self.workers = workers

    def __enter__(self):
        ctx = mp.get_context("spawn")
        self.storage = ctx.RawArray("d", 4 * 90001)
        self.pool = ProcessPoolExecutor(self.workers, mp_context=ctx,
                                        initializer=_init, initargs=(self.storage,))
        return self

    def __exit__(self, *exc):
        self.pool.shutdown(wait=True)

    def select(self, stage, peaks, rows, *snapshot):
        # Drain the entire stage before reusing the shared spectra for SIC.
        for dst, src in zip(_views(self.storage), snapshot):
            dst[:] = src
        items = []
        for rank, (t, f, score) in enumerate(peaks):
            if stage == 2 and score < 6:
                break
            if not any(abs(f-r["hz"]) < 1.3 and abs(t-r["dt"]-.5) < .08 for r in rows):
                items.append((rank, peaks[rank]))
        futures = {self.pool.submit(_batch, stage, items[i:i+6]): i//6
                   for i in range(0, len(items), 6)}
        # Re-evaluate positives on the owner with the current callsign state.
        # The serial loop rechecks proximity and duplicates after each commit.
        for rank in retire((futures[f], f.result()) for f in as_completed(futures)):
            yield rank, peaks[rank]

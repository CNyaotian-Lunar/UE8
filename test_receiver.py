import unittest
import numpy as np
from demo import fixture
from ue8 import decode

class TestReceiver(unittest.TestCase):
    def test_message(self):
        hit = next(r for r in decode(fixture(), "cq") if r["msg"] == "K1ABC W9XYZ EN37")
        self.assertAlmostEqual(hit["hz"], 1500, delta=0.5)
        self.assertAlmostEqual(hit["dt"], 0, delta=0.02)

    def test_silence(self):
        self.assertEqual(decode(np.zeros(180000, np.int16), "cq"), [])

    def test_format(self):
        for x in (np.zeros(10, np.int16), np.zeros(180000), np.zeros((180000,2), np.int16)):
            with self.assertRaises(ValueError):
                decode(x)

    def test_feedback(self):
        from joint import turbo, pair, phase
        tones = np.array(list(map(int,"3140652032247523504061147005134325373140652464557561564770300376175462233140652")))
        c = phase(tones,32)[16:-16].reshape(78,32) @ pair
        result, n = turbo(c/32, cq=False)
        self.assertEqual(result[0],"K1ABC W9XYZ EN37")
        self.assertEqual(n,0)
        self.assertIsNone(turbo(c*0,track=True,cq=False)[0])

    def test_trials(self):
        from frontend import trial_vectors, hypotheses, likelihood
        rng = np.random.default_rng(41)
        for _ in range(8):
            obs = rng.normal(size=(79,8)) + 1j*rng.normal(size=(79,8))
            ref = [likelihood(s) for _,s in hypotheses(obs)]
            np.testing.assert_allclose(trial_vectors(obs), ref, atol=1e-12, rtol=0)

    def test_native_feedback(self):
        from unittest.mock import patch
        import joint as j
        rng = np.random.default_rng(42)
        c = rng.normal(size=(2,78,64)) + 1j*rng.normal(size=(2,78,64))
        for cq in (False,True):
            out,cycles = j.feedback_vectors(c,cq)
            with patch.object(j,'read_bits',lambda v:v.copy()):
                for i in range(8):
                    v,n = j.turbo(c[i//4]*j.angles[i%4],rounds=15 if cq else 5,
                                  cycles=7,track=i%4==3,cq=cq)
                    self.assertEqual(n,cycles[i])
                    np.testing.assert_allclose(out[i],v,atol=1e-7,rtol=0)

    def test_phase_batch(self):
        from frontend import search,rotations,soft,read_bits,pair,phase
        tones = np.array(list(map(int,"3140652032247523504061147005134325373140652464557561564770300376175462233140652")))
        rng = np.random.default_rng(43)
        c = rng.normal(size=(8,78,64)) + 1j*rng.normal(size=(8,78,64))
        c[1] = phase(tones,32)[16:-16].reshape(78,32) @ pair/32
        out = np.empty((40,174))
        hits = np.empty(40,np.int32)
        search(c.ctypes.data,rotations.ctypes.data,3.8,40,out.ctypes.data,hits.ctypes.data)
        self.assertTrue(0 < hits.sum() < 40)
        from joint import retry
        for count in (1,4,8,39,40):
            retried = np.empty(count,np.int32)
            retry(out.ctypes.data,count,retried.ctypes.data)
            np.testing.assert_array_equal(retried,hits[:count])
        for i in range(40):
            e = np.ascontiguousarray((c[i//5]*rotations[i%5]).real*3.8)
            v = np.empty(174)
            soft(e.ctypes.data,v.ctypes.data)
            np.testing.assert_allclose(out[i],v,atol=1e-12,rtol=0)
            self.assertEqual(bool(hits[i]),bool(read_bits(v)))

    def test_solo(self):
        self.assertEqual(decode(np.zeros(180000,np.int16),'solo'),[])
        rows=decode(fixture(),'solo')
        self.assertEqual(sum(r['msg']=='K1ABC W9XYZ EN37' for r in rows),1)

    def test_local(self):
        import frontend as a
        from solo import vectors,rot
        rng=np.random.default_rng(73)
        x=rng.normal(size=(3,79,8))+1j*rng.normal(size=(3,79,8))
        actual=vectors(x).reshape(3,11,174)
        for row,result in zip(x,actual):
            row=row/np.median(abs(row))
            proj=(row[:,:,None]*rot).real
            best=proj.max(1)
            best[a.PILOT]=proj[a.PILOT,np.tile(a.SYNC,3)]
            ref=[abs(row[a.DATA])**2]
            for w in (3,5,9,15,2,4):
                support=[]
                for i in a.DATA:
                    start=i-w//2 if w%2 else i-i%w
                    support.append(best[start:start+w].sum(0)-best[i])
                s=np.array(support)
                ref.append((proj[a.DATA]+s[:,None,:]).max(2))
                if w%2:
                    weight=a.special.softmax(s*1.6,axis=1)
                    ref.append((proj[a.DATA]*weight[:,None,:]).sum(2))
            np.testing.assert_allclose(result,[a.likelihood(v) for v in ref],rtol=0,atol=1e-10)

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

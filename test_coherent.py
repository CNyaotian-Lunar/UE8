import unittest
import numpy as np
from frontend import phase
from cq_coherent import retry
from demo import fixture
from ue8 import decode


class TestCoherentCQ(unittest.TestCase):
    def test_offset(self):
        tones = "3140652" "00000000100406114700513432702" "3140652" "52747657056166064010134615661" "3140652"
        wave = phase(list(map(int, tones)), 1920)
        x = np.random.default_rng(75).normal(0, 300, 180000)
        x[6360:6360+len(wave)] += 100*(wave*np.exp(
            2j*np.pi*1360.36*np.arange(len(wave))/12000)).real
        hit = retry(np.rint(x).astype(np.int16), .52, 1360.)
        self.assertEqual(hit["msg"], "CQ W9XYZ EN37")
        self.assertAlmostEqual(hit["dt"], .03, delta=.02)
        self.assertAlmostEqual(hit["hz"], 1360.36, delta=.04)

    def test_negative(self):
        self.assertIsNone(retry(fixture(), .5, 1500.))
        self.assertEqual(decode(np.zeros(180000, np.int16), "rc4"), [])

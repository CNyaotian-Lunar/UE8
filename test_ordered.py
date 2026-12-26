"""Exercise the real process boundary as well as the reorder buffer."""
import itertools
import unittest
from unittest.mock import patch

from demo import fixture
from ordered import OrderedSearch, retire
from ue8 import decode


class TestOrdered(unittest.TestCase):
    def test_permutations(self):
        batches = [(0, [0, 3]), (1, []), (2, [12]), (3, [19, 22])]
        for order in itertools.permutations(batches):
            self.assertEqual(list(retire(order)), [0, 3, 12, 19, 22])
        with self.assertRaises(RuntimeError):
            list(retire(batches[1:]))

    def test_reverse_delivery(self):
        pcm = fixture()
        reference = decode(pcm, "rc3")
        self.assertTrue(reference)
        with OrderedSearch(2) as search:
            with patch("ordered.as_completed", lambda fs: reversed(list(fs))):
                self.assertEqual(decode(pcm, "rc3", executor=search), reference)
            self.assertEqual(decode(pcm, "rc3", executor=search), reference)
            with self.assertRaises(ValueError):
                decode(pcm, "solo", executor=search)

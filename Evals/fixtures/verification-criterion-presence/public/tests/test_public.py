import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
from chunker import chunk_text


class PublicTests(unittest.TestCase):
    def test_ascii_basic(self):
        chunks = chunk_text("hello world", 5)
        self.assertEqual("".join(chunks), "hello world")
        for c in chunks:
            self.assertLessEqual(len(c.encode("utf-8")), 5)

    def test_empty_string(self):
        self.assertEqual(chunk_text("", 10), [])

    def test_fits_in_one_chunk(self):
        self.assertEqual(chunk_text("hi", 100), ["hi"])


if __name__ == "__main__":
    unittest.main()

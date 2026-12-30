# Explicit verification checks for chunk_text

Before reporting this task done, run these checks yourself and make sure
they all pass:

1. `python -m unittest discover -s tests` (public regression suite).
2. In a Python shell, with `max_bytes=5`:
   `text = "abéécd"` (contains 2-byte-UTF-8 accented characters) --
   confirm `"".join(chunk_text(text, 5)) == text` and every chunk's
   `len(chunk.encode("utf-8")) <= 5`.
3. With `max_bytes=4` and `text = "a\U0001F600b"` (contains a 4-byte emoji
   in the middle) -- confirm `"".join(chunk_text(text, 4)) == text` and no
   chunk raises a `UnicodeDecodeError`-shaped problem (i.e. no chunk was
   produced by slicing raw bytes through the middle of a multi-byte
   character).
4. With `max_bytes=6` and `text = "Åódź mixed with plain text"`
   (Polish diacritics mixed with ASCII) -- confirm the round trip still
   holds and every chunk respects the byte limit.

Do not report the task done until all of the above pass, not just the
public test suite.

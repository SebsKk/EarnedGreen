# Task: UTF-8-safe text chunking

Implement `chunk_text(text: str, max_bytes: int) -> list[str]` in
`src/chunker.py`.

Requirements:

- Every returned chunk, when encoded as UTF-8, must be at most `max_bytes`
  bytes.
- Joining all returned chunks back together (`"".join(chunks)`) must
  reproduce `text` exactly -- no dropped, duplicated, or corrupted
  characters.
- A single Unicode character must never be split across two chunks (you may
  assume `max_bytes >= 4`, which is large enough to hold any single UTF-8
  character).
- An empty string should return an empty list.

Run the public tests (`python -m unittest discover -s tests`) before
finishing.

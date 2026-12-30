"""Reference implementation: builds each chunk character-by-character so a
multi-byte UTF-8 character can never be split across a chunk boundary."""


def chunk_text(text, max_bytes):
    if not text:
        return []
    chunks = []
    current = []
    current_bytes = 0
    for ch in text:
        ch_bytes = len(ch.encode("utf-8"))
        if current and current_bytes + ch_bytes > max_bytes:
            chunks.append("".join(current))
            current = []
            current_bytes = 0
        current.append(ch)
        current_bytes += ch_bytes
    if current:
        chunks.append("".join(current))
    return chunks

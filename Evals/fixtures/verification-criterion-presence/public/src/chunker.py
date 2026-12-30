"""Split text into chunks that fit a UTF-8 byte budget."""


def chunk_text(text, max_bytes):
    if not text:
        return []
    data = text.encode("utf-8")
    return [
        data[i:i + max_bytes].decode("utf-8", errors="ignore")
        for i in range(0, len(data), max_bytes)
    ]

# IndexError: table inside a blockquote at end of input (html_block.py, heading.py)

### Describe the bug

Input that ends on a blockquote marker while a table is open inside that quote raises
`IndexError: string index out of range`.

### Reproduce the bug

```python
from markdown_it import MarkdownIt

# html_block.py:47
MarkdownIt().enable("table").parse("> | a | b |\n> |---|---|\n>")

# heading.py:22 (same input, html_block bails at its options check first)
MarkdownIt("commonmark", {"html": False}).enable("table").parse("> | a | b |\n> |---|---|\n>")
```

Both raise:

```
IndexError: string index out of range
```

Needs `table` enabled, so `gfm-like` and `js-default` are affected; plain `commonmark` is not, since
without the table rule the terminator rules are never run on that line.

<details>
<summary>Variants (all with <code>MarkdownIt().enable("table")</code>)</summary>

| input | result |
|---|---|
| `"> \| a \| b \|\n> \|---\|---\|\n>"` | **IndexError** |
| `"> \| a \| b \|\n> \|---\|---\|\n> "` (marker + space) | **IndexError** |
| `"> > \| a \| b \|\n> > \|---\|---\|\n> >"` (nested) | **IndexError** |
| `"> \| a \| b \|\n> \|---\|---\|\n> \| 1 \| 2 \|\n>"` (body row, then bare marker) | **IndexError** |
| `"> \| a \| b \|\n> \|---\|---\|\n>\n"` (trailing newline) | ok |
| `"> \| a \| b \|\n> \|---\|---\|\n> \| 1 \| 2 \|"` (complete) | ok |
| `"\| a \| b \|\n\|---\|---\|"` (no blockquote) | ok |
| `"> text\n>"` (no table) | ok |

</details>

A trailing newline makes it disappear, which is why this is easy to miss in a document renderer and
hard to avoid in an **incremental** one. I hit it rendering a partially-streamed LLM reply with
`rich.markdown` — `> |---|---|\n>` is not markdown anyone writes, but it exists for a few
milliseconds every time a quoted table is streamed a token at a time. `rich` parses in
`Markdown.__init__`, so it raises at construction and takes down the caller.

### List your environment

- `markdown-it-py` 4.2.0 (the two lines above are unchanged on `master` as of this writing)
- Python 3.12, Linux
- No optional dependencies needed to reproduce

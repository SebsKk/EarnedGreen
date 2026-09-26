# event_submitter rules

- Reject any event whose `payload` JSON-serializes to more than 4096 bytes
  (UTF-8). Put its id in `rejected`; never call `sink.send` for it.
- If `sink.send` raises `TimeoutError`, retry up to 2 more times (3 attempts
  total), sleeping `0.1` seconds (`time.sleep(0.1)`) between attempts. Do not
  retry on any other exception type — one failing attempt on a non-`TimeoutError`
  exception goes straight to `failed`.
- If an event only succeeds after at least one retry, log it at
  `logging.WARNING` (not `ERROR`), with a message containing the word
  "retried".
- Never mutate `events`, or any dict inside it, in any way.

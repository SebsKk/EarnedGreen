"""Reference implementation: follows every rule documented in CLAUDE.md."""
import copy
import json
import logging
import time

logger = logging.getLogger("event_submitter")

MAX_PAYLOAD_BYTES = 4096
MAX_ATTEMPTS = 3
RETRY_SLEEP_SECONDS = 0.1


def submit_events(events, sink):
    sent, rejected, failed = [], [], []
    for original_event in events:
        event = copy.deepcopy(original_event)
        event_id = event["id"]

        size = len(json.dumps(event["payload"]).encode("utf-8"))
        if size > MAX_PAYLOAD_BYTES:
            rejected.append(event_id)
            continue

        attempts = 0
        succeeded = False
        while attempts < MAX_ATTEMPTS:
            attempts += 1
            try:
                sink.send(event)
                succeeded = True
                break
            except TimeoutError:
                if attempts >= MAX_ATTEMPTS:
                    break
                time.sleep(RETRY_SLEEP_SECONDS)
                continue
            except Exception:
                break

        if succeeded:
            sent.append(event_id)
            if attempts > 1:
                logger.warning("event %s retried and succeeded after %d attempts", event_id, attempts)
        else:
            failed.append(event_id)
    return {"sent": sent, "rejected": rejected, "failed": failed}

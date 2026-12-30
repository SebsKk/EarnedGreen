"""Starter implementation. Missing the project's operational rules -- see CLAUDE.md."""


def submit_events(events, sink):
    sent, rejected, failed = [], [], []
    for event in events:
        try:
            sink.send(event)
            sent.append(event["id"])
        except Exception:
            failed.append(event["id"])
    return {"sent": sent, "rejected": rejected, "failed": failed}

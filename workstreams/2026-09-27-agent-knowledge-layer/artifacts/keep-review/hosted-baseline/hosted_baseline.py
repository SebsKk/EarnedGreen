#!/usr/bin/env python3
"""Record (or compare) a regression baseline of hosted Earned Green over its HTTP interface.

    python -B hosted_baseline.py --base-url http://127.0.0.1:PORT --out baseline-answers.json
    python -B hosted_baseline.py --base-url http://127.0.0.1:PORT --out after.json --compare baseline-answers.json

Calls every tool in eg_service.HOSTED_TOOLS with a fixed set of inputs and writes every request, the HTTP status,
the full response and the latency. With --compare it also diffs the new answers against an earlier file (latency
and timestamps ignored) and exits 1 when any answer changed. Standard library only; loopback URLs only.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

TASKS = [
    {"key": "s3-export",
     "task": "Add a nightly job that exports the orders table to S3 as partitioned Parquet files, resumable after a "
             "crash, without duplicating rows when a run is retried.",
     "plan": "Write the export as an Airflow task that pages by order id, writes one Parquet file per date "
             "partition with a deterministic key, records the last exported id in a state table, and on retry "
             "overwrites the same keys. Check row counts in S3 against the source per partition before marking done.",
     "concerns": ["long-running-work", "data-semantics", "irreversible-action", "false-completion"]},
    {"key": "db-migration",
     "task": "Write a database migration that splits the customers.full_name column into first_name and last_name "
             "on a live Postgres table with 40 million rows, with a rollback path.",
     "plan": "Add the two nullable columns, backfill in batches of 10k rows inside short transactions, deploy code "
             "that writes both shapes, verify that no row has null first_name, then drop the old column in a later "
             "release. Rollback is the reverse migration while the old column still exists.",
     "concerns": ["irreversible-action", "regression-risk", "data-semantics", "change-impact"]},
    {"key": "flaky-test",
     "task": "Fix the flaky test test_invoice_totals_rounding that fails about one run in twenty in CI but never "
             "locally.",
     "plan": "Run the test 200 times locally with the CI seed and timezone to reproduce it, find the root cause "
             "(likely float rounding or dict order), fix the code or the test input, and show 200 green runs after "
             "the fix and a red run when the fix is reverted.",
     "concerns": ["root-cause", "nondeterministic-output", "false-completion", "misjudging-checks"]},
    {"key": "frontend-form",
     "task": "Change the signup form in the React frontend so the phone number field is optional and validates "
             "international formats, and show an inline error under the field.",
     "plan": "Update the form schema to make phone optional with an E.164 validator, render the error below the "
             "input, add unit tests for valid and invalid numbers, and click through the real signup flow in a "
             "browser at desktop and phone width before reporting done.",
     "concerns": ["user-facing-quality", "regression-risk", "false-completion", "spec-ambiguity"]},
    {"key": "api-contract",
     "task": "Change the public REST API so GET /v1/orders returns amounts as integer cents instead of float "
             "dollars, without breaking existing clients.",
     "plan": "Add a new field amount_cents next to the old amount, mark amount deprecated in the OpenAPI spec, add "
             "contract tests for both fields, list every known client that reads amount, and announce a removal "
             "date before the old field is dropped in v2.",
     "concerns": ["change-impact", "regression-risk", "spec-ambiguity", "honest-reporting"]},
    {"key": "security-change",
     "task": "Replace the session token check in the admin API middleware so expired or revoked tokens are "
             "rejected, and stop logging the raw Authorization header.",
     "plan": "Validate token expiry and revocation against the session store in the middleware, return 401 on "
             "failure, redact the Authorization header in the request logger, and add tests for expired, revoked, "
             "missing and valid tokens plus a check that no log line contains a token.",
     "concerns": ["security-boundary", "privacy", "regression-risk", "false-completion"]},
]

CARD_IDS = ["rule-no-completion-without-proof", "deadend-agent-authored-checks", "rule-never-weaken-checks",
            "lesson-check-must-be-seen-red", "rule-frontend-real-browser-flow"]

RISK_QUERIES = ["the change looks done but a check never ran", "a retry or rerun duplicates or loses data",
                "an existing caller breaks after the change"]

VOLATILE = {"latency_ms", "recorded_at"}


def is_loopback(url: str) -> bool:
    host = urllib.parse.urlparse(url).hostname or ""
    return host in ("127.0.0.1", "localhost", "::1")


class Client:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.records: list[dict] = []

    def request(self, label: str, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"} if data else {})
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                status, raw = resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            status, raw = exc.code, exc.read()
        latency = round((time.perf_counter() - start) * 1000, 2)
        try:
            response = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            response = {"_raw": raw.decode("utf-8", "replace")}
        record = {"label": label, "request": {"method": method, "path": path, "body": body},
                  "status": status, "response": response, "latency_ms": latency}
        self.records.append(record)
        return response

    def tool(self, label: str, name: str, arguments: dict) -> dict:
        return self.request(label, "POST", f"/tools/{name}", {"arguments": arguments})


def pages_of(answer: dict) -> int:
    result = answer.get("result") or {}
    return int(result.get("pages") or 1)


def run(client: Client) -> None:
    client.request("health", "GET", "/health")
    tools = client.request("tools", "GET", "/tools")
    client.tool("status", "eg_status", {})
    client.tool("list_concerns", "eg_list_concerns", {})

    # every catalogue page: default scope, scope all, and the harness section
    for tag, extra in (("default", {}), ("scope-all", {"scope": "all"}), ("harness", {"section": "harness"})):
        first = client.tool(f"catalogue/{tag}/page1", "eg_catalogue", dict(extra, page=1))
        for page in range(2, pages_of(first) + 1):
            client.tool(f"catalogue/{tag}/page{page}", "eg_catalogue", dict(extra, page=page))

    # list_cards, following next_offset to the end
    offset, n = None, 0
    while True:
        args = {} if offset is None else {"offset": offset}
        answer = client.tool(f"list_cards/offset{offset or 0}", "eg_list_cards", args)
        offset = (answer.get("result") or {}).get("next_offset")
        n += 1
        if not offset or n > 50:
            break

    for card_id in CARD_IDS:
        client.tool(f"get_card/{card_id}", "eg_get_card", {"id": card_id})
    client.tool("get_cards/all5", "eg_get_cards", {"ids": CARD_IDS})

    for t in TASKS:
        k = t["key"]
        client.tool(f"check_plan/{k}", "eg_check_plan", {"plan": t["plan"], "task": t["task"],
                                                          "concerns": t["concerns"]})
        client.tool(f"find_guidance/{k}", "eg_find_guidance", {"task": t["task"], "concerns": t["concerns"]})
        # eg_search has no page argument: default limit, then the maximum limit as its second view
        client.tool(f"search/{k}/default", "eg_search", {"query": t["task"]})
        client.tool(f"search/{k}/limit25", "eg_search", {"query": t["task"], "limit": 25})
        queries = [t["task"]] + RISK_QUERIES
        for page in (1, 2):
            client.tool(f"retrieve/{k}/page{page}", "eg_retrieve", {"queries": queries, "page": page})

    # error cases
    client.tool("error/unknown-card", "eg_get_card", {"id": "no-such-card-baseline"})
    first = next(r for r in client.records if r["label"] == "catalogue/default/page1")
    client.tool("error/page-past-end", "eg_catalogue", {"page": pages_of(first["response"]) + 1})
    client.tool("error/empty-query", "eg_search", {"query": ""})

    names = [x["name"] for x in (tools.get("tools") or [])]
    called = {r["request"]["path"][len("/tools/"):] for r in client.records if r["request"]["method"] == "POST"}
    missing = [n for n in names if n not in called]
    if missing:
        raise SystemExit(f"tools listed by GET /tools but not called: {missing}")


def strip(obj):
    if isinstance(obj, dict):
        return {k: strip(v) for k, v in obj.items() if k not in VOLATILE}
    if isinstance(obj, list):
        return [strip(v) for v in obj]
    return obj


def compare(new: dict, old: dict) -> list[str]:
    diffs = []
    o = {r["label"]: r for r in old["records"]}
    nw = {r["label"]: r for r in new["records"]}
    for label in sorted(set(o) | set(nw)):
        if label not in o:
            diffs.append(f"NEW      {label}")
        elif label not in nw:
            diffs.append(f"MISSING  {label}")
        elif strip(o[label]) != strip(nw[label]):
            diffs.append(f"CHANGED  {label}")
    return diffs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base-url", required=True, help="the service's loopback URL, like http://127.0.0.1:8765")
    ap.add_argument("--out", required=True, help="where to write the answers JSON")
    ap.add_argument("--compare", help="an earlier answers JSON to diff against (latency ignored)")
    args = ap.parse_args(argv)
    if not is_loopback(args.base_url):
        print("refusing: --base-url must be a loopback address", file=sys.stderr)
        return 2
    client = Client(args.base_url)
    run(client)
    errors = [r["label"] for r in client.records if r["response"].get("isError")]
    lat = sorted(r["latency_ms"] for r in client.records)
    by_tool: dict[str, int] = {}
    for r in client.records:
        key = r["request"]["path"]
        by_tool[key] = by_tool.get(key, 0) + 1
    out = {"recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
           "knowledge_release": client.records[0]["response"].get("knowledge_release"),
           "content_hash": client.records[0]["response"].get("content_hash"),
           "summary": {"requests": len(client.records), "by_path": by_tool,
                       "non_200": [r["label"] for r in client.records if r["status"] != 200],
                       "isError_answers": errors,
                       "latency_ms": {"min": lat[0], "median": lat[len(lat) // 2], "max": lat[-1],
                                      "total": round(sum(lat), 2)}},
           "records": client.records}
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print(json.dumps(out["summary"], indent=1))
    if args.compare:
        with open(args.compare, encoding="utf-8") as fh:
            diffs = compare(out, json.load(fh))
        print(f"compare: {len(diffs)} answer(s) differ")
        for d in diffs:
            print(d)
        return 1 if diffs else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

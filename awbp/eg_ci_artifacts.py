"""This repository's workflow artifacts, for the eg-required workflow's selection step (release 0.7.12.1, CI cost).

    python -B eg_ci_artifacts.py find NAME          prints the run id of an unexpired artifact named exactly NAME
    python -B eg_ci_artifacts.py readmap DEST_DIR   saves the newest eg-readmap from the default branch as
                                                    DEST_DIR/eg-readmap.json and prints one line saying where from

Environment: API (GitHub's API url), REPO (owner/name), GH_TOKEN (the job's token, actions: read), DEFAULT_BRANCH.
find answers nothing on any trouble (no token, an API error, a timeout), so the workflow checks everything instead of
skipping on a guess; readmap answers why it has no map. Both always exit 0. Standard library only.
"""
from __future__ import annotations

import io
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile

TIMEOUT = 20
MAP_NAME = "eg-readmap"
MAP_FILE = "eg-readmap.json"


def _get(url: str, timeout: int = TIMEOUT) -> bytes:
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {os.environ.get('GH_TOKEN', '')}",
                                                   "Accept": "application/vnd.github+json",
                                                   "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return answer.read()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102, ANN001
        return None


def _download(url: str, timeout: int = 60) -> bytes:
    """An artifact archive. GitHub answers with a redirect to signed blob storage, which refuses a request that
    still carries the GitHub token (urllib keeps it across a redirect), so the redirect is followed by hand,
    without the token: the signed URL is its own authorization."""
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {os.environ.get('GH_TOKEN', '')}",
                                                   "Accept": "application/vnd.github+json",
                                                   "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout) as answer:
            return answer.read()
    except urllib.error.HTTPError as exc:
        where = exc.headers.get("Location") if exc.code in (301, 302, 303, 307, 308) else None
        exc.close()
        if not where:
            raise
    where = urllib.parse.urljoin(url, where)
    scheme = urllib.parse.urlparse(where).scheme
    # Only on to https, or to the same scheme as the API (a local test server): never file: or a downgrade.
    if scheme != "https" and scheme != urllib.parse.urlparse(url).scheme:
        raise ValueError(f"refusing a redirect to a {scheme} URL")
    with urllib.request.urlopen(urllib.request.Request(where), timeout=timeout) as answer:
        return answer.read()


def _listed(name: str, per_page: int) -> list[dict]:
    api, repo = os.environ.get("API", "https://api.github.com").rstrip("/"), os.environ.get("REPO", "")
    url = f"{api}/repos/{repo}/actions/artifacts?per_page={per_page}&name={urllib.parse.quote(name)}"
    items = json.loads(_get(url)).get("artifacts")
    return [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def _ready() -> bool:
    return bool(os.environ.get("GH_TOKEN") and os.environ.get("REPO"))


def _own(item: dict) -> bool:
    """Made by a run of this repository's own code: a pull request from a fork runs the fork's workflow, so its
    artifacts never count as a green record or a read map (0.7.12.1 review)."""
    run = item.get("workflow_run") or {}
    repo_id, head_id = run.get("repository_id"), run.get("head_repository_id")
    return isinstance(repo_id, int) and repo_id == head_id


def find(name: str) -> str:
    """The run id of an unexpired artifact named exactly name, or "" (also on any trouble)."""
    if not _ready():
        return ""
    try:
        for item in _listed(name, 20):
            if item.get("name") == name and not item.get("expired") and _own(item):
                return str((item.get("workflow_run") or {}).get("id") or "?")
    except Exception:  # noqa: BLE001 - nothing found means everything is checked
        return ""
    return ""


def readmap(dest: str) -> str:
    """Save the newest read map made on the default branch; the line says where it came from or why there is none."""
    branch = os.environ.get("DEFAULT_BRANCH", "")
    if not _ready() or not branch:
        return "read map: not looked up (no token or default branch); data files select every test"
    try:
        items = _listed(MAP_NAME, 30)
    except Exception as exc:  # noqa: BLE001
        return f"read map: not read ({type(exc).__name__}); data files select every test"
    for item in items:
        run = item.get("workflow_run") or {}
        if item.get("name") != MAP_NAME or item.get("expired") or run.get("head_branch") != branch or not _own(item):
            continue
        try:
            with zipfile.ZipFile(io.BytesIO(_download(str(item["archive_download_url"])))) as archive:
                data = archive.read(MAP_FILE)
            if not isinstance(json.loads(data), dict):
                raise ValueError("not an object")
        except Exception as exc:  # noqa: BLE001 - only the newest counts: an older map would be wrong about reads
            return f"read map: the newest could not be read ({type(exc).__name__}); data files select every test"
        os.makedirs(dest, exist_ok=True)
        with open(os.path.join(dest, MAP_FILE), "wb") as handle:
            handle.write(data)
        return f"read map: from run {run.get('id')}"
    return "read map: none on the default branch yet (the first full run makes one); data files select every test"


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "find":
        answer = find(argv[1])
        if answer:
            print(answer)
        return 0
    if len(argv) == 2 and argv[0] == "readmap":
        print(readmap(argv[1]))
        return 0
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

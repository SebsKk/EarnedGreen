#!/usr/bin/env python3
"""Embedding providers for the optional dense ranking in knowledge.retrieve (retrieval P1).

knowledge.retrieve is BM25 only unless a caller passes a provider. A provider has a `model`
name, a `dimension`, `embed(texts) -> vectors` (one vector per text, in order) and `metered()`
(True when its calls are recorded by the company meter):

  OpenAIEmbeddings   text-embedding-3-small over OpenAI's HTTP API with httpx, the way the AI
                     platform does it (ArtificialIntelligence backend/app/space/models.py), so
                     the platform can reuse it. It is a PAID call, so before any request it
                     refuses (raises ProviderUnavailable) unless ALL of these hold:
                       EG_EMBEDDINGS=1 is set (exactly "1");
                       a key is present (EG_OPENAI_API_KEY, else OPENAI_API_KEY);
                       the meter is recording in this process: hermes_ai_meter imports AND
                       hermes_ai_meter.installed() is True (its start-up hook ran; the AI
                       platform's deploy installs it). There is no override: a paid call
                       never runs unrecorded.
                     Every request runs inside hermes_ai_meter.scope(product="Operations",
                     stage="earned-green-retrieval"). 429 and 5xx answers are retried up to
                     ATTEMPTS times in all, waiting Retry-After (capped) or a doubling backoff.
                     OPENAI_BASE_URL is honoured, as on the platform, but only for a URL the
                     meter records as OpenAI (host_refusal: a plain lower-case https host with no
                     port, user, trailing dot or IP literal, and a path with no '.', '..' or empty
                     segments that httpx parses as written; then
                     hermes_ai_meter.providers.provider_for(host) must say "openai"; with no such
                     function, only api.openai.com). Any other URL is refused.
                     A watchdog cuts each request REQUEST_MAX_SECONDS after it is sent, at any
                     stage: a request on the wire ends within REQUEST_WALL_MAX and the meter
                     records it (as failed when cut), and a connection that completes after the
                     cut is closed before anything is sent, so a cut request never sends. After the dense deadline
                     (knowledge.retrieve) no new request or retry starts, and a request already sent
                     is waited for, up to knowledge.DENSE_EXIT_WAIT once per process exit, and the
                     meter flushed. Only a process killed outright skips that wait.
  FixtureEmbeddings  recorded vectors, for tests: no network, no cost.

VectorCache keeps vectors by content hash (model, dimension and text), in memory and, when the
caller names a folder, in one JSON file per model and dimension there. It embeds missing texts
in batches and stores each batch as soon as it returns, so a later failure never throws away
work already paid for. It refuses a folder inside the Earned Green checkout, and drops a damaged
entry on load (it is fetched again). Nothing here names a machine path: the folder is always the
caller's (EG_EMBEDDINGS_CACHE for the MCP server). Name a folder whenever EG_EMBEDDINGS=1: without
one each process embeds the corpus afresh, and provider float noise can then move a near tie.

Standard library only at import time; httpx is imported only when OpenAIEmbeddings really calls.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import re
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

ENABLE_ENV = "EG_EMBEDDINGS"
CACHE_ENV = "EG_EMBEDDINGS_CACHE"
TIMEOUT_ENV = "EG_EMBEDDINGS_TIMEOUT"
KEY_ENVS = ("EG_OPENAI_API_KEY", "OPENAI_API_KEY")
BASE_URL_ENV = "OPENAI_BASE_URL"
DEFAULT_BASE_URL = "https://api.openai.com/v1"
OPENAI_MODEL = "text-embedding-3-small"
OPENAI_DIMENSION = 1536
METER_PRODUCT = "Operations"
METER_STAGE = "earned-green-retrieval"
BATCH = 96                       # texts per request, as the AI platform batches its index
TIMEOUT_SECONDS, CONNECT_SECONDS = 10.0, 5.0   # httpx limits per operation: read, write and pool 10 s, connect 5 s
REQUEST_MAX_SECONDS = 20.0       # a watchdog cuts each request this long after it is sent, at any stage
WATCHDOG_GRACE = 2.0             # time for a cut socket to fail the blocked call and the meter to finish it
# The longest a request can be on the wire: the watchdog shuts its sockets down at REQUEST_MAX_SECONDS
# (TLS, upload, headers or body alike) and the blocked call fails at once; a connection that completes only
# after the cut (a slow name lookup or connect) is closed before anything is sent. A slow lookup or connect
# can still hold the worker thread past this, but such a request never sends, so it is never billed.
# knowledge.DENSE_EXIT_WAIT must exceed this (a test holds them in step).
REQUEST_WALL_MAX = REQUEST_MAX_SECONDS + WATCHDOG_GRACE
ATTEMPTS = 3                     # tries per request on 429 or 5xx, the first included
BACKOFF_SECONDS = 0.5            # then 1.0: doubling, unless Retry-After says otherwise
RETRY_AFTER_MAX = 10.0           # a longer Retry-After is capped (the caller's deadline still applies)
CHECKOUT = Path(__file__).resolve().parent.parent


class ProviderUnavailable(RuntimeError):
    """The provider cannot run here (not enabled, no key, no meter, no httpx, a refused or failed
    request). knowledge.retrieve treats it like any provider error: BM25 alone, and `dense` says why."""


def enabled(environ=None) -> bool:
    """EG_EMBEDDINGS=1, exactly: the explicit switch for paid embedding calls (no other value turns it on)."""
    env = os.environ if environ is None else environ
    return env.get(ENABLE_ENV, "") == "1"


def _meter():
    try:
        import hermes_ai_meter
    except ImportError:
        return None
    return hermes_ai_meter


def meter_refusal() -> str | None:
    """Why the meter would not record a call made here, or None when it is recording (the module
    imports and installed() is True, the check the AI platform's metering.installed() makes)."""
    meter = _meter()
    if meter is None:
        return "the company meter (hermes_ai_meter) is not installed in this Python, so a paid call would go unrecorded"
    check = getattr(meter, "installed", None)
    try:
        live = bool(check()) if callable(check) else False
    except Exception:                                # noqa: BLE001  a broken meter is not a recording one
        live = False
    if not live:
        return ("the company meter is not recording in this process (hermes_ai_meter.installed() is false; "
                "run python -m hermes_ai_meter.startup install), so a paid call would go unrecorded")
    return None


_PLAIN_HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+")
_URL_UNSAFE = re.compile(r"[\s\\\x00-\x1f\x7f]")


def host_refusal(url: str) -> str | None:
    """Why a request to `url` would go unrecorded, or None when the meter records it as OpenAI.

    The host is checked exactly as the meter will see it, with no normalisation the meter does not do:
    the URL must be https, its host part a plain lower-case DNS name and nothing else (no port, no
    user, no trailing dot, no IP address, no upper case, no query or fragment), and its path canonical
    (no '.', '..' or empty segments, and the same path when httpx parses the URL). httpx may still
    percent-encode the path or lower-case the scheme as it sends; the meter's patterns record either form
    as OpenAI. Then the meter's own
    host map decides (hermes_ai_meter.providers.provider_for(host) == "openai", and endpoint_for, when it
    exists, must call the path a billed endpoint); without the map, only api.openai.com passes."""
    try:
        parts = urlsplit(url)
    except ValueError:
        parts = None
    if parts is None or _URL_UNSAFE.search(url) or parts.scheme != "https" or parts.query or parts.fragment:
        return (f"{BASE_URL_ENV} must be a plain https URL (no spaces, backslashes, query or fragment), "
                "so the meter sees the request as sent")
    host = parts.netloc
    if (len(host) > 253 or not _PLAIN_HOST.fullmatch(host)
            or all(label.isdigit() for label in host.split("."))):
        return (f"{BASE_URL_ENV} names the host {host!r}: only a plain lower-case host name (no port, user, "
                "trailing dot, upper case or IP address) is allowed, so the meter sees it exactly")
    segments = parts.path.split("/")
    if any(seg.lower().replace("%2e", ".") in (".", "..") for seg in segments) or "//" in parts.path:
        return (f"{BASE_URL_ENV} has a path with '.', '..' or empty segments, which the HTTP client rewrites "
                "before sending; give the canonical path so the meter sees the request as sent")
    path = parts.path
    try:
        import httpx
        sent = httpx.URL(url)
    except ImportError:
        sent = None
    except Exception:                                # noqa: BLE001  a URL httpx cannot build is never sent
        return f"{BASE_URL_ENV} is not a URL the HTTP client can send"
    if sent is not None and (sent.host != host or sent.path != parts.path or sent.port is not None):
        return (f"{BASE_URL_ENV} would be sent as {sent.host}{sent.path}, not as written; give the canonical "
                "URL so the meter sees the request as sent")
    try:
        import hermes_ai_meter.providers as meter_map
    except ImportError:
        meter_map = None
    provider_for = getattr(meter_map, "provider_for", None)
    if callable(provider_for):
        try:
            known = provider_for(host) == "openai"
            endpoint_for = getattr(meter_map, "endpoint_for", None)
            if known and callable(endpoint_for):
                known = bool(endpoint_for("openai", "POST", path))
        except Exception:                            # noqa: BLE001  a broken map records nothing we can rely on
            known = False
    else:
        known = host == "api.openai.com"
    if not known:
        return (f"the host {host} (from {BASE_URL_ENV}) is not one the company meter records as OpenAI, "
                "so a paid call there would go unrecorded")
    return None


def stop_requested() -> bool:
    """True when the dense step that started this thread passed its deadline (knowledge.retrieve sets
    the thread's `eg_stop` event): no new request or retry may start."""
    import threading
    ev = getattr(threading.current_thread(), "eg_stop", None)
    return ev is not None and ev.is_set()


def meter_scope():
    """hermes_ai_meter.scope(product="Operations", stage="earned-green-retrieval"). Callers check
    meter_refusal() first; with no meter module this is a no-op only for that reason."""
    meter = _meter()
    if meter is None:
        return contextlib.nullcontext()
    return meter.scope(product=METER_PRODUCT, stage=METER_STAGE)


class EmbeddingProvider:
    """The interface knowledge.retrieve calls: `model`, `dimension`, `embed(texts) -> vectors`,
    `metered()`. `batch` (optional) is how many texts VectorCache sends per embed call."""
    model: str = ""
    dimension: int = 0
    batch: int = BATCH

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError

    def metered(self) -> bool:
        return False


class OpenAIEmbeddings(EmbeddingProvider):
    """text-embedding-3-small through OpenAI's /embeddings with httpx. Refuses unless enabled, keyed
    and metered.

    `environ` (default os.environ) is read at each call, so a test can pass a dict; `transport` is an
    httpx transport and `sleep` the wait between retries, for tests that must not touch the network."""

    def __init__(self, model: str = OPENAI_MODEL, dimension: int = OPENAI_DIMENSION, environ=None,
                 transport=None, sleep=time.sleep, network_backend=None, verify=True):
        self.model, self.dimension = model, dimension
        self._environ, self._transport, self._sleep = environ, transport, sleep
        # network_backend (an httpcore backend, which the watchdog wraps) and verify (httpx's TLS setting) are
        # for tests that serve a local socket; production uses httpx's own backend and verification.
        self._backend, self._verify = network_backend, verify

    def _env(self):
        return os.environ if self._environ is None else self._environ

    def key(self) -> str | None:
        env = self._env()
        for name in KEY_ENVS:
            if env.get(name, "").strip():
                return env[name].strip()
        return None

    def refusal(self) -> str | None:
        """Why this provider will not call, or None when it may."""
        if not enabled(self._env()):
            return f"{ENABLE_ENV} is not set to 1: embedding calls are paid and off by default"
        if not self.key():
            return f"no API key: set {' or '.join(KEY_ENVS)}"
        return meter_refusal() or host_refusal(self.base_url() + "/embeddings")

    def base_url(self) -> str:
        return (self._env().get(BASE_URL_ENV, "").strip() or DEFAULT_BASE_URL).rstrip("/")

    def metered(self) -> bool:
        """True only when a request would pass every check: switch, key, meter and host."""
        return self.refusal() is None

    def _post(self, client, httpx, url: str, body: dict, sockets: list) -> dict:
        """One request, retried on 429 and 5xx, its parsed JSON answer. Every attempt is checked against the
        switch, key, meter and host first, and sent and read inside the meter's scope. A watchdog timer
        started as the request is sent shuts down the client's sockets at REQUEST_MAX_SECONDS, whatever stage
        the request is at (TLS, upload, waiting for headers, reading the body), so the blocked call fails at
        once and the meter records the call as failed. A connection that completes after the cut is closed
        before anything is sent. So nothing is sent after REQUEST_MAX_SECONDS and no request is on the wire
        past REQUEST_WALL_MAX."""
        import threading
        cut_msg = f"/embeddings cut by the watchdog at {REQUEST_MAX_SECONDS:g} s"
        for attempt in range(1, ATTEMPTS + 1):
            if stop_requested():
                raise ProviderUnavailable("stopped: the dense deadline passed, so no new request or retry is sent")
            why = self.refusal()
            if why:
                raise ProviderUnavailable(why)
            cut = threading.Event()
            if isinstance(sockets, _Watch):
                sockets.cut = cut                    # a connection made after the cut is closed unused

            def watchdog(cut=cut):
                cut.set()
                _shut(sockets)
            timer = threading.Timer(REQUEST_MAX_SECONDS, watchdog)
            timer.daemon = True
            headers, code = {}, 0
            try:
                with meter_scope():
                    timer.start()
                    try:
                        request = client.build_request("POST", url, json=body,
                                                       headers={"Authorization": f"Bearer {self.key()}"})
                        response = client.send(request, stream=True)
                    except httpx.HTTPError as exc:
                        if cut.is_set():
                            raise ProviderUnavailable(cut_msg) from None
                        raise ProviderUnavailable(f"embedding request failed: {type(exc).__name__}") from None
                    try:
                        code = response.status_code
                        if code < 400:
                            try:
                                data = response.read()
                            except httpx.HTTPError as exc:
                                if cut.is_set():
                                    raise ProviderUnavailable(cut_msg) from None
                                raise ProviderUnavailable(f"embedding answer failed: {type(exc).__name__}") from None
                            try:
                                return json.loads(data)
                            except ValueError:
                                raise ProviderUnavailable("/embeddings answered with something that is not JSON") from None
                        headers = dict(response.headers)
                    finally:
                        response.close()
            finally:
                timer.cancel()
            if (code == 429 or code >= 500) and attempt < ATTEMPTS:
                wait = BACKOFF_SECONDS * 2 ** (attempt - 1)
                try:
                    wait = min(RETRY_AFTER_MAX, max(0.0, float(headers.get("retry-after", wait))))
                except ValueError:
                    pass
                self._sleep(wait)
                continue
            raise ProviderUnavailable(f"/embeddings answered {code}"
                                      + (f" after {attempt} attempts" if attempt > 1 else ""))
        raise ProviderUnavailable("/embeddings: no attempt was made")   # not reached

    def _client(self, httpx, sockets: list):
        """An httpx client whose connections register their sockets in `sockets`, for the watchdog. A test
        transport (the transport argument) is used as given."""
        timeout = httpx.Timeout(TIMEOUT_SECONDS, connect=CONNECT_SECONDS)
        if self._transport is not None:
            return httpx.Client(timeout=timeout, transport=self._transport)
        transport = httpx.HTTPTransport(retries=0, verify=self._verify)
        pool = getattr(transport, "_pool", None)
        inner = self._backend or getattr(pool, "_network_backend", None)
        if pool is None or inner is None:
            raise ProviderUnavailable("this httpx has no connection pool the watchdog can reach, so a request "
                                      "could not be bounded")
        pool._network_backend = _WatchedBackend(inner, sockets)
        return httpx.Client(timeout=timeout, transport=transport)

    def embed(self, texts: list[str]) -> list[list[float]]:
        why = self.refusal()
        if why:
            raise ProviderUnavailable(why)
        try:
            import httpx
        except ImportError:
            raise ProviderUnavailable("httpx is not installed") from None
        base = self.base_url()
        out: list[list[float]] = []
        sockets = _Watch()
        with self._client(httpx, sockets) as client:
            for start in range(0, len(texts), BATCH):
                batch = list(texts[start:start + BATCH])
                body = {"model": self.model, "input": batch}
                if self.dimension != OPENAI_DIMENSION:
                    body["dimensions"] = self.dimension      # text-embedding-3 models shorten on request
                answer = self._post(client, httpx, f"{base}/embeddings", body, sockets)
                rows = sorted(answer["data"], key=lambda r: r["index"])
                if len(rows) != len(batch):
                    raise ProviderUnavailable(f"/embeddings returned {len(rows)} vectors for {len(batch)} texts")
                out.extend(row["embedding"] for row in rows)
        return out


def _shut(sockets: list) -> None:
    """Fail any call blocked on the sockets in `sockets`: shut each down in both directions (which wakes a
    blocked read on Linux and macOS) and, on Windows, where shutdown does not wake it, close it too."""
    import socket as _socket
    for sock in list(sockets):
        with contextlib.suppress(OSError):
            sock.shutdown(_socket.SHUT_RDWR)
        if os.name == "nt":
            with contextlib.suppress(OSError):
                sock.close()


class _Watch(list):
    """The sockets of one client, and `cut`: the current request's watchdog event (set when it fires)."""
    cut = None


class _WatchedBackend:
    """An httpcore network backend that records each connection's socket in `sockets`, so the request
    watchdog can shut it down. A connection that completes after the current request's watchdog fired (a
    slow name lookup or connect) is closed before anything is sent on it, so a cut request never sends.
    Everything else is the wrapped backend's."""

    def __init__(self, inner, sockets: list):
        self.inner, self.sockets = inner, sockets

    def _watch(self, stream):
        sock = stream.get_extra_info("socket")
        if sock is not None:
            self.sockets.append(sock)                # first registered, then checked: the watchdog sets its
        cut = getattr(self.sockets, "cut", None)     # flag before it shuts sockets, so no order slips through
        if cut is not None and cut.is_set():
            with contextlib.suppress(Exception):
                stream.close()
            import httpcore
            raise httpcore.ConnectError(f"cut by the watchdog at {REQUEST_MAX_SECONDS:g} s before anything was sent")
        return stream

    def connect_tcp(self, *args, **kwargs):
        return self._watch(self.inner.connect_tcp(*args, **kwargs))

    def connect_unix_socket(self, *args, **kwargs):
        return self._watch(self.inner.connect_unix_socket(*args, **kwargs))

    def sleep(self, seconds: float) -> None:
        self.inner.sleep(seconds)


class FixtureEmbeddings(EmbeddingProvider):
    """Recorded vectors: {text: vector}. A text with no recorded vector raises ProviderUnavailable.
    `calls` records each batch asked for, so a test can see what the cache spared. Never metered:
    it makes no paid call."""

    def __init__(self, vectors: dict[str, list[float]], model: str = "fixture", dimension: int | None = None,
                 batch: int = BATCH):
        self.vectors = dict(vectors)
        self.model = model
        self.dimension = dimension if dimension is not None else len(next(iter(self.vectors.values()), []))
        self.batch = batch
        self.calls: list[list[str]] = []

    @classmethod
    def from_file(cls, path) -> "FixtureEmbeddings":
        """A JSON file {"model": ..., "dimension": ..., "vectors": {text: vector}}."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(data["vectors"], model=data.get("model", "fixture"), dimension=data.get("dimension"))

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        missing = [t for t in texts if t not in self.vectors]
        if missing:
            raise ProviderUnavailable(f"no recorded vector for {len(missing)} text(s), e.g. {missing[0][:60]!r}")
        return [list(self.vectors[t]) for t in texts]


def content_key(model: str, dimension: int, text: str) -> str:
    return hashlib.sha256(f"{model}\n{dimension}\n{text}".encode("utf-8")).hexdigest()


def _valid(v, dimension) -> bool:
    return (isinstance(v, list) and len(v) == dimension
            and all(not isinstance(x, bool) and isinstance(x, (int, float)) and math.isfinite(x) for x in v))


class VectorCache:
    """Vectors by content hash, in memory and, with a folder, in <folder>/vectors-<model>-<dimension>.json.

    The folder is the caller's; one inside the Earned Green checkout is refused (ValueError)."""

    def __init__(self, folder=None):
        self.folder = None
        if folder:
            path = Path(folder).expanduser().resolve()
            if path == CHECKOUT or CHECKOUT in path.parents:
                raise ValueError(f"the embedding cache folder must be outside the Earned Green checkout ({CACHE_ENV})")
            self.folder = path
        self._memory: dict[str, list[float]] = {}
        self._loaded: set[str] = set()

    def _file(self, provider) -> Path | None:
        if self.folder is None:
            return None
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", str(provider.model))
        return self.folder / f"vectors-{safe}-{int(provider.dimension)}.json"

    def _load(self, provider) -> None:
        path = self._file(provider)
        if path is None or str(path) in self._loaded:
            return
        self._loaded.add(str(path))
        if path.is_file():
            try:
                stored = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                stored = {}
            if isinstance(stored, dict):
                for k, v in stored.items():
                    if _valid(v, provider.dimension):        # a damaged entry is dropped and fetched again
                        self._memory.setdefault(k, v)

    def _save(self, provider, keys: list[str]) -> None:
        path = self._file(provider)
        if path is None:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            stored = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        except (OSError, ValueError):
            stored = {}
        if not isinstance(stored, dict):
            stored = {}
        stored.update({k: self._memory[k] for k in sorted(keys)})
        fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(stored, fh, sort_keys=True)
            os.replace(tmp, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.remove(tmp)
            raise

    def vectors(self, provider, texts: list[str], deadline: float | None = None) -> list[list[float]]:
        """One vector per text. Texts not cached yet go to provider.embed in batches of provider.batch,
        in order; each batch is stored (and saved) as soon as it returns. With `deadline` (a
        time.monotonic() value), no batch starts after it."""
        self._load(provider)
        keys = [content_key(provider.model, provider.dimension, t) for t in texts]
        missing, seen = [], set()
        for k, t in zip(keys, texts):
            if k not in self._memory and k not in seen:
                missing.append((k, t))
                seen.add(k)
        size = max(1, int(getattr(provider, "batch", BATCH) or BATCH))
        for start in range(0, len(missing), size):
            if stop_requested() or (deadline is not None and time.monotonic() >= deadline):
                raise ProviderUnavailable(f"timed out with {len(missing) - start} texts still to embed")
            chunk = missing[start:start + size]
            got = provider.embed([t for _k, t in chunk])
            if not isinstance(got, (list, tuple)) or len(got) != len(chunk):
                raise ProviderUnavailable(f"{len(got) if isinstance(got, (list, tuple)) else 'no'} vectors for "
                                          f"{len(chunk)} texts")
            checked = [check_vector(v, provider.dimension) for v in got]
            for (k, _t), v in zip(chunk, checked):
                self._memory[k] = v
            self._save(provider, [k for k, _t in chunk])
        return [self._memory[k] for k in keys]


def check_vector(v, dimension: int) -> list[float]:
    """The vector as a list of finite floats of the provider's dimension, or ProviderUnavailable."""
    if not isinstance(v, (list, tuple)) or len(v) != dimension:
        raise ProviderUnavailable(f"a vector of length {len(v) if isinstance(v, (list, tuple)) else '?'}, "
                                  f"not {dimension}")
    out = []
    for x in v:
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
            raise ProviderUnavailable("a vector holds a value that is not a finite number")
        out.append(float(x))
    return out


def timeout_from(environ=None, default: float | None = None) -> float | None:
    """EG_EMBEDDINGS_TIMEOUT in seconds (a positive number), else `default`."""
    env = os.environ if environ is None else environ
    try:
        value = float(env.get(TIMEOUT_ENV, "").strip())
    except ValueError:
        return default
    return value if value > 0 and math.isfinite(value) else default


def from_environment(environ=None):
    """(provider, cache) for the MCP server: (None, None) unless EG_EMBEDDINGS=1, else OpenAIEmbeddings
    and a VectorCache in EG_EMBEDDINGS_CACHE (memory only when unset). The provider still refuses
    without a key or the meter, and retrieve then answers BM25 alone and says why."""
    env = os.environ if environ is None else environ
    if not enabled(env):
        return None, None
    return OpenAIEmbeddings(environ=environ), VectorCache(env.get(CACHE_ENV, "").strip() or None)

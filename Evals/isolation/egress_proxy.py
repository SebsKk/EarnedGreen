"""Allowlisting HTTPS egress proxy for the Earned Green agent sandbox (Evals/isolation/wsl-sandbox.sh).

It runs on the host side, outside the sandbox. The sandbox has no network of its own: the only way out is
TCP to 127.0.0.1:3128 inside the sandbox, which socat relays over a Unix socket to this proxy.

    python3 -I -B egress_proxy.py --listen unix:PATH --allowlist FILE [--parent-pid PID]
    python3 -I -B egress_proxy.py --listen tcp:127.0.0.1:PORT --allowlist FILE     (tests)

Rules, in order:
  * Only HTTP CONNECT is served (HTTPS and anything else tunnelled over TLS). Plain HTTP requests are
    refused with 403, so no cleartext request leaves.
  * The requested host must match the allowlist file: one entry per line, "#" starts a comment,
    "host" allows that host on port 443, "host:port" on that port, "*.example.com" any subdomain (not
    example.com itself). Names are compared lower case without a trailing dot. An IP address is allowed
    only when it is listed itself.
  * After the 200, the client's TLS ClientHello is read before any byte leaves: its server name (SNI) must be
    present and equal the CONNECT host, and Encrypted Client Hello is refused. Otherwise a client could
    CONNECT an allowed host behind a shared edge (a CDN) and ask that edge for any other site (domain
    fronting). Only TLS tunnels pass; the refused tunnel is closed.
  * The host is resolved once, here, and every address it resolves to must be public (no loopback, private,
    link-local or reserved address), so an allowlisted name cannot be pointed at this machine or the local
    network. The connection goes to one of exactly the addresses that were checked; the name is never
    looked up again, so a second DNS answer cannot redirect it.
  * When the environment this proxy starts in has HTTPS_PROXY (or https_proxy) set to an http:// proxy,
    allowed connections are tunnelled through it (a corporate proxy); the allowlist still applies first,
    and that proxy resolves the name.
Every refusal is written to stderr as one line starting "sandbox egress refused:". Standard library only.
"""
from __future__ import annotations

import argparse
import base64
import ctypes
import ipaddress
import os
import select
import signal
import socket
import socketserver
import struct
import sys
import threading
import time
from urllib.parse import unquote, urlsplit

MAX_HEADER = 64 * 1024
MAX_HELLO = 64 * 1024
CONNECT_TIMEOUT = 20


# --- the allowlist ----------------------------------------------------------------------------------------

def normalize_host(host: str) -> str:
    host = host.strip().lower().rstrip(".")
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    return host


def split_host_port(text: str, default_port: int | None = 443) -> tuple[str, int | None]:
    text = text.strip()
    if text.startswith("["):
        end = text.find("]")
        if end < 0:
            raise ValueError(f"unclosed bracket in {text!r}")
        host, rest = text[1:end], text[end + 1:]
        if rest and not rest.startswith(":"):
            raise ValueError(f"unexpected text after the address in {text!r}")
        port_text = rest[1:] if rest else ""
    elif text.count(":") == 1:
        host, port_text = text.split(":")
    elif text.count(":") > 1:
        raise ValueError(f"an IPv6 address must be written in brackets: {text!r}")
    else:
        host, port_text = text, ""
    if port_text:
        if not port_text.isdigit() or port_text.startswith("0") or not 1 <= int(port_text) <= 65535:
            raise ValueError(f"bad port in {text!r}")
        return normalize_host(host), int(port_text)
    return normalize_host(host), default_port


def load_allowlist(path: str) -> list[tuple[str, int]]:
    entries = []
    with open(path, encoding="utf-8-sig") as handle:
        for number, raw in enumerate(handle, 1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            try:
                host, port = split_host_port(line)
            except ValueError as error:
                raise ValueError(f"{path}:{number}: {error}") from None
            wildcard_ok = host.startswith("*.") and "*" not in host[2:] and len(host) > 2
            if not host or "/" in host or " " in host or ("*" in host and not wildcard_ok):
                raise ValueError(f"{path}:{number}: not a host name: {line!r}")
            entries.append((host, port))
    return entries


def allowed(allowlist: list[tuple[str, int]], host: str, port: int) -> bool:
    host = normalize_host(host)
    for entry_host, entry_port in allowlist:
        if entry_port != port:
            continue
        if entry_host.startswith("*."):
            if host.endswith(entry_host[1:]) and len(host) > len(entry_host) - 1:
                return True
        elif host == entry_host:
            return True
    return False


def is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


NAT64 = ipaddress.ip_network("64:ff9b::/96")
NAT64_LOCAL = ipaddress.ip_network("64:ff9b:1::/48")


def is_public(address) -> bool:
    """is_global, and for IPv6 forms that carry an IPv4 address inside (mapped, NAT64, 6to4, Teredo) that
    IPv4 address must be public too: Python calls 64:ff9b::7f00:1 global although it reaches 127.0.0.1."""
    if not address.is_global:
        return False
    if address.version == 6:
        inner = []
        if address.ipv4_mapped:
            inner.append(address.ipv4_mapped)
        if address in NAT64_LOCAL:
            return False
        if address in NAT64:
            inner.append(ipaddress.IPv4Address(int(address) & 0xFFFFFFFF))
        if address.sixtofour:
            inner.append(address.sixtofour)
        if address.teredo:
            inner.extend(address.teredo)
        return all(item.is_global for item in inner)
    return True


def public_addresses(host: str, port: int) -> list[tuple]:
    """Resolve and return the socket addresses, or raise PermissionError when any address is not public."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not infos:
        raise OSError(f"{host} did not resolve")
    for family, _type, _proto, _name, sockaddr in infos:
        address = ipaddress.ip_address(sockaddr[0].split("%", 1)[0])
        if not is_public(address):
            raise PermissionError(f"{host} resolves to a non-public address ({address})")
    return [(family, sockaddr) for family, _type, _proto, _name, sockaddr in infos]


# --- upstream proxy ---------------------------------------------------------------------------------------

def upstream_from_env(env=os.environ) -> tuple[str, int, str | None] | None:
    value = env.get("HTTPS_PROXY") or env.get("https_proxy")
    if not value:
        return None
    parts = urlsplit(value if "://" in value else "http://" + value)
    if parts.scheme != "http" or not parts.hostname:
        raise ValueError(f"HTTPS_PROXY must be an http:// proxy for the sandbox egress proxy, got scheme {parts.scheme!r}")
    auth = None
    if parts.username is not None:
        token = f"{unquote(parts.username)}:{unquote(parts.password or '')}".encode("utf-8")
        auth = "Basic " + base64.b64encode(token).decode("ascii")
    return parts.hostname, parts.port or 80, auth


# --- the server -------------------------------------------------------------------------------------------

def read_head(conn: socket.socket) -> tuple[bytes, bytes]:
    """The request head up to the blank line, and any bytes the client already sent after it (an optimistic
    client sends its TLS ClientHello right behind the CONNECT); those are kept, never dropped."""
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = conn.recv(4096)
        if not chunk:
            break
        data += chunk
        if len(data) > MAX_HEADER:
            break
    head, sep, rest = data.partition(b"\r\n\r\n")
    return (head + sep, rest) if sep else (data, b"")


# --- the TLS ClientHello: the name the client will really talk to ---------------------------------------------

class HelloError(Exception):
    pass


ECH_EXTENSION = 0xFE0D


def read_client_hello(conn: socket.socket, already: bytes) -> bytes:
    """Read whole TLS records until the first handshake message (the ClientHello) is complete; return the raw
    bytes read, which are forwarded unchanged. Anything that is not a TLS handshake is refused."""
    data = already
    while True:
        body, offset = b"", 0
        while offset + 5 <= len(data):
            if data[offset] != 0x16:
                raise HelloError("the tunnel did not start with a TLS handshake")
            length = struct.unpack_from(">H", data, offset + 3)[0]
            if offset + 5 + length > len(data):
                break
            body += data[offset + 5:offset + 5 + length]
            offset += 5 + length
        if data and data[0] != 0x16:
            raise HelloError("the tunnel did not start with a TLS handshake")
        if len(body) >= 4:
            if body[0] != 1:
                raise HelloError("the first TLS handshake message is not a ClientHello")
            if len(body) >= 4 + int.from_bytes(body[1:4], "big"):
                return data
        if len(data) > MAX_HELLO:
            raise HelloError("the ClientHello is too large")
        chunk = conn.recv(16384)
        if not chunk:
            raise HelloError("the client closed before a complete ClientHello")
        data += chunk


def hello_server_name(records: bytes) -> str | None:
    """The server_name (SNI) of a ClientHello given as whole TLS records; None when it has none. Raises
    HelloError for a malformed hello or one that uses Encrypted Client Hello (its real name is hidden)."""
    body, offset = b"", 0
    while offset + 5 <= len(records):
        length = struct.unpack_from(">H", records, offset + 3)[0]
        body += records[offset + 5:offset + 5 + length]
        offset += 5 + length
    try:
        pos = 4 + 2 + 32                                   # handshake header, client_version, random
        pos += 1 + body[pos]                               # session_id
        pos += 2 + struct.unpack_from(">H", body, pos)[0]  # cipher_suites
        pos += 1 + body[pos]                               # compression_methods
        if pos == len(body):
            return None                                    # no extensions at all
        end = pos + 2 + struct.unpack_from(">H", body, pos)[0]
        pos += 2
        name = None
        while pos + 4 <= end:
            ext_type, ext_len = struct.unpack_from(">HH", body, pos)
            ext = body[pos + 4:pos + 4 + ext_len]
            if ext_type == ECH_EXTENSION:
                raise HelloError("the ClientHello uses Encrypted Client Hello, so its real server name is hidden")
            if ext_type == 0:
                list_len = struct.unpack_from(">H", ext, 0)[0]
                item = 2
                while item + 3 <= 2 + list_len:
                    name_type, name_len = ext[item], struct.unpack_from(">H", ext, item + 1)[0]
                    if name_type == 0:
                        if name is not None:
                            raise HelloError("the ClientHello names more than one server")
                        name = ext[item + 3:item + 3 + name_len].decode("ascii")
                    item += 3 + name_len
            pos += 4 + ext_len
        return name
    except (IndexError, struct.error, UnicodeDecodeError) as error:
        raise HelloError(f"malformed ClientHello ({error})") from None


# --- connecting: to the address that was checked, never by name again --------------------------------------------

def connect_address(family: int, sockaddr: tuple) -> socket.socket:
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.settimeout(CONNECT_TIMEOUT)
    try:
        sock.connect(sockaddr)
    except OSError:
        sock.close()
        raise
    return sock


def connect_checked(host: str, port: int, resolve=None, connect=None) -> socket.socket:
    """Resolve once, require every address to be public, then connect to one of exactly those addresses. The
    name is never looked up again, so a second DNS answer (rebinding) cannot change where the bytes go."""
    resolve = resolve or public_addresses
    connect = connect or connect_address
    last = None
    for family, sockaddr in resolve(host, port):
        try:
            return connect(family, sockaddr)
        except OSError as error:
            last = error
    raise last or OSError(f"no address for {host}")


def relay(a: socket.socket, b: socket.socket) -> None:
    sockets = [a, b]
    try:
        while True:
            readable, _, broken = select.select(sockets, [], sockets, 300)
            if broken or not readable:
                return
            for source in readable:
                chunk = source.recv(65536)
                if not chunk:
                    return
                (b if source is a else a).sendall(chunk)
    except OSError:
        return


def refuse(conn: socket.socket, status: str | None, reason: str, request: str) -> None:
    """Log the refusal; answer with an HTTP status unless the tunnel is already open (then just close)."""
    print(f"sandbox egress refused: {request} ({reason})", file=sys.stderr, flush=True)
    if status is None:
        return
    body = f"Earned Green sandbox: {reason}\n".encode("utf-8")
    try:
        conn.sendall(f"HTTP/1.1 {status}\r\nContent-Type: text/plain\r\nContent-Length: {len(body)}\r\n"
                     f"Connection: close\r\n\r\n".encode("ascii") + body)
    except OSError:
        pass


class Handler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        conn = self.request
        conn.settimeout(CONNECT_TIMEOUT)
        head, early = read_head(conn)
        if not head.endswith(b"\r\n\r\n"):
            refuse(conn, "400 Bad Request", "incomplete or oversized request head", "?")
            return
        line = head.split(b"\r\n", 1)[0].decode("latin-1")
        parts = line.split()
        if len(parts) != 3 or parts[0].upper() != "CONNECT":
            refuse(conn, "403 Forbidden", "only HTTPS through CONNECT is allowed", line[:200])
            return
        try:
            host, port = split_host_port(parts[1], default_port=None)
        except ValueError as error:
            refuse(conn, "400 Bad Request", str(error), line[:200])
            return
        if port is None:
            refuse(conn, "400 Bad Request", "CONNECT needs host:port", line[:200])
            return
        request = f"CONNECT {host}:{port}"
        if not allowed(self.server.allowlist, host, port):
            refuse(conn, "403 Forbidden", "host not in the sandbox allowlist", request)
            return
        # The tunnel is accepted, but nothing leaves until the client's TLS ClientHello names the same host:
        # the CONNECT host alone does not decide where a shared edge (a CDN) sends the bytes (domain fronting).
        try:
            conn.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            hello = read_client_hello(conn, early)
            sni = hello_server_name(hello)
        except HelloError as error:
            refuse(conn, None, str(error), request)
            return
        except OSError as error:
            refuse(conn, None, f"no ClientHello: {error}", request)
            return
        if sni is None:
            refuse(conn, None, "the ClientHello has no server name (SNI)", request)
            return
        if normalize_host(sni) != host:
            refuse(conn, None, f"the ClientHello names {sni!r}, not the CONNECT host", request)
            return
        try:
            upstream = self.open_upstream(host, port)
        except PermissionError as error:
            refuse(conn, None, str(error), request)
            return
        except OSError as error:
            refuse(conn, None, f"cannot reach {host}:{port}: {error}", request)
            return
        try:
            upstream.sendall(hello)
            conn.settimeout(None)
            upstream.settimeout(None)
            relay(conn, upstream)
        except OSError:
            pass
        finally:
            upstream.close()

    def open_upstream(self, host: str, port: int) -> socket.socket:
        chain = self.server.upstream
        if chain is None:
            return connect_checked(host, port, self.server.resolve, self.server.connect)
        proxy_host, proxy_port, auth = chain
        sock = socket.create_connection((proxy_host, proxy_port), timeout=CONNECT_TIMEOUT)
        target = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
        request = f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n"
        if auth:
            request += f"Proxy-Authorization: {auth}\r\n"
        sock.sendall((request + "\r\n").encode("ascii"))
        head, rest = read_head(sock)
        status = head.split(b"\r\n", 1)[0].split()
        if len(status) < 2 or status[1] != b"200" or rest:
            sock.close()
            first = head.split(b"\r\n", 1)[0].decode("latin-1")
            raise OSError(f"the upstream proxy answered {first!r}")
        return sock


class TCPServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(listen: str, allowlist, upstream):
    if listen.startswith("unix:"):
        path = listen[5:]
        server = socketserver.ThreadingUnixStreamServer(path, Handler)
        server.daemon_threads = True
        os.chmod(path, 0o600)
    elif listen.startswith("tcp:"):
        host, port = listen[4:].rsplit(":", 1)
        server = TCPServer((host, int(port)), Handler)
    else:
        raise ValueError("--listen takes unix:PATH or tcp:HOST:PORT")
    server.allowlist = allowlist
    server.upstream = upstream
    server.resolve = public_addresses
    server.connect = connect_address
    return server


def die_with_parent(parent_pid: int) -> None:
    """Exit when the wrapper that started this proxy is gone, even if it was killed with SIGKILL."""
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        libc.prctl(1, signal.SIGTERM, 0, 0, 0)   # PR_SET_PDEATHSIG
    except (OSError, AttributeError):
        pass

    def watch():
        while True:
            if os.getppid() != parent_pid:
                os._exit(0)
            time.sleep(1)

    if os.getppid() != parent_pid:
        os._exit(0)
    threading.Thread(target=watch, daemon=True).start()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Allowlisting CONNECT proxy for the agent sandbox.")
    parser.add_argument("--listen", required=True)
    parser.add_argument("--allowlist", required=True)
    parser.add_argument("--parent-pid", type=int)
    args = parser.parse_args(argv)
    try:
        allowlist = load_allowlist(args.allowlist)
        upstream = upstream_from_env()
        server = make_server(args.listen, allowlist, upstream)
    except (OSError, ValueError) as error:
        print(f"sandbox egress proxy: {error}", file=sys.stderr, flush=True)
        return 78
    if args.parent_pid:
        die_with_parent(args.parent_pid)
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    if args.listen.startswith("tcp:"):
        print(f"listening on {server.server_address[0]}:{server.server_address[1]}", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

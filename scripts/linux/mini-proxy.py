#!/usr/bin/env python3
"""mini-proxy — HTTP proxy biasa (stdlib only).

Handle CONNECT (HTTPS) dan absolute-form request (GET/POST http://...).
Resolve dengan AF_UNSPEC supaya IPv6 bisa dipakai. Semua traffic keluar
melalui routing lokal — di netns node, itu berarti lewat WARP full tunnel.
"""
import argparse
import errno
import select
import socket
import sys
import threading

BUFSIZE = 65536
IDLE_TIMEOUT = 300


def log(msg):
    print(f"[mini-proxy] {msg}", file=sys.stderr, flush=True)


def pipe(src, dst):
    try:
        while True:
            r, _, _ = select.select([src], [], [], IDLE_TIMEOUT)
            if not r:
                break
            data = src.recv(BUFSIZE)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass
    finally:
        for s in (src, dst):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def connect_first(host, port):
    """Coba semua hasil resolve; IPv6 diprioritaskan (egress WARP v6),
    fallback v4 bila v6 tidak tercapai."""
    try:
        infos = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)
    except socket.gaierror:
        return None
    infos.sort(key=lambda i: 0 if i[0] == socket.AF_INET6 else 1)
    for fam, st, proto, _sa_family, sockaddr in infos:
        s = socket.socket(fam, st, proto)
        s.settimeout(15)
        try:
            s.connect(sockaddr)
            s.settimeout(None)
            return s
        except OSError:
            s.close()
    return None


def handle(conn, addr):
    try:
        conn.settimeout(30)
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = conn.recv(BUFSIZE)
            if not chunk:
                return
            buf += chunk
            if len(buf) > 1_000_000:
                return
        head, _, rest = buf.partition(b"\r\n\r\n")
        lines = head.decode("latin1", "replace").split("\r\n")
        parts = lines[0].split(" ")
        if len(parts) < 3:
            return
        method, target = parts[0], parts[1]

        if method == "CONNECT":
            host, _, port_s = target.rpartition(":")
            port = int(port_s) if port_s else 443
            path = None
        elif target.startswith("http://"):
            t = target[len("http://"):]
            hostport, _, path = t.partition("/")
            path = "/" + path if path else "/"
            host, _, port_s = hostport.rpartition(":")
            port = int(port_s) if port_s else 80
        else:
            return

        upstream = connect_first(host, port)
        if upstream is None:
            conn.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
            return

        if method == "CONNECT":
            conn.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            forwarded = rest
        else:
            out_lines = [f"{method} {path} HTTP/1.1"]
            have_host = False
            for h in lines[1:]:
                if h.lower().startswith("proxy-connection"):
                    continue
                if h.lower().startswith("host:"):
                    have_host = True
                out_lines.append(h)
            if not have_host:
                out_lines.append(f"Host: {host}")
            out_lines.append("Proxy-Connection: close")
            forwarded = ("\r\n".join(out_lines) + "\r\n\r\n").encode("latin1") + rest

        upstream.sendall(forwarded)
        t1 = threading.Thread(target=pipe, args=(conn, upstream), daemon=True)
        t2 = threading.Thread(target=pipe, args=(upstream, conn), daemon=True)
        t1.start()
        t2.start()
        t1.join()
        t2.join()
    except (OSError, ValueError) as e:
        log(f"conn {addr}: {e}")
    finally:
        try:
            conn.close()
        except OSError:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen", required=True, help="host:port, mis. 172.19.1.2:8888")
    args = ap.parse_args()
    host, _, port_s = args.listen.rpartition(":")
    port = int(port_s)
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(128)
    log(f"listen {host}:{port}")
    while True:
        try:
            conn, addr = srv.accept()
        except OSError as e:
            if e.errno == errno.EINTR:
                continue
            raise
        threading.Thread(target=handle, args=(conn, addr), daemon=True).start()


if __name__ == "__main__":
    main()

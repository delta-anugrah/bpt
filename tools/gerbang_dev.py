#!/usr/bin/env python3
"""DEV ONLY: a stand-in for the cloud's nginx replication gate (spec §6.2), for the two-site end-to-end test on one
Mac (`tools/e2e_salinan.sh`). Never run it on a server: the real gate is nginx with Pertamina's CA (P4).

It listens on 127.0.0.1 only, speaks TLS with `--cert`/`--key` and requires a client certificate signed by `--ca`
(the test CA from `tools/ca_dev.sh`). It forwards only the replication endpoints, `/api/method/bpt.replikasi.sumber.`
+ one of `METODE` (GET or POST, query string kept), to `--ke` with the Host header `--host`, and like nginx it
OVERWRITES the three headers the cloud trusts: `X-BPT-Gerbang` (the secret in `--gerbang-file`), `X-BPT-Sertifikat`
(the client certificate as URL-escaped PEM, nginx's `$ssl_client_escaped_cert`) and `X-BPT-IP` (the TCP peer
address). `X-Forwarded-For` and every other `X-BPT-*` or `X-Forwarded-*`/`X-Real-IP` header the client sent are
dropped. Anything else is 404; a request body above `BODY_MAKS` (`BODY_MAKS_METODE` for `spk`) is 413.

	python3.14 tools/gerbang_dev.py --dengar 127.0.0.1:8443 --ke http://127.0.0.1:8001 --host cloud.localhost \
		--ca <dir>/ca.crt --cert <dir>/server.crt --key <dir>/server.key --gerbang-file <dir>/gerbang

Standard library only (no `bpt` import); Python 3.9+."""

import argparse
import http.client
import http.server
import ssl
import sys
import urllib.parse

# bpt.replikasi.sumber.METODE: nginx's `location =` list must match it too (P4)
METODE = ("tarik", "ringkasan", "daftar", "ambil", "alokasi", "spk")
AWALAN = "/api/method/bpt.replikasi.sumber."
BODY_MAKS = 2 * 1024 * 1024  # the Alokasi push is at most 400 kB of JSON, form-encoded
# per method, like nginx's client_max_body_size: an SPK push carries one PDF of at most 10 MB plus its rows
BODY_MAKS_METODE = {"spk": 12 * 1024 * 1024}
# never passed on from the client: the cloud trusts the X-BPT-* ones only from the gate; no cookie either (nginx
# sends `Cookie ""`: a replication call carries no session)
BUANG = (
	"x-forwarded-",
	"x-real-ip",
	"x-bpt-",
	"forwarded",
	"host",
	"connection",
	"keep-alive",
	"proxy-",
	"cookie",
)
HOP = {"connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade", "proxy-authenticate"}


def buat_handler(ke: urllib.parse.SplitResult, host: str, gerbang: str):
	class Gerbang(http.server.BaseHTTPRequestHandler):
		protocol_version = "HTTP/1.1"
		server_version = "gerbang-dev"
		sys_version = ""

		def log_message(self, fmt, *args):  # path only: the query of `ambil` is long, never a secret
			sys.stderr.write(
				f"{self.address_string()} {self.command} {self.path.split('?', 1)[0]} {args[1:2]}\n"
			)

		def _tolak(self, kode: int) -> None:
			isi = b'{"message": "gerbang-dev"}'
			self.send_response(kode)
			self.send_header("Content-Type", "application/json")
			self.send_header("Content-Length", str(len(isi)))
			self.send_header("Connection", "close")
			self.end_headers()
			self.wfile.write(isi)
			self.close_connection = True

		def _teruskan(self) -> None:
			jalur = self.path.split("?", 1)[0]
			nama = jalur[len(AWALAN) :]
			if not jalur.startswith(AWALAN) or nama not in METODE:
				return self._tolak(404)
			try:
				panjang = int(self.headers.get("Content-Length") or 0)
			except ValueError:
				return self._tolak(400)
			if self.headers.get("Transfer-Encoding") or panjang < 0:
				return self._tolak(400)  # no chunked bodies: the length must be known and capped
			if panjang > BODY_MAKS_METODE.get(nama, BODY_MAKS):
				return self._tolak(413)
			body = self.rfile.read(panjang) if panjang else None

			der = self.connection.getpeercert(binary_form=True)
			if not der:  # CERT_REQUIRED makes this unreachable; kept so a config slip fails closed
				return self._tolak(403)
			kepala = {k: v for k, v in self.headers.items() if not k.lower().startswith(BUANG)}
			kepala.update(
				{
					"Host": host,
					"X-BPT-Gerbang": gerbang,
					"X-BPT-Sertifikat": urllib.parse.quote(ssl.DER_cert_to_PEM_cert(der), safe=""),
					"X-BPT-IP": self.client_address[0],
					"Connection": "close",
				}
			)
			kelas = http.client.HTTPSConnection if ke.scheme == "https" else http.client.HTTPConnection
			hulu = kelas(ke.hostname, ke.port, timeout=120)
			try:
				hulu.request(self.command, self.path, body=body, headers=kepala)
				r = hulu.getresponse()
				isi = r.read()
				self.send_response(r.status, r.reason)
				for k, v in r.getheaders():
					if k.lower() not in HOP and k.lower() != "content-length":
						self.send_header(k, v)
				self.send_header("Content-Length", str(len(isi)))
				self.end_headers()
				self.wfile.write(isi)
			except OSError:
				self._tolak(502)
			finally:
				hulu.close()

		def do_GET(self):
			self._teruskan()

		def do_POST(self):
			self._teruskan()

	return Gerbang


def main() -> int:
	p = argparse.ArgumentParser(
		description="Dev-only mTLS replication gate (nginx stand-in). Not for servers."
	)
	p.add_argument("--dengar", default="127.0.0.1:8443", help="127.0.0.1:<port> (only 127.0.0.1 is accepted)")
	p.add_argument("--ke", default="http://127.0.0.1:8001", help="the cloud bench")
	p.add_argument("--host", required=True, help="Host header toward the cloud, e.g. cloud.localhost")
	p.add_argument("--ca", required=True)
	p.add_argument("--cert", required=True)
	p.add_argument("--key", required=True)
	p.add_argument("--gerbang-file", required=True)
	a = p.parse_args()

	alamat, _, port = a.dengar.rpartition(":")
	if alamat != "127.0.0.1" or not port.isdigit():
		p.error("--dengar must be 127.0.0.1:<port>: this gate is for one Mac only")
	ke = urllib.parse.urlsplit(a.ke)
	if ke.scheme not in ("http", "https") or not ke.hostname:
		p.error("--ke must be an http(s) URL")
	with open(a.gerbang_file) as f:
		gerbang = f.read().strip()
	if len(gerbang) < 32:
		p.error("the gate secret must be at least 32 characters")

	ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
	ctx.minimum_version = ssl.TLSVersion.TLSv1_2
	ctx.verify_mode = ssl.CERT_REQUIRED  # no client certificate from our CA, no TLS session
	ctx.load_verify_locations(a.ca)
	ctx.load_cert_chain(a.cert, a.key)

	server = http.server.ThreadingHTTPServer(("127.0.0.1", int(port)), buat_handler(ke, a.host, gerbang))
	server.socket = ctx.wrap_socket(server.socket, server_side=True)
	print(f"gerbang-dev: https://127.0.0.1:{port} -> {a.ke} (Host {a.host}); Ctrl-C to stop", flush=True)
	try:
		server.serve_forever()
	except KeyboardInterrupt:
		pass
	finally:
		server.server_close()
	return 0


if __name__ == "__main__":
	sys.exit(main())

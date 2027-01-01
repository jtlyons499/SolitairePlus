"""Certificate trust fallback, including the real HTTPS opener and archive downloads."""
from __future__ import annotations

import ast
import functools
import io
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest
import urllib.error
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import certifi
from updater import cli, config, core, download
from updater.plan import UpdateError
import test_updater as fixtures

URL = config.DEFAULT_MANIFEST_URL


def verification_failure(code):
    error = ssl.SSLCertVerificationError(1, "fixture verification failure")
    error.verify_code = code
    return urllib.error.URLError(error)


class Response(io.BytesIO):
    headers = {"Content-Length": "7"}


class TrustPolicyTests(unittest.TestCase):
    def test_real_contexts_verify_certificates_and_hostnames(self):
        for context in (download._system_context(), download.bundled_context()):
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(context.check_hostname)
        self.assertTrue(Path(certifi.where()).is_file())

    def test_spec_explicitly_collects_bundle_and_license(self):
        root = Path(__file__).resolve().parents[2]
        tree = ast.parse((root / "SolitairePlus.spec").read_text(encoding="utf-8"))
        node = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == "upd" for t in n.targets))
        data = next(k.value for k in node.keywords if k.arg == "datas")
        calls = {n.func.id for n in ast.walk(data) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Name) and n.args
                 and isinstance(n.args[0], ast.Constant) and n.args[0].value == "certifi"}
        self.assertEqual(calls, {"collect_data_files", "copy_metadata"})
        self.assertRegex((root / "requirements.txt").read_text(), r"(?m)^certifi==\d{4}\.\d+\.\d+\s*$")

    def test_native_trust_succeeds_without_retry(self):
        native = object()
        with mock.patch.object(download, "_system_context", return_value=native), \
                mock.patch.object(download, "_open_https", return_value=Response(b"payload")) as opening, \
                mock.patch.object(download, "bundled_context") as fallback:
            self.assertEqual(download.fetch_bytes(URL), b"payload")
            opening.assert_called_once_with(URL, native)
            fallback.assert_not_called()

    def test_expired_chain_retry_uses_separate_verified_context(self):
        native, alternate = object(), object()
        with mock.patch.object(download, "_system_context", return_value=native), \
                mock.patch.object(download, "bundled_context", return_value=alternate), \
                mock.patch.object(download, "_open_https",
                                  side_effect=[verification_failure(10), Response(b"payload")]) as opening:
            self.assertEqual(download.fetch_bytes(URL), b"payload")
            self.assertEqual(opening.call_args_list, [mock.call(URL, native), mock.call(URL, alternate)])

    def test_both_stores_reject_the_certificate_even_for_optional_signature(self):
        with mock.patch.object(download, "_open_https",
                               side_effect=[verification_failure(10), verification_failure(20)]) as opening:
            with self.assertRaisesRegex(UpdateError, "HTTPS certificate"):
                download.fetch_bytes(URL, missing_ok=True)
            self.assertEqual(opening.call_count, 2)

    def test_explicit_distrust_revocation_and_hostname_mismatch_never_retry(self):
        for code in (9, 23, 27, 28, 62):
            with self.subTest(code=code), \
                    mock.patch.object(download, "_open_https", side_effect=verification_failure(code)), \
                    mock.patch.object(download, "bundled_context") as fallback:
                with self.assertRaisesRegex(UpdateError, "HTTPS certificate"):
                    download.fetch_bytes(URL)
                fallback.assert_not_called()

    def test_protocol_error_and_network_error_never_retry(self):
        for reason in (TimeoutError("timed out"), ssl.SSLError("protocol error")):
            with self.subTest(reason=reason), \
                    mock.patch.object(download, "_open_https", side_effect=urllib.error.URLError(reason)), \
                    mock.patch.object(download, "bundled_context") as fallback:
                with self.assertRaisesRegex(UpdateError, "Could not reach"):
                    download.fetch_bytes(URL)
                fallback.assert_not_called()

    def test_optional_signature_404_and_other_http_errors(self):
        for code in (404, 503):
            error = urllib.error.HTTPError(URL, code, "fixture HTTP error", {}, None)
            with self.subTest(code=code), \
                    mock.patch.object(download, "_open_https", side_effect=error), \
                    mock.patch.object(download, "bundled_context") as fallback:
                if code == 404:
                    self.assertIsNone(download.fetch_bytes(URL, missing_ok=True))
                    with self.assertRaisesRegex(UpdateError, "No update information"):
                        download.fetch_bytes(URL)
                else:
                    with self.assertRaisesRegex(UpdateError, "503"):
                        download.fetch_bytes(URL, missing_ok=True)
                fallback.assert_not_called()

    def test_missing_bundle_is_not_a_connection_error_and_selftest_fails(self):
        with mock.patch.object(certifi, "where", return_value="nonexistent-ca-bundle.pem"):
            with self.assertRaisesRegex(UpdateError, "certificate bundle"):
                download.bundled_context()
            with self.assertRaisesRegex(UpdateError, "certificate bundle"):
                cli.main(["--selftest"])

    def test_selftest_runs_the_real_bundle_loader(self):
        with mock.patch.object(download, "bundled_context", wraps=download.bundled_context) as loader:
            self.assertEqual(cli.main(["--selftest"]), 0)
            loader.assert_called_once()

    def test_https_redirect_cannot_downgrade(self):
        req = download._request(URL)
        handler = download._HTTPSRedirects()
        with self.assertRaisesRegex(UpdateError, "insecure address"):
            handler.redirect_request(req, None, 302, "found", {}, "http://example.invalid/file")
        redirected = handler.redirect_request(req, None, 302, "found", {}, "https://example.invalid/file")
        self.assertEqual(redirected.full_url, "https://example.invalid/file")

    def test_failed_archive_tls_leaves_existing_destination_untouched(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "update.zip"
            dest.write_bytes(b"previous archive")
            with mock.patch.object(download, "_open_https",
                                   side_effect=[verification_failure(10), verification_failure(20)]):
                with self.assertRaisesRegex(UpdateError, "HTTPS certificate"):
                    download.fetch_file(URL, dest)
            self.assertEqual(dest.read_bytes(), b"previous archive")
            self.assertFalse(dest.with_suffix(".zip.part").exists())

    def test_partial_download_is_not_retried_and_is_cleaned(self):
        class BrokenStream(Response):
            def read(self, *args):
                raise OSError("broken stream")
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "update.zip"
            with mock.patch.object(download, "_open_https", return_value=BrokenStream(b"")) as opening, \
                    mock.patch.object(download, "bundled_context") as fallback:
                with self.assertRaisesRegex(UpdateError, "interrupted"):
                    download.fetch_file(URL, dest)
                opening.assert_called_once()
                fallback.assert_not_called()
            self.assertFalse(dest.exists())
            self.assertFalse(dest.with_suffix(".zip.part").exists())

    def test_manifest_limit_still_enforced(self):
        with mock.patch.object(download, "_open_https", return_value=Response(b"payload")):
            with self.assertRaisesRegex(UpdateError, "unexpectedly large"):
                download.fetch_bytes(URL, limit=3)


class HTTPSFlowTests(fixtures.UpdaterTestCase):
    """Actual manifests, signature bytes, delta/full ZIP staging and hashes.
    Only HTTPS handshakes and Windows publisher signing are simulated here;
    existing Windows signature tests run separately.
    """
    def setUp(self):
        super().setUp()
        self.url = "https://example.invalid/manifest.json"
        self.native = object()
        self.alternate = object()
        self.requests = []
        (self.release / config.SIGNATURE_NAME).write_bytes(b"fixture signature")

    def _respond(self, url, context):
        self.requests.append((url, context))
        if context is self.native:
            raise verification_failure(10)
        self.assertIs(context, self.alternate)
        file = self.release / url.rsplit("/", 1)[1]
        if not file.is_file():
            raise urllib.error.HTTPError(url, 404, "not found", {}, None)
        response = Response(file.read_bytes())
        response.headers = {"Content-Length": str(file.stat().st_size)}
        return response

    def _run(self, callback):
        with mock.patch.object(download, "_system_context", return_value=self.native), \
                mock.patch.object(download, "bundled_context", return_value=self.alternate), \
                mock.patch.object(download, "_open_https", side_effect=self._respond):
            return callback()

    def test_check_reads_manifest_and_signature_using_verified_retry(self):
        release = self._run(lambda: core.fetch_release(self.url))
        self.assertEqual(release.signature_bytes, b"fixture signature")
        result = self._run(lambda: core.check(self.install, self.url))
        self.assertEqual(result["status"], "update_available")
        self.assertEqual(result["latest"], "0.0.8")
        self.assertEqual(len(self.requests), 8)

    def test_delta_download_still_applies_and_verifies(self):
        (self.release / "Solitaire-Windows.zip").unlink()
        self.assertEqual(self._run(lambda: self.update(fixtures.FakeUI())), 0)
        self.assertEqual(self.installed(), fixtures.V2)
        self.assertTrue(any("delta" in url for url, context in self.requests))

    def test_full_download_still_repairs_and_verifies(self):
        (self.install / "SolitairePlus.exe").write_bytes(b"corrupt")
        self.assertEqual(self._run(lambda: self.update(fixtures.FakeUI())), 0)
        self.assertEqual(self.installed(), fixtures.V2)
        self.assertTrue(any(url.endswith("Solitaire-Windows.zip") for url, context in self.requests))

    def test_tampered_archive_rejected_despite_successful_tls(self):
        import zipfile
        import json
        manifest = json.loads((self.release / "manifest.json").read_text())
        with zipfile.ZipFile(self.release / manifest["delta"]["asset"], "w") as archive:
            for relpath in manifest["delta"]["paths"]:
                archive.writestr(relpath, b"wrong bytes")
        (self.release / "Solitaire-Windows.zip").unlink()
        ui = fixtures.FakeUI()
        self.assertEqual(self._run(lambda: self.update(ui)), 1)
        self.assertEqual(self.installed(), fixtures.V1)

    def test_publisher_verification_is_still_required_after_tls(self):
        ui = fixtures.FakeUI(accept_unverified=False)
        self.assertEqual(self._run(lambda: self.update(ui, fixtures.UNVERIFIED)), 2)
        self.assertEqual(ui.warnings_shown, 1)
        self.assertEqual(self.installed(), fixtures.V1)


@unittest.skipUnless(shutil.which("openssl"), "OpenSSL command-line tool unavailable")
class LocalTLSHandshakeTests(unittest.TestCase):
    """Real loopback HTTPS with a disposable CA; no external network or trust-store writes."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.folder = Path(cls.tmp.name)
        def openssl(*args):
            subprocess.run(["openssl", *args], cwd=cls.folder, check=True, timeout=30,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
                "-subj", "/CN=Solitaire test CA", "-keyout", "ca.key", "-out", "ca.pem",
                "-addext", "basicConstraints=critical,CA:TRUE",
                "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        openssl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=localhost",
                "-keyout", "server.key", "-out", "server.csr")
        (cls.folder / "server.ext").write_text(
            "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n"
            "extendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost\n"
            "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n")
        openssl("x509", "-req", "-in", "server.csr", "-CA", "ca.pem", "-CAkey", "ca.key",
                "-set_serial", "1", "-days", "2", "-out", "server.pem", "-extfile", "server.ext")
        cls.public = cls.folder / "public"
        cls.public.mkdir()
        (cls.public / "message").write_bytes(b"verified TLS")
        class Handler(SimpleHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                if self.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", "/message")
                    self.end_headers()
                elif self.path == "/downgrade":
                    self.send_response(302)
                    self.send_header("Location", "http://localhost:1/no")
                    self.end_headers()
                else:
                    super().do_GET()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=cls.public))
        cls.addClassCleanup(cls.server.server_close)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cls.folder / "server.pem", cls.folder / "server.key")
        cls.server.socket = context.wrap_socket(cls.server.socket, server_side=True)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.addClassCleanup(cls.thread.join, 3)
        cls.addClassCleanup(cls.server.shutdown)
        cls.base = f"https://localhost:{cls.server.server_port}"
        # Bypass any proxy for loopback only, wholly inside this test process.
        cls.proxy_patch = mock.patch("urllib.request.getproxies", return_value={})
        cls.proxy_patch.start()
        cls.addClassCleanup(cls.proxy_patch.stop)

    def trusted(self):
        return ssl.create_default_context(cafile=str(self.folder / "ca.pem"))

    def untrusted(self):
        return ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

    def test_real_verified_native_and_relative_redirect(self):
        with mock.patch.object(download, "_system_context", side_effect=self.trusted), \
                mock.patch.object(download, "bundled_context") as fallback:
            self.assertEqual(download.fetch_bytes(self.base + "/redirect"), b"verified TLS")
            fallback.assert_not_called()

    def test_real_untrusted_native_then_alternate_trust(self):
        with mock.patch.object(download, "_system_context", side_effect=self.untrusted), \
                mock.patch.object(download, "bundled_context", side_effect=self.trusted) as fallback:
            self.assertEqual(download.fetch_bytes(self.base + "/redirect"), b"verified TLS")
            fallback.assert_called_once()

    def test_real_hostname_mismatch_rejected(self):
        with mock.patch.object(download, "_system_context", side_effect=self.trusted), \
                mock.patch.object(download, "bundled_context") as fallback:
            with self.assertRaisesRegex(UpdateError, "HTTPS certificate"):
                download.fetch_bytes(self.base.replace("localhost", "127.0.0.1") + "/message")
            fallback.assert_not_called()

    def test_real_https_to_http_redirect_rejected(self):
        with mock.patch.object(download, "_system_context", side_effect=self.trusted):
            with self.assertRaisesRegex(UpdateError, "insecure address"):
                download.fetch_bytes(self.base + "/downgrade")

    def _real_archive(self, full):
        fixture = fixtures.UpdaterTestCase()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        name = "full" if full else "delta"
        release = self.public / name
        shutil.copytree(fixture.release, release)
        (release / config.SIGNATURE_NAME).write_bytes(b"fixture signature")
        fixture.url = self.base + "/" + name + "/manifest.json"
        if full:
            (fixture.install / "SolitairePlus.exe").write_bytes(b"damaged")
        else:
            (release / "Solitaire-Windows.zip").unlink()
        with mock.patch.object(download, "_system_context", side_effect=self.untrusted), \
                mock.patch.object(download, "bundled_context", side_effect=self.trusted) as fallback:
            self.assertEqual(fixture.update(fixtures.FakeUI()), 0)
            self.assertGreaterEqual(fallback.call_count, 3)  # manifest, signature, archive
        self.assertEqual(fixture.installed(), fixtures.V2)

    def test_real_tls_delta_transfer(self):
        self._real_archive(False)

    def test_real_tls_full_transfer(self):
        self._real_archive(True)

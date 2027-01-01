"""Verified HTTPS downloads; file:// URLs are supported for offline fixtures."""
from __future__ import annotations

import logging
import ssl
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import certifi

from . import config
from .plan import UpdateError


log = logging.getLogger("updater")

# OpenSSL verification codes for missing issuers / an expired chain.
# Do not retry hostname mismatches, revocation, explicit distrust, or other
# certificate/protocol errors. Both contexts require a verified hostname and
# chain; the fallback is a separate CA store, never an unverified connection.
_CHAIN_RETRY_CODES = frozenset({2, 10, 20, 21})
_TLS_MESSAGE = ("The update server's HTTPS certificate could not be verified. "
                "Check your system date, trusted certificates, or network proxy. "
                "No update was installed.")
_CA_MESSAGE = ("The updater could not load its HTTPS certificate bundle. "
               "Please download the latest official installer.")


def _system_context() -> ssl.SSLContext:
    return ssl.create_default_context()


def bundled_context() -> ssl.SSLContext:
    """Load only the packaged public CA bundle, not the system CA store."""
    try:
        context = ssl.create_default_context(cafile=certifi.where())
    except (OSError, ValueError) as error:
        log.error("Cannot load bundled CA store (%s)", type(error).__name__)
        raise UpdateError(_CA_MESSAGE) from None
    if not context.get_ca_certs():
        log.error("Bundled CA store contains no CA certificates")
        raise UpdateError(_CA_MESSAGE)
    return context


def _certificate_error(error):
    reason = error.reason if isinstance(error, urllib.error.URLError) else error
    return reason if isinstance(reason, ssl.SSLCertVerificationError) else None


class _HTTPSRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme.lower() != "https":
            log.warning("Refused non-HTTPS redirect during update download")
            raise UpdateError("The update server redirected to an insecure address. Nothing was changed.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _request(url):
    return urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT})


def _open_https(url, context):
    # A dedicated opener keeps certificate handling local to the updater and
    # applies the same verified context to HTTPS redirects (including CDN URLs).
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=context), _HTTPSRedirects())
    return opener.open(_request(url), timeout=config.DOWNLOAD_TIMEOUT)


def _open(url: str):
    if urllib.parse.urlsplit(url).scheme.lower() != "https":
        # Preserve existing explicitly supplied offline/development URLs.
        return urllib.request.urlopen(_request(url), timeout=config.DOWNLOAD_TIMEOUT)
    try:
        context = _system_context()
    except (OSError, ValueError) as error:
        log.error("Cannot load system CA store (%s)", type(error).__name__)
        raise UpdateError("The updater could not load your system HTTPS certificates.") from None
    try:
        return _open_https(url, context)
    except (urllib.error.URLError, OSError) as error:
        failure = _certificate_error(error)
        if failure is None:
            raise
        code = getattr(failure, "verify_code", None)
        log.warning("System HTTPS certificate verification failed (code %s: %s)", code,
                    getattr(failure, "verify_message", "certificate verification failed"))
        if code not in _CHAIN_RETRY_CODES:
            raise UpdateError(_TLS_MESSAGE) from None

    # Retry the original URL once; this also covers certificate failures at an
    # HTTPS redirect destination. Other failures (HTTP, timeouts, interrupted
    # transfers) are handled normally and never trigger a CA retry.
    try:
        response = _open_https(url, bundled_context())
    except (urllib.error.URLError, OSError) as error:
        failure = _certificate_error(error)
        if failure is None:
            raise
        log.warning("Bundled HTTPS certificate verification failed (code %s: %s)",
                    getattr(failure, "verify_code", None),
                    getattr(failure, "verify_message", "certificate verification failed"))
        raise UpdateError(_TLS_MESSAGE) from None
    log.info("HTTPS certificate verified using bundled CA store")
    return response


def fetch_bytes(url: str, limit: int = config.MAX_MANIFEST_BYTES, missing_ok: bool = False) -> bytes | None:
    try:
        with _open(url) as response:
            data = response.read(limit + 1)
    except urllib.error.HTTPError as error:
        if missing_ok and error.code == 404:
            return None
        if error.code == 404:
            raise UpdateError("No update information was found online yet. Try again later.") from None
        raise UpdateError(f"The update server answered {error.code}. Try again later.") from None
    except (urllib.error.URLError, OSError) as error:
        if missing_ok and isinstance(getattr(error, "reason", None), FileNotFoundError):
            return None
        if missing_ok and isinstance(error, FileNotFoundError):
            return None
        if _certificate_error(error) is not None:
            raise UpdateError(_TLS_MESSAGE) from None
        raise UpdateError("Could not reach the update server. Check your internet connection.") from None
    if len(data) > limit:
        raise UpdateError("The update information is unexpectedly large. Nothing was changed.")
    return data


def fetch_file(url: str, destination: Path, progress=None) -> Path:
    """Download to destination (via a .part file). progress(done_bytes, total_bytes_or_0)."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".part")
    try:
        with _open(url) as response, partial.open("wb") as out:
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            while True:
                block = response.read(1 << 16)
                if not block:
                    break
                out.write(block)
                done += len(block)
                if progress:
                    progress(done, total)
        partial.replace(destination)
    except urllib.error.HTTPError as error:
        raise UpdateError(f"Download failed (server answered {error.code}). Try again later.") from None
    except (urllib.error.URLError, OSError) as error:
        if _certificate_error(error) is not None:
            raise UpdateError(_TLS_MESSAGE) from None
        raise UpdateError("The download was interrupted. Check your internet connection and try again.") from None
    finally:
        if partial.exists():
            try:
                partial.unlink()
            except OSError:
                pass
    return destination

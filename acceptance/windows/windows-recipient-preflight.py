#!/usr/bin/env python3
"""Public-only readiness for a future owner-authorized Windows CUDA pilot.

Never reads a private key, decrypts, runs a candidate, starts CI, or sends data.
Check the public recipient BEFORE dispatch and before the owner receives a package.
An exact expected fingerprint and a conservative validity window are mandatory.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

PEM = re.compile(br"-----BEGIN CERTIFICATE-----\r?\n[A-Za-z0-9+/=\r\n]+-----END CERTIFICATE-----\r?\n?")
HEX64 = re.compile(r"[0-9a-f]{64}")
MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
MIN_WINDOW = 2 * 3600
MAX_WINDOW = 7 * 24 * 3600


def require(ok, message):
    if not ok:
        raise ValueError(message)


def date_value(raw):
    m = re.fullmatch(r"([A-Z][a-z]{2}) +([0-9]{1,2}) ([0-9]{2}):([0-9]{2}):([0-9]{2}) ([0-9]{4}) GMT", raw)
    require(m is not None and m[1] in MONTHS, "Unexpected public certificate date format")
    return datetime(int(m[6]), MONTHS[m[1]], int(m[2]), int(m[3]), int(m[4]), int(m[5]), tzinfo=timezone.utc)


def verify_validity(dates, now, minimum_seconds):
    require(type(minimum_seconds) is int and MIN_WINDOW <= minimum_seconds <= MAX_WINDOW,
            "Choose a readiness window between two hours and seven days")
    require(now.tzinfo is not None and now.utcoffset() is not None, "UTC-aware clock required")
    fields = dates.splitlines()
    require(len(fields) == 2 and fields[0].startswith("notBefore=") and fields[1].startswith("notAfter="),
            "Unexpected public certificate validity output")
    start, end = (date_value(x.split("=", 1)[1]) for x in fields)
    require(start <= now, "Public recipient is not yet valid")
    require(end > now + timedelta(seconds=minimum_seconds), "Public recipient expired or insufficient time remains")
    return start, end


def readiness(openssl, certificate, fingerprint, minimum_seconds, now=None):
    require(HEX64.fullmatch(fingerprint) is not None, "Exact independently supplied public certificate SHA-256 required")
    require(certificate.is_file() and not certificate.is_symlink() and 0 < certificate.stat().st_size <= 16 * 1024,
            "Supply exactly one public certificate file")
    raw = certificate.read_bytes()
    require(PEM.fullmatch(raw) is not None, "Supply exactly one public PEM certificate, never key material")
    require(openssl.is_file() and not openssl.is_symlink(), "Use an explicit installed OpenSSL executable")
    tool = str(openssl.resolve(strict=True))
    # Pass only the public certificate via stdin, not a private-key path or shell.
    def x509(*args):
        return subprocess.check_output([tool, "x509", *args], input=raw, stderr=subprocess.DEVNULL, timeout=30)
    der = x509("-outform", "DER")
    require(hashlib.sha256(der).hexdigest() == fingerprint, "Public recipient fingerprint mismatch")
    details = x509("-noout", "-text").decode("ascii", "strict")
    key = re.search(r"Public-Key: \((\d+) bit\)", details)
    require("Public Key Algorithm: rsaEncryption" in details and key is not None and int(key[1]) >= 3072,
            "Public recipient must be RSA 3072-bit or stronger")
    if now is None:
        now = datetime.now(timezone.utc)
    start, end = verify_validity(x509("-noout", "-startdate", "-enddate").decode("ascii", "strict"), now, minimum_seconds)
    return {"result": "public-recipient-ready", "recipient_certificate_sha256": fingerprint,
            "not_before_utc": start.isoformat(), "not_after_utc": end.isoformat(),
            "checked_utc": now.astimezone(timezone.utc).isoformat(), "minimum_remaining_seconds": minimum_seconds,
            "scope": "public certificate only; no private key, decrypt, package transfer, GPU or launch proof"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--openssl", type=Path, required=True)
    p.add_argument("--public-certificate", type=Path, required=True)
    p.add_argument("--recipient-sha256", required=True)
    p.add_argument("--minimum-remaining-seconds", type=int, default=6 * 3600)
    a = p.parse_args()
    try:
        result = readiness(a.openssl, a.public_certificate, a.recipient_sha256, a.minimum_remaining_seconds)
    except (ValueError, OSError, subprocess.SubprocessError, UnicodeError) as exc:
        # Do not include subprocess args, text output, or caller file paths.
        if type(exc) is ValueError and not isinstance(exc, UnicodeError):
            raise SystemExit(str(exc)) from None
        raise SystemExit("Public recipient verification failed; no key or candidate was used") from None
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Verify the immutable upstream Node input and isolated CUDA Cargo manifest."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
CARGO_CUDA = b'cuda = ["inference", "llama-cpp-2/cuda"]\n'
SHARED = {"THIRD-PARTY-NOTICES.txt", "WINDOWS-THIRD-PARTY-NOTICES.txt",
          "scripts/verify-uploaded-candidate.py", "scripts/verify-release-candidate.py",
          "scripts/test-runtime-resilience.py", "scripts/verify-continuity-journal.py",
          "scripts/verify-cpu-abi.py"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    require(path.is_file() and not path.is_symlink(), "missing or linked pinned input")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_pin(root=ROOT):
    path = root / "node-pin.json"
    require(path.is_file() and not path.is_symlink() and path.stat().st_size < 16384, "invalid pin file")
    pin = json.loads(path.read_bytes())
    require(set(pin) == {"schema", "repository", "commit", "tree", "cargo_toml_sha256",
                          "cargo_lock_sha256", "shared_inputs"} and pin["schema"] == 1 and
            pin["repository"] == "burncloud/node", "invalid upstream repository or schema")
    require(all(isinstance(pin[k], str) and re.fullmatch(r"[0-9a-f]{40}", pin[k])
                for k in ("commit", "tree")), "invalid exact commit/tree")
    require(set(pin["shared_inputs"]) == SHARED and
            all(isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x)
                for x in [pin["cargo_toml_sha256"], pin["cargo_lock_sha256"],
                          *pin["shared_inputs"].values()]), "invalid pinned input checksums")
    return pin


def transformed_manifest(raw):
    marker = b'path = "src/main.rs"'
    require(raw.count(marker) == 1 and raw.count(b"\n[features]\n") == 1, "unexpected Node manifest layout")
    raw = raw.replace(marker, b'path = "node-source/src/main.rs"')
    # Historical Node pins contain CUDA; after extraction the standalone
    # CUDA manifest supplies that same explicit feature itself.
    if CARGO_CUDA not in raw:
        require(not re.search(rb"(?m)^cuda\s*=", raw), "unexpected CUDA feature declaration")
        raw = raw.replace(b"\n[features]\n", b"\n[features]\n" + CARGO_CUDA)
    require(raw.count(CARGO_CUDA) == 1, "CUDA feature is missing or duplicated")
    return raw


def verify(root=ROOT):
    pin = load_pin(root)
    source = root / "node-source"
    require(source.is_dir() and not source.is_symlink(), "upstream checkout missing")
    def git(*args):
        return subprocess.check_output(["git", "-C", str(source), *args], text=True, timeout=30).strip()
    require(git("rev-parse", "HEAD") == pin["commit"] and git("rev-parse", "HEAD^{tree}") == pin["tree"],
            "upstream exact commit/tree differs")
    require(not git("status", "--porcelain", "--untracked-files=normal"), "upstream checkout is dirty")
    require(sha(source/"Cargo.toml") == pin["cargo_toml_sha256"] and
            sha(source/"Cargo.lock") == pin["cargo_lock_sha256"], "Node Cargo inputs differ")
    require((root/"Cargo.toml").read_bytes() == transformed_manifest((source/"Cargo.toml").read_bytes()),
            "standalone CUDA manifest diverges from pinned Node with only bin path and CUDA feature overlay")
    require(sha(root/"Cargo.lock") == pin["cargo_lock_sha256"], "standalone lock diverges")
    for path, expected in pin["shared_inputs"].items():
        require(sha(source/path) == expected, "pinned Node input differs: "+path)
        if path.startswith("scripts/"):
            require(sha(root/path) == expected, "pinned shared helper differs: "+path)
    return {"node_source_repository": pin["repository"], "node_source_sha": pin["commit"],
            "node_source_tree": pin["tree"], "node_cargo_lock_sha256": pin["cargo_lock_sha256"],
            "cuda_cargo_manifest_sha256": sha(root/"Cargo.toml")}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--print-ref", action="store_true")
    a = p.parse_args()
    print(load_pin()["commit"] if a.print_ref else json.dumps(verify(), sort_keys=True))

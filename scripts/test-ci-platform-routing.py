"""Conservative path-filter contract: explicit platform exclusions only."""
import fnmatch
from pathlib import Path
import re
import unittest

ROOT=Path(__file__).resolve().parent.parent
WORK=ROOT/".github/workflows"
NAMES=("cuda-compile.yml","native-windows-cuda.yml","linux-sm86-experimental.yml")

def paths(name):
    # The maintained workflows use literal quoted path entries. Read both event
    # blocks before jobs; fail if a path list silently differs across events.
    data=(WORK/name).read_text().split("\njobs:",1)[0]
    lists=re.findall(r"(?m)^    paths:\n((?:      - '[^'\n]+'\n)+)",data)
    assert len(lists)==2
    entries=[re.findall(r"(?m)^      - '([^']+)'$",block) for block in lists]
    assert entries[0]==entries[1],name
    return entries[0]

def matches(patterns, path):
    accepted=False
    for pattern in patterns:
        neg=pattern.startswith("!")
        if fnmatch.fnmatchcase(path,pattern[1:] if neg else pattern):
            accepted=not neg
    return accepted

def route(path):
    return tuple(matches(paths(name),path) for name in NAMES)

def controls(path):
    return matches(paths("windows-gpu-acceptance-controls.yml"),path)

class Routing(unittest.TestCase):
    def test_shared_source_and_unknown_script_fail_conservatively_closed(self):
        for path in ("Cargo.toml","Cargo.lock","node-pin.json","scripts/verify-node-input.py",
                     "scripts/verify-uploaded-candidate.py","scripts/test-runtime-resilience.py"):
            self.assertEqual(route(path),(True,True,True),path)
        for path in ("scripts/private-cuda-test-artifact.py","scripts/private-cuda-parts.py",
                     "scripts/verify-private-cuda-upload.py","scripts/future-unknown-script.py"):
            self.assertEqual(route(path)[:2],(True,True),path)
    def test_linux_only_and_experimental_specific(self):
        for path in ("scripts/cuda-compile-preflight.sh","scripts/fetch-cuda-redist.py","scripts/cuda-linux-profile.sh"):
            self.assertEqual(route(path),(True,False,True),path)
        for path in ("scripts/test-gpu-acceptance.py","scripts/test-gpu-acceptance-parser.py",
                     "scripts/test-private-cuda-test-artifact.py","scripts/isolated-gpu-test-config.sh",
                     "scripts/run-isolated-gpu-source-test.sh","scripts/test-isolated-gpu-test-config.sh",
                     "ci/private-cuda-request.json","ci/private-cuda-recipient.pem",".github/workflows/cuda-compile.yml"):
            self.assertEqual(route(path),(True,False,False),path)
        self.assertEqual(route(".github/workflows/linux-sm86-experimental.yml"),(False,False,True))
    def test_windows_only(self):
        for path in ("scripts/cuda-compile-preflight-windows.ps1","scripts/windows-native-build-tools.ps1",
                     "scripts/windows-gpu-telemetry.ps1","scripts/private-windows-cuda-test-artifact.py",
                     "scripts/receive-private-windows-cuda-test.py",".github/workflows/native-windows-cuda.yml"):
            self.assertEqual(route(path),(False,True,False),path)
    def test_windows_runtime_acceptance_controls_do_not_recompile(self):
        for path in ("acceptance/windows/test-native-windows-gpu-pilot.py",
                     "acceptance/windows/windows-gpu-evidence.py",
                     "acceptance/windows/windows-gpu-identity.py",
                     "acceptance/windows/test-windows-gpu-evidence.py",
                     "acceptance/windows/test-windows-gpu-identity.py",
                     "acceptance/windows/test-native-windows-gpu-pilot-controls.py",
                     ".github/workflows/windows-gpu-acceptance-controls.yml"):
            self.assertEqual(route(path),(False,False,False),path)
            self.assertTrue(controls(path),path)
        for path in ("scripts/test-runtime-resilience.py","scripts/test-gpu-acceptance.py",
                     "scripts/windows-gpu-telemetry.ps1","scripts/test-windows-gpu-telemetry.ps1"):
            self.assertTrue(controls(path),path)
        self.assertFalse(controls("docs/readme.md"))
        self.assertFalse(controls("Cargo.toml"))
    def test_unknown_exclude_never_present(self):
        for name in NAMES:
            for pattern in paths(name):
                if pattern.startswith("!"):
                    self.assertNotRegex(pattern,r"[*?\[]")
        self.assertEqual(route("docs/readme.md"),(False,False,False))

if __name__=="__main__":unittest.main(verbosity=2)

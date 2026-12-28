# Native Windows CUDA pilot gate

BurnCloud Node's Windows GGUF path is native x86-64 Windows. WSL, Docker,
and virtualization are not prerequisites. Any future optional container isolation
would need a separate Rust virtual-machine design and its own acceptance;
it is not part of the GGUF inference path.

## What this compile-only preflight verifies

* Explicit Windows Server 2022 GitHub-hosted CPU runner, pinned Rust 1.92.0,
  native VS 2022 x64 v143 compiler tools and Ninja; no NVIDIA driver installation.
  Windows Server 2025's floating label has moved to VS 2026; CUDA 13.0.2's
  verified host header rejects MSVC 19.50 or newer. Check the compatible
  installed VS version before downloading the SDK; never bypass the check.
* Pinned NVIDIA 13.0.2 official Windows SDK ZIP manifest, exact digest and size,
  safe case-insensitive ZIP extraction, isolated build-only toolkit, licenses
  kept locally. No executable or NVIDIA DLL distribution.
* Real `cargo rustc --locked --release --features cuda --bin burncloud` plus
  final-executable MSVC linker MAP, native SM86 cubins (RTX 3060), actual
  CMake configuration, PE dependencies and executable SHA-256. The official
  CUDA 13.0.2 Windows `cuda.lib` and `cudart.lib` have statically linked
  loader objects; therefore verify pinned library digests, the actual loader
  object/symbol entries in the final MAP, hybrid driver/runtime markers in
  the actual PE, and direct cuBLAS / transitive cuBLASLt imports. Absence of
  a direct `nvcuda.dll` or `cudart64_13.dll` import is not itself a failure,
  nor does static evidence prove that a driver actually loaded.
* This job does **not** run GPU inference and does **not** assert that the
  software is installable, stable or ready to release on a customer's PC.

## Physical GPU pilot remains a separate gate

Use a clean isolated Windows test directory and a verified CPU control and CUDA
EXE, exact GGUF weight hashes, licensed runtime DLLs and the already installed
NVIDIA driver. Do not modify the Windows business host, global PATH, driver,
or reboot it. Test initialization, positive text and embedding inference,
strict no-fallback GPU request, model unload and recovery. Record backend offload
from the actual process and PID-correlated Windows GPU Engine and dedicated/shared
GPU memory during load, inference and unload. Device-wide memory alone is not
proof of process offload; under WDDM nvidia-smi may report process memory as N/A.
The read-only `scripts/windows-gpu-telemetry.ps1` sampler requires the candidate
EXE path, target PID and start time; it filters the WDDM classes to that PID,
rechecks identity after sampling, and distinguishes missing rows from zero.
Its offline tests mock CIM and process identity only. The physical RTX 3060
host exposes the GPUEngine and GPUProcessMemory CIM classes and required
UtilizationPercentage, RunningTime, DedicatedUsage and SharedUsage fields.
Adapter identity, actual workload samples and exact candidate acceptance remain
separate. No claim of physical GPU acceptance should be made without those
actual results.

References: [NVIDIA CUDA 13.0.2 Windows installation](https://docs.nvidia.com/cuda/archive/13.0.2/cuda-installation-guide-microsoft-windows/index.html),
[GitHub Windows Server 2022 runner inventory](https://github.com/actions/runner-images/blob/main/images/windows/Windows2022-Readme.md),
[NVIDIA nvidia-smi](https://docs.nvidia.com/deploy/nvidia-smi/index.html),
[Microsoft developer PowerShell](https://learn.microsoft.com/en-us/visualstudio/ide/reference/command-prompt-powershell).

## Offline acceptance controls

The native GPU acceptance harness and its mocked controls live in
`acceptance/windows/`, separate from the CUDA compiler workflows. Changes
there run the lightweight Linux and native Windows acceptance-controls workflow
without a CUDA rebuild. The workflow verifies only synthetic controls and mocked
WDDM observations; it neither runs the candidate nor proves GPU inference.

On an explicitly authorized isolated native Windows test device, the physical
pilot requires an independently provenance-verified executable, pinned runtime
DLLs already available under their license terms, and the exact local GGUF
fixtures. The harness validates the candidate hashes, selected physical NVIDIA
UUID and SM86 compute capability, and compares CPU controls with GPU arms for
both text and embedding inference. Run it using the documented CLI options
(`--help`); supply local paths and verified SHA-256/source values rather than
putting private key material or credentials into a command or report. No WSL,
driver installation, external downloads, or global environment changes. A fresh
report is required and a failed/inconclusive observation does not count as a
pass. Dedicated memory and compute observations must be strictly newer than
the pre-load baseline and attributable to the same selected process and adapter.

### Public recipient readiness before building an encrypted pilot

An encrypted artifact can arrive intact and still be unusable when its recipient
certificate has expired. To prevent wasting a native build or transfer, the test
owner can run the public-only readiness helper **before** authorizing an exact
one-off compile and again before using the resulting package. Provide an explicit
installed OpenSSL executable, one public PEM certificate (never a key), and the
independently confirmed SHA-256 fingerprint of the certificate's DER bytes:

```powershell
python acceptance/windows/windows-recipient-preflight.py --openssl "C:\Path\To\openssl.exe" --public-certificate "C:\Test\recipient-public.pem" --recipient-sha256 "REPLACE_WITH_EXACT_64_HEX_SHA256" --minimum-remaining-seconds 21600
```

The default six-hour window is a conservative preparation/transfer budget. It
can be set between two hours and seven days, based on the planned test window.
An expired or not-yet-valid certificate, short remaining lifetime, malformed
public PEM, mismatched fingerprint or weak RSA key fails closed. The helper
outputs only public fingerprint, validity dates and readiness scope; it does not
read or export a private key, decrypt an artifact, run GPU inference, start CI,
change the machine, or upload any bytes. A ready public certificate does not
prove access to the corresponding private key, correct ownership, successful
transport, or GPU acceptance. The owner must retain key control and separately
follow the documented authorized local receive/pilot workflow. Do not reuse
expired material or bypass the requirement for an independently confirmed
recipient.

# BurnCloud Node CUDA backend build
This repository owns NVIDIA CUDA-only build, link, verification and authorized test-transport code. Ordinary changes in burncloud/node do not trigger any workflow here. It builds a native GGUF CUDA candidate from an explicitly pinned immutable Node source tree; it is not another copy of the Node product and not a public binary distribution.

## Build boundary
- The standalone Rust Cargo manifest owns the CUDA feature. `node-pin.json` pins the upstream Node commit, tree, Cargo manifest and lock, and the exact shared acceptance/notice files. The only manifest changes are the executable path into the pinned checkout and insertion of the CUDA feature if removed upstream. No floating branch, no unpinned Node source.
- Both Linux Ada/Blackwell (SM89/100/103) and native Windows RTX 3060 (SM86) compile/link workflows run only on changes to this repository's build inputs or explicit manual dispatch. No WSL, no driver install, no GPU candidate execution on CI.
- Each backend build records the builder SHA/tree/run and the upstream Node source SHA/tree separately. A release requires an explicit pin update and independent actual GPU acceptance; compile/link evidence alone is not GPU runtime proof.
- No previous recipient certificate or request marker, keys, models, toolkits, or binaries are carried over. Existing encrypted artifacts remain historical at their original Node commit. New test packages remain explicit recipient-only and encrypted; new Windows receive command requires both builder and Node SHAs.
- A private repository may consume GitHub-hosted minutes; do not initiate paid/larger runners or uncontrolled rentals. No production release has been made.

## Local verification
Checkout the exact public Node source pin into `node-source/`, not a floating branch. Run `python scripts/verify-node-input.py`, then `python scripts/test-verify-node-input.py`. The preflight scripts verify that input again before compiling. See the native Windows CUDA guide and original Node deployment docs for prerequisites.

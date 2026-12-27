#!/usr/bin/env bash
# Source-only, bounded runtime acceptance on a confirmed disposable GPU.
# Operator must create a provider-side hard stop first, independently verify
# its expiry/instance, and terminate the disposable resource after evidence.
# No private key or credential is accepted; no driver installation.
set -euo pipefail
umask 077
base=$(cd -- "$(dirname -- "$0")/.." && pwd)
source "$base/scripts/isolated-gpu-test-config.sh"
export BURNCLOUD_OBSERVED_HOSTNAME="$(hostname)"
validate_gpu_test_config "$(date +%s)" || { echo 'Invalid authorization, exact instance, profile or verified provider expiry' >&2; exit 2; }
[[ $(uname -s) = Linux && $(uname -m) = x86_64 && ${LD_LIBRARY_PATH:-} != *stubs* ]] || exit 2
[[ $(git -C "$base" rev-parse HEAD) = "$BURNCLOUD_EXPECTED_BACKEND_SHA" &&
   $(git -C "$base" rev-parse HEAD^{tree}) = "$BURNCLOUD_EXPECTED_BACKEND_TREE" &&
   -z $(git -C "$base" status --porcelain --untracked-files=all) ]] || exit 2
mapfile -t gpus < <(nvidia-smi --query-gpu=uuid,name,compute_cap,memory.total --format=csv,noheader,nounits)
[[ ${#gpus[@]} = 1 ]] || { echo 'Exactly one physical selected GPU is required' >&2; exit 2; }
IFS=',' read -r uuid name cc memory <<<"${gpus[0]}"
uuid=$(printf '%s' "$uuid" | tr -d '[:space:]'); cc=$(printf '%s' "$cc" | tr -d '[:space:]')
memory=$(printf '%s' "$memory" | tr -d '[:space:]')
[[ "$uuid" =~ ^GPU-[0-9a-fA-F-]{36}$ && "$cc" = "$GPU_TEST_CC" && "$memory" =~ ^[0-9]+$ ]] || exit 2
case "$BURNCLOUD_TEST_GPU" in
  rtx4090) [[ "$name" = *'RTX 4090'* ]] && (( memory >= 23000 && memory <= 26000 )) ;;
  rtx3080-experimental) [[ "$name" = *'RTX 3080'* ]] && (( memory >= 9000 && memory <= 13000 )) ;;
esac || { echo 'GPU name or intended memory class differs' >&2; exit 2; }
nvidia-smi | grep -Eq 'CUDA Version: 1[3-9]\.'
(( $(nproc) >= 4 )) || exit 2
root=$(mktemp -d /tmp/burncloud-gpu-source-XXXXXXXX)
[[ $(df -Pk "$root" | awk 'NR==2 {print $4}') -ge 20971520 ]] || exit 2
printf 'Isolated test output path: %s\n' "$root"
missing=false
for exe in gcc g++ cmake clang readelf curl git python3; do command -v "$exe" >/dev/null || missing=true; done
if [[ "$missing" = true ]]; then
    [[ ${BURNCLOUD_ALLOW_DISPOSABLE_TOOL_INSTALL:-} = true && $(id -u) = 0 ]] || { echo 'Disposable build prerequisites missing; refusing system installation' >&2; exit 2; }
    gpu_test_budget 600 bash -c 'apt-get update && apt-get install -y --no-install-recommends build-essential binutils cmake clang libclang-dev openssl ca-certificates curl git python3'
fi
cd "$base"
node=$(python3 scripts/verify-node-input.py --print-ref)
node_tree=$(python3 -c 'import json; print(json.load(open("node-pin.json"))["tree"])')
[[ "$node" =~ ^[0-9a-f]{40}$ && "$node_tree" =~ ^[0-9a-f]{40}$ && ! -e node-source && ! -L node-source ]] || exit 2
gpu_test_budget 600 git clone --no-tags --no-checkout --filter=blob:none https://github.com/burncloud/node.git node-source
gpu_test_budget 600 git -C node-source fetch --depth=1 origin "$node"
git -C node-source checkout --detach FETCH_HEAD
[[ $(git -C node-source rev-parse HEAD) = "$node" && $(git -C node-source rev-parse HEAD^{tree}) = "$node_tree" ]] || exit 2
python3 scripts/verify-node-input.py | tee "$root/pin.json"
python3 scripts/test-verify-node-input.py
python3 scripts/test-gpu-acceptance-parser.py
bash scripts/test-cuda-linux-profile.sh
mkdir "$root/rust" "$root/weights"
cd "$root/rust"
gpu_test_budget 600 curl -fLsS --retry 2 --max-time 90 https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init -o rustup-init
gpu_test_budget 600 curl -fLsS --retry 2 --max-time 90 https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init.sha256 -o rustup-init.sha256
sha256sum -c rustup-init.sha256
chmod +x rustup-init
export CARGO_HOME="$root/cargo" RUSTUP_HOME="$root/rustup"
gpu_test_budget 600 ./rustup-init -y --no-modify-path --profile minimal --default-toolchain 1.92.0
export PATH="$CARGO_HOME/bin:$PATH"
rustc --version
fetch_weight() {
    local pin="$1" file="$2" tries
    for tries in 1 2 3; do
        if [[ -f "$file" ]] && printf '%s  %s\n' "$pin" "$file" | sha256sum -c --status -; then return 0; fi
        # Resume an interrupted official HTTPS download only in our fresh
        # isolated path; the complete digest must verify before any use.
        if gpu_test_budget 600 curl -fLsS --max-time 180 --continue-at - "https://registry.ollama.ai/v2/library/$3/blobs/sha256:$pin" -o "$file"; then
            if printf '%s  %s\n' "$pin" "$file" | sha256sum -c -; then return 0; fi
            rm -f -- "$file"
        fi
    done
    echo 'Pinned weight download could not be completed within bounds' >&2
    return 2
}
chat=f535f83ec568d040f88ddc04a199fa6da90923bbb41d4dcaed02caa924d6ef57
embed=797b70c4edf85907fe0a49eb85811256f65fa0f7bf52166b147fd16be2be4662
fetch_weight "$chat" "$root/weights/chat.gguf" smollm2
fetch_weight "$embed" "$root/weights/embed.gguf" all-minilm
cd "$base"
gpu_test_budget 600 python3 scripts/fetch-cuda-redist.py --dest "$root/cuda13"
export BURNCLOUD_CUDA_ROOT="$root/cuda13" CARGO_TARGET_DIR="$root/cuda-target"
export BURNCLOUD_CUDA_PREFLIGHT_PROFILE="$GPU_TEST_PROFILE"
export CARGO_BUILD_JOBS=4 CMAKE_BUILD_PARALLEL_LEVEL=4
gpu_test_budget 240 bash scripts/cuda-compile-preflight.sh 2>&1 | tee "$root/cuda-compile.log"
binary="$root/cuda-target/release/burncloud"
digest=$(sha256sum "$binary" | cut -d' ' -f1)
grep -Fq "$digest  $binary" "$root/cuda-compile.log"
gpu_test_budget 60 python3 scripts/test-gpu-acceptance.py --binary "$binary" --source-sha "$BURNCLOUD_EXPECTED_BACKEND_SHA" --node-source-sha "$node" --node-tree-sha "$node_tree" --binary-sha256 "$digest" --gpu-uuid "$uuid" --expected-cc "$GPU_TEST_CC" "${GPU_TEST_EXPERIMENT[@]}" --chat "$root/weights/chat.gguf" --embed "$root/weights/embed.gguf" --seconds 8 --authorized-nonproduction --report "$root/gpu-report.json"
sha256sum "$root/gpu-report.json" "$root/cuda-compile.log" "$root/pin.json"
printf 'Collect exact candidate evidence now and release the disposable instance; provider hard stop is separate.\n'

#!/usr/bin/env bash
# Pure authorization and bounds validation. No provider API, credentials, or rental.
validate_gpu_test_config() {
    local now="${1:?current unix seconds}" max_seconds
    [[ "${BURNCLOUD_SOURCE_ONLY_AUTHORIZED:-}" = true ]] || return 2
    [[ "${BURNCLOUD_EXPECTED_BACKEND_SHA:-}" =~ ^[0-9a-f]{40}$ &&
       "${BURNCLOUD_EXPECTED_BACKEND_TREE:-}" =~ ^[0-9a-f]{40}$ ]] || return 2
    case "${BURNCLOUD_TEST_PROVIDER:-}" in
      runpod)
        [[ -n "${RUNPOD_POD_ID:-}" && "$RUNPOD_POD_ID" = "${BURNCLOUD_EXPECTED_PROVIDER_INSTANCE:-}" ]] || return 2
        max_seconds=3600 ;;
      ai-galaxy)
        # A provider-side fixed paid expiry and verified SSH host identity
        # must already have been read back independently by the operator.
        [[ -n "${BURNCLOUD_EXPECTED_PROVIDER_INSTANCE:-}" &&
           -n "${BURNCLOUD_EXPECTED_HOSTNAME:-}" &&
           "${BURNCLOUD_OBSERVED_HOSTNAME:-}" = "$BURNCLOUD_EXPECTED_HOSTNAME" ]] || return 2
        max_seconds=7200 ;;
      *) return 2 ;;
    esac
    [[ "${BURNCLOUD_VERIFIED_EXPIRY_UTC:-}" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ ]] || return 2
    GPU_TEST_DEADLINE=$(date -u -d "$BURNCLOUD_VERIFIED_EXPIRY_UTC" +%s) || return 2
    [[ "$now" =~ ^[0-9]+$ ]] || return 2
    (( GPU_TEST_DEADLINE-now > 900 && GPU_TEST_DEADLINE-now <= max_seconds )) || return 2
    case "${BURNCLOUD_TEST_GPU:-}" in
      rtx4090) GPU_TEST_CC=8.9; GPU_TEST_PROFILE=standard; GPU_TEST_EXPERIMENT=() ;;
      rtx3080-experimental) GPU_TEST_CC=8.6; GPU_TEST_PROFILE=experimental-sm86; GPU_TEST_EXPERIMENT=(--experimental-sm86) ;;
      rtx5090-experimental) GPU_TEST_CC=12.0; GPU_TEST_PROFILE=experimental-sm120; GPU_TEST_EXPERIMENT=(--experimental-sm120) ;;
      *) return 2 ;;
    esac
}

# Called only after exact UUID and compute capability checks. Closed model list.
gpu_test_device_matches() {
    local profile="$1" name="$2" memory="$3"
    [[ "$memory" =~ ^[0-9]{1,6}$ ]] || return 2
    case "$profile" in
      rtx4090) [[ "$name" = *'RTX 4090'* ]] && (( 10#$memory >= 23000 && 10#$memory <= 26000 )) ;;
      rtx3080-experimental) [[ "$name" = *'RTX 3080'* ]] && (( 10#$memory >= 9000 && 10#$memory <= 13000 )) ;;
      rtx5090-experimental) [[ "$name" =~ ^[[:space:]]*(NVIDIA[[:space:]]+)?GeForce[[:space:]]+RTX[[:space:]]+5090[[:space:]]*$ ]] && (( 10#$memory >= 30000 && 10#$memory <= 35000 )) ;;
      *) return 2 ;;
    esac
}

gpu_test_budget() {
    local reserve="${1:?reserve seconds}"; shift
    local remaining=$((GPU_TEST_DEADLINE-$(date +%s)-reserve))
    (( remaining > 30 )) || { echo 'Insufficient remaining verified time; stopping' >&2; return 2; }
    timeout --kill-after=20s "$remaining" "$@"
}

#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source isolated-gpu-test-config.sh
now=1760000000
deadline() { date -u -d "@$((now+$1))" +%Y-%m-%dT%H:%M:%SZ; }
export BURNCLOUD_SOURCE_ONLY_AUTHORIZED=true BURNCLOUD_TEST_PROVIDER=runpod
export RUNPOD_POD_ID=isolated-test-only BURNCLOUD_EXPECTED_PROVIDER_INSTANCE=isolated-test-only
export BURNCLOUD_VERIFIED_EXPIRY_UTC="$(deadline 3000)"
export BURNCLOUD_EXPECTED_BACKEND_SHA=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
export BURNCLOUD_EXPECTED_BACKEND_TREE=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
export BURNCLOUD_TEST_GPU=rtx4090
validate_gpu_test_config "$now"
[[ "$GPU_TEST_CC" = 8.9 && "$GPU_TEST_PROFILE" = standard && ${#GPU_TEST_EXPERIMENT[@]} = 0 ]]
if (export BURNCLOUD_SOURCE_ONLY_AUTHORIZED=false; validate_gpu_test_config "$now"); then exit 1; fi
if (export BURNCLOUD_EXPECTED_PROVIDER_INSTANCE=other; validate_gpu_test_config "$now"); then exit 1; fi
if (export BURNCLOUD_VERIFIED_EXPIRY_UTC="$(deadline 3601)"; validate_gpu_test_config "$now"); then exit 1; fi
if (export BURNCLOUD_VERIFIED_EXPIRY_UTC="$(deadline -1)"; validate_gpu_test_config "$now"); then exit 1; fi
if (export BURNCLOUD_VERIFIED_EXPIRY_UTC="$(deadline 600)"; validate_gpu_test_config "$now"); then exit 1; fi
if (export BURNCLOUD_EXPECTED_BACKEND_SHA=bad; validate_gpu_test_config "$now"); then exit 1; fi
if (export BURNCLOUD_TEST_GPU=unrestricted; validate_gpu_test_config "$now"); then exit 1; fi
export BURNCLOUD_TEST_PROVIDER=ai-galaxy BURNCLOUD_EXPECTED_HOSTNAME=isolated-host BURNCLOUD_OBSERVED_HOSTNAME=isolated-host
export BURNCLOUD_VERIFIED_EXPIRY_UTC="$(deadline 6900)" BURNCLOUD_TEST_GPU=rtx3080-experimental
validate_gpu_test_config "$now"
[[ "$GPU_TEST_CC" = 8.6 && "$GPU_TEST_PROFILE" = experimental-sm86 && "${GPU_TEST_EXPERIMENT[*]}" = --experimental-sm86 ]]
if (export BURNCLOUD_OBSERVED_HOSTNAME=another-host; validate_gpu_test_config "$now"); then exit 1; fi
if (export BURNCLOUD_VERIFIED_EXPIRY_UTC="$(deadline 7201)"; validate_gpu_test_config "$now"); then exit 1; fi
if (export BURNCLOUD_EXPECTED_PROVIDER_INSTANCE=''; validate_gpu_test_config "$now"); then exit 1; fi
echo 'Isolated GPU config: both explicit profiles and ten rejection controls passed (no rental or device access)'

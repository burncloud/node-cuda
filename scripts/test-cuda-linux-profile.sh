#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source cuda-linux-profile.sh
select_linux_cuda_profile
[[ "$CUDA_PREFLIGHT_ARCHITECTURES" = '89-real;100-real;103-real' ]]
[[ "${CUDA_PREFLIGHT_CODES[*]}" = 'sm_89 sm_100 sm_103' ]]
select_linux_cuda_profile experimental-sm86
[[ "$CUDA_PREFLIGHT_ARCHITECTURES" = '86-real' ]]
[[ "${CUDA_PREFLIGHT_CODES[*]}" = sm_86 ]]
for invalid in '86-real;89-real' 'native' 'sm86' 'experimental-sm89' '8.6'; do
  if select_linux_cuda_profile "$invalid" 2>/dev/null; then exit 1; fi
done
echo 'Standard and explicit experimental SM86 profile controls passed'

#!/usr/bin/env bash
# Closed profile list; experimental device path is never selected implicitly.
select_linux_cuda_profile() {
    case "${1:-standard}" in
      standard)
        CUDA_PREFLIGHT_ARCHITECTURES='89-real;100-real;103-real'
        CUDA_PREFLIGHT_CODES=(sm_89 sm_100 sm_103)
        ;;
      experimental-sm86)
        CUDA_PREFLIGHT_ARCHITECTURES='86-real'
        CUDA_PREFLIGHT_CODES=(sm_86)
        ;;
      experimental-sm120)
        CUDA_PREFLIGHT_ARCHITECTURES='120-real'
        CUDA_PREFLIGHT_CODES=(sm_120)
        ;;
      *) echo 'Unsupported Linux CUDA preflight profile' >&2; return 2 ;;
    esac
}

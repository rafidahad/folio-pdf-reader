#!/usr/bin/env bash
set -eu
cd -- "$(dirname -- "$0")"
if [[ "${1:-}" == "--uninstall" && $# == 1 ]]; then
    exec python3 scripts/desktop.py --uninstall
elif [[ $# != 0 ]]; then
    echo "Usage: ./install.sh [--uninstall]" >&2
    exit 2
fi
if [[ "$(uname -s)" != Linux ]]; then
    echo 'This installer is for Linux desktops.' >&2
    exit 1
fi
if [[ ! -x .venv/bin/python ]]; then
    if command -v uv >/dev/null; then
        uv venv --python 3.11 .venv
    else
        interpreter="${FOLIO_PYTHON:-python3}"
        "$interpreter" -c 'import sys; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,13) else "Folio needs Python 3.11–3.13. Install uv or set FOLIO_PYTHON to a supported Python.")'
        "$interpreter" -m venv .venv
    fi
fi
if command -v uv >/dev/null; then
    uv pip install --python .venv/bin/python -r requirements.txt
else
    .venv/bin/python -m pip install -r requirements.txt
fi
# Enable CUDA GPU acceleration automatically when an NVIDIA GPU is present; fall back to CPU otherwise.
if [[ "${FOLIO_FORCE_CPU:-0}" != "1" ]] && command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; then
    echo 'NVIDIA GPU detected — installing CUDA ONNX Runtime acceleration…'
    if command -v uv >/dev/null; then
        uv pip uninstall --python .venv/bin/python onnxruntime || true
        uv pip install --python .venv/bin/python \
            onnxruntime-gpu==1.23.2 \
            nvidia-cuda-runtime-cu12 nvidia-cublas-cu12 nvidia-cudnn-cu12 \
            nvidia-cufft-cu12 nvidia-curand-cu12 nvidia-nvjitlink-cu12 || \
            uv pip install --python .venv/bin/python onnxruntime
    else
        .venv/bin/python -m pip uninstall -y onnxruntime || true
        .venv/bin/python -m pip install \
            onnxruntime-gpu==1.23.2 \
            nvidia-cuda-runtime-cu12 nvidia-cublas-cu12 nvidia-cudnn-cu12 \
            nvidia-cufft-cu12 nvidia-curand-cu12 nvidia-nvjitlink-cu12 || \
            .venv/bin/python -m pip install onnxruntime
    fi
fi
.venv/bin/python scripts/fetch_models.py
.venv/bin/python scripts/desktop.py
echo 'Folio is installed. Open Folio from your app menu or run ./run.sh.'

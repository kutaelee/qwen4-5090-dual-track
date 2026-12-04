#!/usr/bin/env bash
set -euo pipefail

commit=4dbca9ceb6e9578f4a7b2d20bc2d9c5a25036694
origin=https://github.com/jesdga95/basalt.git
source_dir=${1:-"$HOME/.cache/qwen4-5090/basalt"}

if [[ ! -e "$source_dir" ]]; then
    git init "$source_dir"
    git -C "$source_dir" remote add origin "$origin"
    git -C "$source_dir" fetch --depth 1 origin "$commit"
    git -C "$source_dir" checkout --detach FETCH_HEAD
fi

if [[ "$(git -C "$source_dir" rev-parse HEAD)" != "$commit" ]] || [[ -n "$(git -C "$source_dir" status --porcelain --untracked-files=no)" ]]; then
    printf '%s\n' 'Use a clean checkout of the pinned Basalt revision.' >&2
    exit 1
fi

cmake -S "$source_dir" -B "$source_dir/build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_CUDA_ARCHITECTURES=120 -DBASALT_MODELS=qwen4exp -DBUILD_TESTING=OFF
cmake --build "$source_dir/build" --parallel "${BASALT_BUILD_JOBS:-5}" --target basalt basalt-bench
if [[ ! -x "$source_dir/.venv/bin/python" ]]; then
    python3 -m venv "$source_dir/.venv"
fi
"$source_dir/.venv/bin/python" -m pip install -r "$source_dir/requirements.txt"
printf '%s\n' "$source_dir/bin/basalt"

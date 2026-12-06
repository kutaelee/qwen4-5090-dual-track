#!/usr/bin/env bash
set -euo pipefail

origin=https://github.com/jesdga95/basalt.git
profile=${2:-a}
case "$profile" in
    a)
        commit=c4beef52cc8b6f3e45e8ce0faedee0588e83eaf2
        ref=$commit
        source_dir=${1:-"$HOME/.cache/qwen4-5090/basalt-dflash2"}
        ;;
    a-mtp|converter)
        commit=4dbca9ceb6e9578f4a7b2d20bc2d9c5a25036694
        ref=$commit
        source_dir=${1:-"$HOME/.cache/qwen4-5090/basalt"}
        ;;
    q6-basalt)
        commit=768f00f88fa1b2ccad372e5e658d3cd02ee2f632
        ref=refs/pull/1258/merge
        source_dir=${1:-"$HOME/.cache/qwen4-5090/basalt-q6"}
        ;;
    *)
        printf 'Unknown Basalt profile: %s\n' "$profile" >&2
        exit 2
        ;;
esac

if [[ ! -e "$source_dir" ]]; then
    git init "$source_dir"
    git -C "$source_dir" remote add origin "$origin"
    git -C "$source_dir" fetch --depth 1 origin "$commit" ||
        git -C "$source_dir" fetch --depth 1 origin "$ref"
    git -C "$source_dir" checkout --detach "$commit"
fi

if [[ "$(git -C "$source_dir" rev-parse HEAD)" != "$commit" ]] || [[ -n "$(git -C "$source_dir" status --porcelain --untracked-files=no)" ]]; then
    printf '%s\n' 'Use a clean checkout of the pinned Basalt revision.' >&2
    exit 1
fi

if [[ "$profile" != converter ]]; then
    cmake -S "$source_dir" -B "$source_dir/build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_CUDA_ARCHITECTURES=120 -DBASALT_MODELS=qwen4exp -DBUILD_TESTING=OFF
    cmake --build "$source_dir/build" --parallel "${BASALT_BUILD_JOBS:-5}" --target basalt
fi
if [[ ! -x "$source_dir/.venv/bin/python" ]]; then
    python3 -m venv "$source_dir/.venv"
fi
"$source_dir/.venv/bin/python" -m pip install -r "$source_dir/requirements.txt"
if [[ "$profile" == converter ]]; then
    printf '%s\n' "$source_dir"
else
    printf '%s\n' "$source_dir/bin/basalt"
fi

"""Convert the pinned Q6 GGUFs to the 40-layer Basalt pack used in the 200K test."""

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from recipe import MODELS, ROOT, artifact_paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("basalt_checkout", type=Path, help="Checkout at the pinned converter revision")
    parser.add_argument("--models", type=Path, default=ROOT / ".models")
    parser.add_argument("--source-dir", type=Path, help="Reuse an existing pinned GGUF snapshot")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    profile = MODELS["q6-basalt"]
    checkout = args.basalt_checkout.resolve()
    commit = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
    if commit != profile["converter_commit"]:
        parser.error(f"Use converter commit {profile['converter_commit']}.")

    models = args.models.resolve()
    source_track = profile["conversion_source"]
    source_files = MODELS[source_track]["files"]
    inputs = ([args.source_dir.resolve() / item["name"] for item in source_files]
              if args.source_dir else artifact_paths(source_track, models))
    for path, item in zip(inputs, source_files, strict=True):
        if not path.is_file() or path.stat().st_size != item["bytes"]:
            parser.error(f"Missing or incomplete input: {path}. Run recipe.py fetch b.")
    output = artifact_paths("q6-basalt", models)[0]
    if output.exists() and not args.dry_run:
        parser.error(f"The output already exists: {output}")

    sys.path.insert(0, str(checkout / "tools" / "convert"))
    import convert

    source_model = convert.S.SourceModel

    def trunk_source(*source_args, **source_kwargs):
        source = source_model(*source_args, **source_kwargs)
        metadata = {key: value for gguf in source.files for key, value in gguf.metadata.items()}
        architecture = metadata.get("general.architecture")
        blocks = metadata.get("qwen4exp.block_count")
        draft_layers = metadata.get("qwen4exp.nextn_predict_layers")
        if (architecture, blocks, draft_layers) != ("qwen4exp", 41, 1):
            raise ValueError("Expected the Qwen4 40-layer trunk and one MTP layer.")
        excluded = [name for name in source.where if name.startswith("blk.40.")]
        if not any(name.startswith("blk.40.nextn.") for name in excluded):
            raise ValueError("Could not identify the trailing MTP tensors.")
        for name in excluded:
            del source.where[name]
        for gguf in source.files:
            for key, value in (("qwen4exp.block_count", 40), ("qwen4exp.nextn_predict_layers", 0)):
                if key in gguf.metadata:
                    gguf.metadata[key] = value
        return source

    convert.S.SourceModel = trunk_source
    plan_path = output
    if args.dry_run and (output.exists() or not output.parent.is_dir()):
        parent = models if models.is_dir() else inputs[0].parent
        plan_path = parent / f".q6-basalt-plan-{uuid4().hex}.basalt"
    sys.argv = [sys.argv[0], "--gguf", str(inputs[0]), "--mmproj", str(inputs[2]),
                "--compat-bf16", "--out", str(plan_path), "--name", "Qwen4-35B-A3B-UD-Q6_K-Basalt"]
    if args.dry_run:
        sys.argv.append("--dry-run")
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
    convert.main()
    if not args.dry_run:
        with output.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        artifact = profile["files"][0]
        if output.stat().st_size != artifact["bytes"] or digest != artifact["sha256"]:
            raise SystemExit(f"Converted pack differs from the measured pack: {digest}  {output}")
        print(f"{digest}  {output}")


if __name__ == "__main__":
    main()

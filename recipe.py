"""Fetch pinned model files, run one local server, or print a client profile."""

import argparse
import contextlib
import hashlib
import json
import os
import socket
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MODELS = json.loads((ROOT / "models.json").read_text(encoding="utf-8"))
PROVIDERS = {
    "a": "qwen4-basalt", "a-mtp": "qwen4-basalt", "b": "qwen4-precision",
    "q6-basalt": "qwen4-precision", "reference": "qwen4-local",
}
BASALT_TRACKS = {"a", "a-mtp", "q6-basalt"}


def artifact_paths(track, directory):
    return [directory / track / item["name"] for item in MODELS[track]["files"]]


def fetch(track, directory):
    from huggingface_hub import hf_hub_download

    model = MODELS[track]
    for item in model["files"]:
        path = hf_hub_download(model["repository"], item["name"], revision=model["revision"],
                               local_dir=directory / track, token=False)
        with open(path, "rb") as data:
            digest = hashlib.file_digest(data, "sha256").hexdigest()
        if digest != item["sha256"] or Path(path).stat().st_size != item["bytes"]:
            raise RuntimeError(f"Checksum or size differs: {path}")
        print(f"{digest}  {path}", flush=True)


def basalt_config(model, weights, matched_200k=False):
    config = {
        "version": 2,
        "engine": {
            "resident-experts": True, "spec": 8, "prefill": "auto", "relaxed-drafting": 0.5,
            "prompt-cache": 24, "checkpoint-pool-mib": 4096, "vram-reserve-mib": 1600,
            "conversation-cache-mib": 8192, "conversation-cache-slots": 16,
            "conversation-cache-min-free-mib": 8192, "conversation-cache-min-tokens": 10000,
        },
        "models": [{
            "alias": model["model"], "model": str(weights), "gpu": "0", "kv": "int8",
            "max-context": model["context"], "max-running": 4, "vision": "dynamic",
            "reasoning-budget-tokens": 16384, "reasoning-effort": "high",
            "thinking-loop-tokens": 1024, "temperature": 1.0, "top-p": 0.95, "top-k": 20,
        }],
        "server": {"host": "127.0.0.1", "port": model["port"]},
    }
    if model.get("drafter") == "dflash2":
        config["engine"].pop("relaxed-drafting")
        config["engine"].update({"drafter": "dflash2", "ple-io": "ram", "vram-reserve-mib": 2048})
        config["models"][0]["max-running"] = 1
    if matched_200k or "conversion_source" in model:
        config["engine"]["spec"] = 0
        config["engine"].pop("relaxed-drafting", None)
        config["engine"].pop("drafter", None)
        config["models"][0].update({"max-context": 204800, "max-running": 1, "vision": "off"})
    if "conversion_source" in model:
        config["engine"]["vram-reserve-mib"] = 2048
    return config


def command(track, binary, files, config, matched_200k=False):
    model = MODELS[track]
    if track in BASALT_TRACKS:
        return [str(binary), "serve", "--config", str(config)]
    context = 204800 if matched_200k else model["context"]
    kv = "q8_0" if matched_200k and track == "b" else "f16"
    launch = [str(binary), "-m", str(files[0]), "--alias", model["model"], "--host", "127.0.0.1",
              "--port", str(model["port"]), "--jinja", "-np", "1", "-fa", "on", "-c", str(context),
              "--load-mode", "mmap", "--lazy-mode", "on", "-ot", "per_layer_token_embd=CPU",
              "--cache-type-k", kv, "--cache-type-v", kv, "--no-context-shift",
              "--offline", "--log-timestamps", "--log-verbosity", "4"]
    if matched_200k:
        launch += ["-ngl", "999", "--fit", "off", "--ubatch-size", "128",
                   "--reasoning", "auto", "--reasoning-effort", "high"]
        if track == "b":
            return launch + ["--mmproj", str(files[2]), "--no-mmproj-offload",
                             "-ot", r"blk\.3[7-9]\.ffn_.*_exps\.=CPU"]
        return launch + ["--no-mmproj"]
    if track == "b":
        return launch + ["--mmproj", str(files[2]), "--fit", "on", "--fit-target", "1800", "--ubatch-size", "256",
                         "--spec-type", "draft-mtp", "--spec-draft-n-max", "1", "--reasoning", "auto",
                         "--reasoning-effort", "high", "--temp", "1.0", "--top-p", "0.95", "--top-k", "20"]
    return launch + ["--no-mmproj", "-ngl", "999", "--ubatch-size", "128",
                     "--reasoning", "auto", "--reasoning-budget", "0"]


@contextlib.contextmanager
def exclusive_server():
    directory = Path.home() / ".cache" / "qwen4-5090"
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "server.lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit("Another Qwen4 launcher holds the server lock.") from None

        for model in MODELS.values():
            with socket.socket() as probe:
                probe.settimeout(1)
                if probe.connect_ex(("127.0.0.1", model["port"])) == 0:
                    raise SystemExit(f'Stop the process on port {model["port"]} before starting a track.')
        yield


def serve(args, directory):
    files = artifact_paths(args.track, directory)
    config = basalt_config(MODELS[args.track], files[0], args.matched_200k) if args.track in BASALT_TRACKS else None
    if args.print_command:
        launch = command(args.track, args.binary, files, "basalt.json", args.matched_200k)
        print(json.dumps({"argv": launch, "config": config}, indent=2))
        return
    for path, item in zip(files, MODELS[args.track]["files"], strict=True):
        if not path.is_file() or path.stat().st_size != item["bytes"]:
            hint = "Run convert-q6.py to build the pack." if args.track == "q6-basalt" else "Run fetch for this track."
            raise SystemExit(f"Missing or incomplete file: {path}. {hint}")
    with exclusive_server(), tempfile.TemporaryDirectory(prefix="qwen4-") as work:
        path = Path(work) / "basalt.json"
        if config:
            path.write_text(json.dumps(config), encoding="utf-8")
        launch = command(args.track, args.binary, files, path, args.matched_200k)
        child = subprocess.Popen(launch, cwd=ROOT)
        try:
            raise SystemExit(child.wait())
        except KeyboardInterrupt:
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def client(track, target, matched_200k=False):
    model = MODELS[track]
    endpoint = f'http://127.0.0.1:{model["port"]}/v1'
    selection = model["model"]
    effort = "off" if track == "reference" else "high"
    context = 204800 if matched_200k else model["context"]
    output = 4096 if matched_200k else model["output"]
    if target == "hermes":
        # JSON is valid YAML. This snippet can be merged into an isolated Hermes profile.
        setting = {"model": {"default": selection, "provider": "custom", "base_url": endpoint,
                             "api_key": "local-only", "context_length": context},
                   "agent": {"reasoning_effort": "none" if track == "reference" else effort},
                   "fallback_providers": []}
    else:
        provider = PROVIDERS[track]
        route = f"{provider}/{selection}"
        options = {"reasoningEffort": effort}
        if track != "reference":
            options.update(temperature=1.0, topP=0.95, topK=20)
        setting = {
            "model": route, "small_model": route, "enabled_providers": [provider], "share": "disabled",
            "provider": {provider: {
                "npm": "@ai-sdk/openai-compatible",
                "name": selection,
                "options": {"baseURL": endpoint, "apiKey": "local-only"},
                "models": {selection: {
                    "name": model.get("label", selection), "tool_call": True, "reasoning": track != "reference",
                    "modalities": {"input": ["text"] if track in {"reference", "q6-basalt"} or matched_200k else ["text", "image"],
                                   "output": ["text"]},
                    "options": options,
                    "limit": {"context": context, "input": 200000 if matched_200k or track == "reference" else model.get("input", context - output),
                              "output": output},
                }},
            }},
        }
    print(json.dumps(setting, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("fetch", "serve", "client", "check"):
        sub = actions.add_parser(action)
        sub.add_argument("track", choices=tuple(track for track in MODELS
                                                if action != "fetch" or "conversion_source" not in MODELS[track]))
        if action in ("fetch", "serve"):
            sub.add_argument("--models", type=Path, default=ROOT / ".models", help="Model directory on an NVMe SSD")
        if action == "serve":
            sub.add_argument("--binary", type=Path, required=True)
            sub.add_argument("--print-command", action="store_true")
            sub.add_argument("--matched-200k", action="store_true", help="Use the single-slot 200K benchmark settings")
        if action == "client":
            sub.add_argument("target", choices=("opencode", "hermes"))
            sub.add_argument("--matched-200k", action="store_true", help="Use the 200K benchmark server's limits")

    args = parser.parse_args()
    if args.action == "fetch":
        fetch(args.track, args.models.resolve())
    elif args.action == "serve":
        args.binary = args.binary.resolve()
        serve(args, args.models.resolve())
    elif args.action == "client":
        client(args.track, args.target, args.matched_200k)
    else:
        from benchmark import api_check

        api_check(MODELS[args.track])


if __name__ == "__main__":
    main()

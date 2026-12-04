# Qwen4-35B-A3B on one RTX 5090

[한국어](README.ko.md) · [简体中文](README.zh-CN.md) · [Benchmarks](benchmarks.md)

Run Qwen4 behind a local OpenAI-compatible endpoint. Choose Basalt NVFP4 for concurrent requests and long prompts, or llama.cpp UD-Q6_K for a higher-precision second pass. Both profiles accept images and expose tool calls. Run one server at a time.

| Profile | Runtime | Context | Port | Download |
| --- | --- | ---: | ---: | ---: |
| `a` | Basalt NVFP4, int8 KV, MTP 8 | 524,288 | 8093 | 42.3 GiB |
| `b` | llama.cpp UD-Q6_K, FP16 KV, MTP 1 | 65,536 | 8094 | 48.3 GiB |
| `reference` | llama.cpp UD-Q4_K_XL, FP16 KV | 204,800 | 8091 | 33.7 GiB |

The context column includes the response. Profile A exposes up to four concurrent requests from a shared KV pool. Profile B uses a fixed cache and maps the PLE table on the CPU. Its context meets Hermes Agent's 64,000-token minimum. See the benchmark report for measured context lengths and feature checks.

On the test machine, A retrieved all three markers from 500,016 input tokens in 33.44 seconds with an empty cache.

## Hardware

Use a 32 GB Blackwell GPU for the profiles as written. Plan for 64 GB of system RAM and at least 50 GiB free for A or 55 GiB for B on an NVMe SSD. Allow 110 GiB free for both tracks plus build files. The original test machine had one RTX 5090, 128 GB of host RAM and two NVMe drives. The RAM and disk figures are planning figures. Smaller GPUs and 64 GB hosts have no measured results in this report.

Python 3.11+ is required. Basalt uses Linux or WSL2 with CUDA 13, CMake 3.24+, Ninja and GCC 13+. In WSL, keep the Basalt checkout and weights on the Linux filesystem. For profile B, use a CUDA build from [llama.cpp b12973](https://github.com/ggml-org/llama.cpp/releases/tag/b12973). On Windows, extract the matching CUDA runtime archive beside `llama-server.exe` if the libraries are absent.

## Start a server

Clone the repository and run these commands from its root. Install `huggingface_hub` into your Python environment to use `fetch`. The command downloads just the chosen profile and checks its SHA-256 hashes. Use `--models /path/to/models` on both `fetch` and `serve` to put weights on a different drive.

**A · Basalt, Linux or WSL2**

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install huggingface_hub
export CUDACXX=/usr/local/cuda/bin/nvcc
bash build-basalt.sh
python recipe.py fetch a
python recipe.py serve a --binary "$HOME/.cache/qwen4-5090/basalt/bin/basalt"
```

**B · llama.cpp, PowerShell**

```powershell
python -m pip install huggingface_hub
python recipe.py fetch b --models E:/models/qwen4
python recipe.py serve b --models E:/models/qwen4 --binary C:/tools/llama/llama-server.exe
```

The Linux `llama-server` binary accepts the same profile. Use `reference` in place of `b` for the Q4 baseline. Run `python recipe.py check a` in a second terminal, replacing `a` with the active profile. Stop the foreground server with `Ctrl+C` before switching. The launcher checks its lock and ports in the current OS. If you mix Windows and WSL launchers, also check that the old server has stopped on the other side.

## Connect a client

**OpenCode 2.4.4.** Generate a profile for the running model with `python recipe.py client a opencode`. Put the JSON in an isolated OpenCode config, or merge the provider entry into your current config. Use the same local model for `model` and `small_model` if you want session titles to stay local.

To try A from Bash without editing a config file, run `OPENCODE_CONFIG_CONTENT="$(python recipe.py client a opencode)" opencode --standalone`. In PowerShell, set `$env:OPENCODE_CONFIG_CONTENT = (python recipe.py client a opencode | Out-String)` in a fresh terminal and run `opencode --standalone` there.

**Hermes Agent.** Run `hermes model`, select **Custom endpoint**, and enter the active port as `http://127.0.0.1:PORT/v1`. The model ID comes from `GET /v1/models`. `python recipe.py client a hermes` prints a matching config snippet. It uses a placeholder key for loopback. Set up a separate Hermes profile if you keep other providers. See [Hermes custom endpoints](https://hermes-agent.nousresearch.com/docs/integrations/providers).

Other OpenAI-compatible clients can use the same endpoint and model ID. If a Windows client reaches a WSL server, verify the loopback address from Windows before editing the client configuration.

## Reproduce the benchmarks

```sh
python benchmark.py a --parallel --long 200000 --long 500000
python benchmark.py a --long-tool 500000
python benchmark.py b
python benchmark.py reference
```

Run each command with its matching server active. The common test uses the same input text across profiles, records the server's token count and checks three reference codes. The accuracy test covers a rotation, a state machine and modular arithmetic. The tool check validates the call arguments and sends the result back with the original call ID.

For agent-assisted installation, share this repository link and specify your OS, GPU, free NVMe space, client and preferred profile. [AGENTS.md](AGENTS.md) gives the setup and verification sequence.

Pinned model revisions and hashes are in [models.json](models.json). The scripts and documents use the [MIT license](LICENSE). Model files remain subject to their source licenses. [Basalt](https://github.com/jesdga95/basalt) · [NVFP4 pack](https://huggingface.co/kaushikvira/Qwen4-35B-A3B-nvfp4-basalt) · [Unsloth GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)

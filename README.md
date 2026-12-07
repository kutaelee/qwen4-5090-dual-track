# Qwen4-35B-A3B on one RTX 5090

[한국어](README.ko.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [Benchmarks](#benchmarks) · [Setup](#start-a-server)

Run Qwen4 through a local OpenAI-compatible endpoint. Use Basalt NVFP4 for long prompts, images and tools, or Basalt UD-Q6_K for text at 200,000 input tokens. Run one server at a time.

| Profile | Runtime | Context | Port | Download |
| --- | --- | ---: | ---: | ---: |
| `a` | Basalt NVFP4, int8 KV, DFlash 2 | 368,640 | 8093 | 32.0 GiB |
| `q6-basalt` | Basalt UD-Q6_K, INT8 elastic KV, text only | 204,800 | 8094 | 48.3 GiB, plus 48.6 GiB for the converted pack |
| `b` | llama.cpp UD-Q6_K, FP16 KV, MTP 1 | 65,536 | 8094 | 48.3 GiB |
| `reference` | llama.cpp UD-Q4_K_XL, FP16 KV | 204,800 | 8091 | 33.7 GiB |

Context includes input and output. Profile A uses one slot. OpenCode allows 350,000 input and 16,384 output tokens. Use `a-mtp` for the earlier 524,288-context, four-slot setup.

## Benchmarks

[Eight-session profile for a single 96 GB Blackwell GPU](multi-session.md) includes the measured Basalt configuration, timings and resource headroom.

### NVFP4 DFlash 2 at 350K

![OpenCode coding task completion time](assets/benchmark-dflash2.svg)

On one RTX 5090, a cold **349,996-token** request found three markers and completed a tool round trip. An image added to the same conversation passed at **350,232 input tokens**. Time to first token was **12.11 s**, cold prefill averaged **29,690 tok/s**, and whole-device VRAM peaked at **27,019 MiB**. Both OpenCode 2.4.4 runs passed the same coding task and tool checks, once per configuration. The earlier run had drafting off. The comparison includes the pack, engine and server settings. [Measurements](assets/nvfp4-dflash2-350k.json)

The following 200K, 500K and four-slot results used the earlier NVFP4 pack. Use `a-mtp` to reproduce them.

### 200,000-token tool round trip

![First-token and tool round-trip times for the three tested 200K profiles](assets/benchmark-200k.svg)

| Profile | First token | Cold prefill | Reply decode | Round trip | Peak VRAM | Markers and tool |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| A · NVFP4, int8 KV | 12.36 s | 16,455.8 tok/s | 242.1 tok/s | 14.33 s | 23,483 MiB | 3/3 · passed |
| Basalt · UD-Q6_K, INT8 elastic KV | 14.53 s | 13,968.3 tok/s | 216.9 tok/s | 16.76 s | 30,049 MiB | 3/3 · passed |
| B · UD-Q6_K, Q8_0 KV | 94.43 s | 2,122.6 tok/s | 68.9 tok/s | 100.94 s | 29,970 MiB | 3/3 · passed |

All three servers ran one slot at 204,800 context with thinking and drafting off. The rendered 200,000-token prompts were byte-identical. The first request had zero cache hits and produced a 54-token tool call with three reference codes. The reply reused 200,053 tokens, returned the expected receipt and reached the 384-token output limit. Decode is measured on that reply. VRAM is the whole-device peak during each validation run.

B kept the PLE table, vision encoder and routed experts from layers 37–39 on the CPU. Its GPU cache used 2,125 MiB for attention K/V and another 531.25 MiB for the indexer. Before the expert offload, the same Q8_0 setup reached 31,369 MiB at startup. The standard `b` profile remains at 65,536 context. Q4's 62.24 s result below used a different prompt.

A second Basalt Q6 run passed the same 200,000-token test at 241.0 tok/s decode. Across 17 samples, the summed PSS of the server process tree reached **27.63 GiB**, up from **27.47 GiB** just before the request. The engine reported a 17.52 GiB host expert cache within that footprint.

At the same 204,800-token server limit, OpenCode 2.4.4 ran a separate short coding task with high thinking. A took **16.62 s**, Basalt Q6 took **17.35 s** and llama.cpp Q6 took **32.39 s**. Each profile passed the task's tests and tool checks. These times are from one run per profile.

### 9,205-token input and OpenCode task

![Decode throughput and OpenCode task time for Q4 200K, Basalt NVFP4 and llama.cpp UD-Q6_K](assets/benchmark.svg)

A retrieved all three markers from **500,016 input tokens in 33.44 s** with an empty cache. A separate **500,001-token tool round trip finished in 34.60 s**, including the reply after the tool result. All three profiles passed the same OpenCode task. The task times are from one run per profile.

<details>
<summary>Full measurements and test conditions</summary>

**Test machine.** RTX 5090 (32,607 MiB reported), Ryzen 9 9950X3D, 128 GB RAM and NVMe storage. Windows 11 Pro build 26200, NVIDIA driver 610.88. Basalt ran in Ubuntu 26.04 under WSL2 with about 47 GiB of guest RAM. llama.cpp used Windows CUDA 13.5. The coding trial used OpenCode 2.4.4.

**Common input.** All profiles received 9,205 tokens with thinking off, seed 4831 and a 384-token output cap. The HTTP client measured time to first token, and server timings supplied decode throughput. VRAM is the whole-device peak for the full run, including 500K on A and vision on B.

| Profile | First token | Decode | Wall time | VRAM peak | Markers |
| --- | ---: | ---: | ---: | ---: | ---: |
| Q4 200K | 6.44 s | 137.9 tok/s | 9.22 s | 29,060 MiB | 3/3 |
| A · NVFP4 | 3.42 s | 294.1 tok/s | 4.73 s | 30,448 MiB | 3/3 |
| B · UD-Q6_K | 2.33 s | 203.5 tok/s | 4.22 s | 31,805 MiB | 3/3 |

A kept all 256 experts per layer on the GPU and accepted 168 of 252 MTP draft tokens. B kept all 42 layers on the GPU, mapped a 20,752 MiB PLE buffer on the CPU and accepted 168 of 215 draft tokens. B's peak was 802 MiB below the reported VRAM total.

**Correctness and clients.** The accuracy prompt checks rotation, a state-machine outcome and modular arithmetic. The tool check grades arguments and the final reply after returning the result with the matching call ID. The OpenCode task starts with the same files and checks the resulting changes. Task times include tool calls. Q4 ran the task with thinking off. A and B used high thinking. Both A and B passed image input and live requests from OpenCode and Hermes. Hermes rejected B at 32,768 context and passed at 65,536. B finished the measured task about 30% sooner than Q4.

| Profile | Thinking off | High thinking | Tool round trip | OpenCode task |
| --- | ---: | ---: | --- | ---: |
| Q4 200K | 1/3 | — | Passed | Passed · 18.42 s |
| A · NVFP4 | 0/3 | 3/3 | Passed | Passed · 17.79 s |
| B · UD-Q6_K | 2/3 | 3/3 | Passed | Passed · 12.87 s |

**Long input and concurrency.** A also returned the expected tool receipt at 500,118 input tokens, after reusing 500,094 tokens. A pair of concurrent requests, each with 9,209 input tokens, generated 768 tokens in 3.99 s (192.5 output tok/s including prefill). These are synthetic prompts. Prefill on source code or a multi-turn session can differ.

| A input tokens | Reused tokens | First token | Wall time | Markers |
| ---: | ---: | ---: | ---: | ---: |
| 199,991 | 0 | 11.34 s | 11.76 s | 3/3 |
| 500,016 | 0 | 32.75 s | 33.44 s | 3/3 |

In a separate production-profile test with a different prompt, Q4 completed a 200,000-token retrieval and tool round trip in 62.24 s, with the first token at 60.69 s.

</details>

## Hardware

Use a 32 GB Blackwell GPU for the profiles as written. Plan for 64 GB of system RAM and at least 50 GiB free for A, 55 GiB for B or 110 GiB for Basalt Q6 conversion and build files on an NVMe SSD. The original test machine had one RTX 5090, 128 GB of host RAM and two NVMe drives. The RAM and disk figures for setup are planning figures. Smaller GPUs and 64 GB hosts have no measured results in this report.

The recipe uses Python 3.11 or newer. Use Python 3.12 or newer for the current Basalt A build. Basalt uses Linux or WSL2 with CUDA 13, CMake 3.24+, Ninja and GCC 13+. In WSL, keep the Basalt checkout and weights on the Linux filesystem. For profile B, use a CUDA build from [llama.cpp b12973](https://github.com/ggml-org/llama.cpp/releases/tag/b12973). On Windows, extract the matching CUDA runtime archive beside `llama-server.exe` if the libraries are absent.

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
python recipe.py serve a --binary "$HOME/.cache/qwen4-5090/basalt-dflash2/bin/basalt"
```

**B · llama.cpp, PowerShell**

```powershell
python -m pip install huggingface_hub
python recipe.py fetch b --models E:/models/qwen4
python recipe.py serve b --models E:/models/qwen4 --binary C:/tools/llama/llama-server.exe
```

**Basalt Q6 200K, Linux or WSL2**

Run this from the repository root in Bash. The converter uses the earlier pinned checkout and removes the trailing draft layer. The serving build includes the [upstream Qwen4 patch](https://github.com/jesdga95/basalt/pull/1258).

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install huggingface_hub
export CUDACXX=/usr/local/cuda/bin/nvcc
models="$HOME/models/qwen4"
converter="$HOME/.cache/qwen4-5090/basalt"
runtime="$HOME/.cache/qwen4-5090/basalt-q6"
bash build-basalt.sh "$converter" converter
bash build-basalt.sh "$runtime" q6-basalt
python recipe.py fetch b --models "$models"
"$converter/.venv/bin/python" convert-q6.py "$converter" --models "$models"
python recipe.py serve q6-basalt --models "$models" --binary "$runtime/bin/basalt"
```

If the pinned Unsloth GGUFs are already in a Hugging Face snapshot, pass that directory to `convert-q6.py --source-dir`. Both shards and the projector must be present. The resulting pack is written to `$models/q6-basalt`.

The Linux `llama-server` binary accepts profile B. Use `reference` for the Q4 baseline. Run `python recipe.py check a` in a second terminal, replacing `a` with the active profile. Stop the foreground server with `Ctrl+C` before switching. The launcher checks its lock and ports in the current OS. If you mix Windows and WSL launchers, also check that the old server has stopped on the other side.

## Connect a client

**OpenCode 2.4.4.** Generate a profile for the running model with `python recipe.py client a opencode`. Put the JSON in an isolated OpenCode config, or merge the provider entry into your current config. Use the same local model for `model` and `small_model` if you want session titles to stay local.

To try A from Bash without editing a config file, run `OPENCODE_CONFIG_CONTENT="$(python recipe.py client a opencode)" opencode --standalone`. In PowerShell, set `$env:OPENCODE_CONFIG_CONTENT = (python recipe.py client a opencode | Out-String)` in a fresh terminal and run `opencode --standalone` there.

**Hermes Agent.** Run `hermes model`, select **Custom endpoint**, and enter the active port as `http://127.0.0.1:PORT/v1`. The model ID comes from `GET /v1/models`. `python recipe.py client a hermes` prints a matching config snippet. It uses a placeholder key for loopback. Set up a separate Hermes profile if you keep other providers. See [Hermes custom endpoints](https://hermes-agent.nousresearch.com/docs/integrations/providers).

Other OpenAI-compatible clients can use the same endpoint and model ID. If a Windows client reaches a WSL server, verify the loopback address from Windows before editing the client configuration.

**T3 Code.** Use `python recipe.py client q6-basalt opencode` to generate the OpenCode provider entry. Add it to the OpenCode configuration that T3 Code's OpenCode provider loads, then refresh providers in T3 Code and select `qwen4-precision/qwen4-35b-a3b-ud-q6-k-basalt`. To replace the old Q6 selector entry, remove `qwen4-35b-a3b-ud-q6-k` from the provider's model list and from T3 Code favorites if it is saved there.

To update NVFP4 in OpenCode or T3 Code, replace the existing `qwen4-basalt` provider entry with the output of `python recipe.py client a opencode` and refresh T3 Code providers. The model ID stays `qwen4-basalt/qwen4-35b-a3b-nvfp4`. Use `/compact` at a natural break in a long OpenCode session if needed.

## Reproduce the benchmarks

Reproduce the current 350K tool and image check with the ~a~ server running.

```sh
python benchmark.py a --long-tool 350000 --vision --output a-350k.json
```

For the earlier 200K comparison, add `--matched-200k` when serving `a-mtp` or `b`. The `q6-basalt` profile uses those limits by default. Start each server in turn and reuse the same input file.

```sh
python benchmark.py a-mtp --matched-200k fixture-200k.json --output a-200k.json
python benchmark.py q6-basalt --matched-200k fixture-200k.json --output q6-basalt-200k.json
python benchmark.py b --matched-200k fixture-200k.json --output b-200k.json
```

To connect OpenCode to the 200K test server, generate its profile with `python recipe.py client b opencode --matched-200k`. Replace `b` with `a-mtp` for Basalt or `opencode` with `hermes` for Hermes Agent.

Build the earlier profile with `bash build-basalt.sh "$HOME/.cache/qwen4-5090/basalt" a-mtp`, then fetch and serve `a-mtp` for the 500K and concurrency checks.

```sh
python benchmark.py a-mtp --parallel --long 200000 --long 500000
python benchmark.py a-mtp --long-tool 500000
python benchmark.py b
python benchmark.py reference
```

Run each command with its matching server active. The common test uses the same input text across profiles, records the server's token count and checks three reference codes. The accuracy test covers a rotation, a state machine and modular arithmetic. The tool check validates the call arguments and sends the result back with the original call ID.

For agent-assisted installation, share this repository link and specify your OS, GPU, free NVMe space, client and preferred profile. [AGENTS.md](AGENTS.md) gives the setup and verification sequence.

Pinned model revisions and hashes are in [models.json](models.json). The scripts and documents use the [MIT license](LICENSE). Model files remain subject to their source licenses. [Basalt](https://github.com/jesdga95/basalt) · [NVFP4 pack](https://huggingface.co/kaushikvira/Qwen4-35B-A3B-nvfp4-basalt) · [Unsloth GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)

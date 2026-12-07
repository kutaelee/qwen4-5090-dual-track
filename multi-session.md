# Eight Qwen4 sessions on one 96 GB Blackwell GPU

This profile was measured on one RTX PRO 6000 Blackwell Server Edition with 8 vCPUs and 64 GiB of host memory. It uses Basalt v0.7.0 (`bf55f01d0f`) and the Qwen4-35B-A3B NVFP4 mlfix-v3.0 pack with DFlash 2. [Basalt release](https://github.com/jesdga95/basalt/releases/tag/v0.7.0) · [Pinned model pack](https://huggingface.co/pierpaolo/Qwen4-35B-A3B-NVFP4-mlfix-v3.0-Basalt/tree/9d6b3b367ba376abc9ea936bf02597af9a0382ab)

Copy [the eight-slot config](assets/basalt-nvfp4-eight-slots.json), replace the `model` placeholder with the local pack path, and start Basalt with `basalt serve --config /path/to/eight-slots.json`. The measured pack's SHA-256 is `2ed7728307f48c89ff08757d7764ab9d2c4c784584138d4c64a81b715bb8f224`.

The server listens on loopback. Each slot has a 358,400-token context budget for input and output combined. INT8 KV and `kv-pool: false` give each slot a dedicated KV allocation. `ple-io: ram` keeps the PLE n-gram table in host RAM. Basalt v0.7.0 supports direct SSD reads and host RAM for that table. [Basalt concurrency](https://github.com/jesdga95/basalt/blob/v0.7.0/docs/running.md#concurrent-requests) · [Engine settings](https://github.com/jesdga95/basalt/blob/v0.7.0/docs/configuration/index.md)

## Short generation and coding tasks

| Workload | 4 concurrent | 8 concurrent | Completed |
| --- | ---: | ---: | ---: |
| Eight short requests, 12,800 total output tokens | 14.57 s | 10.78 s | 8/8 in each run |
| Eight isolated OpenCode coding tasks, including tests | 17.09 s | 15.30 s | 8/8 in each run |

The short-request test submitted eight synthetic prompts in both runs and changed the server from four slots to eight. Each request reached the 1,600-output-token cap. Aggregate wall-clock throughput rose from 878 to 1,188 output tok/s. In the OpenCode 2.4.3 test the server had eight slots throughout. The client ran the same eight tasks with a concurrency limit of four, then eight. The generated outputs varied between runs.

## Long context and headroom

Eight simultaneous requests each received 350,464–350,470 input tokens with synthetic tool-result histories. All eight returned the expected marker in 125.17 s of wall time. The per-slot limit was 358,400 tokens.

| Resource | Loaded and idle | During the eight-request run |
| --- | ---: | ---: |
| Whole-device VRAM used | 24,101 MiB | 57,755 MiB peak |
| Whole-device VRAM free | 73,212 MiB | 39,558 MiB minimum |
| Linux `MemAvailable` | 24,444 MiB | 24,074 MiB minimum |
| GPU utilization | 0% | 100% peak |
| Host CPU utilization across 8 vCPUs | | 13.7% mean |

GPU telemetry came from `nvidia-smi` and host telemetry from Linux `/proc`, sampled roughly once per second. There were 100 samples while requests were active. GPU utilization reached 100% even while VRAM had 38.6 GiB free. These figures describe the sampled workload on this hardware.

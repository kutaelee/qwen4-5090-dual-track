# Benchmark report

[Setup](README.md) · [한국어](README.ko.md) · [简体中文](README.zh-CN.md)

## Test machine

One NVIDIA GeForce RTX 5090 with 32,607 MiB reported by the driver, AMD Ryzen 9 9950X3D, 128 GB of system RAM and NVMe storage. The host ran Windows 11 Pro build 26200 with NVIDIA driver 610.88. Basalt ran in Ubuntu 26.04 under WSL2, with about 47 GiB visible to the guest. llama.cpp used the native Windows CUDA 13.5 build. The OpenCode task used 2.4.4.

## Common input

The same synthetic input was sent to each server with thinking off, seed 4831 and a 384-token generation cap. First-token latency is measured by the HTTP client. Decode throughput comes from server timing fields. Reported VRAM is the whole-device peak.

| Profile | Input tokens | First token | Decode | Wall time | VRAM peak | Markers |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Q4 200K | 9,205 | 6.44 s | 137.9 tok/s | 9.22 s | 29,060 MiB | 3/3 |
| A · NVFP4 | 9,205 | 3.42 s | 294.1 tok/s | 4.73 s | 30,448 MiB | 3/3 |
| B · UD-Q6_K | 9,205 | 2.33 s | 203.5 tok/s | 4.22 s | 31,805 MiB | 3/3 |

VRAM peaks cover each full test run, including the 500K run for A and vision for B. Basalt reported all 256 experts per layer on the GPU. On the common request A accepted 168 of 252 MTP draft tokens, and B accepted 168 of 215. B loaded all 42 layers on the GPU and mapped a 20,752 MiB PLE buffer on the CPU. Its fixed 65,536-token cache left about 802 MiB between the recorded peak and total VRAM on this machine.

The Q4 profile previously completed a separate 200,000-token retrieval and tool round trip in 62.24 seconds, with the first token at 60.69 seconds. That run used the production 200K configuration and a different prompt.

## Correctness and client check

The accuracy prompt asks for a rotation, a state-machine outcome and a modular remainder. The tool check grades both the call arguments and the final reply after returning the tool result with the matching ID. The OpenCode task takes a fresh copy of the same files for each profile and uses the same tests to grade the resulting change. Its time includes the agent's tool calls. One run per model gives a spot check.

| Profile | Thinking off | High thinking | API tool round trip | OpenCode task |
| --- | ---: | ---: | --- | --- |
| Q4 200K | 1/3 | — | Passed | Passed, 18.42 s |
| A · NVFP4 | 0/3 | 3/3 | Passed | Passed, 17.79 s |
| B · UD-Q6_K | 2/3 | 3/3 | Passed | Passed, 12.87 s |

Both new profiles passed image input and live requests from OpenCode and Hermes. Hermes rejected B at 32,768 context because it requires at least 64,000 tokens. The published B profile uses the successful 65,536 setting. The coding trial ran with high thinking on A and B and thinking off on Q4. B completed this instance 30% sooner than Q4. The single trial does not establish a general coding speed or accuracy ranking.

## Long input and concurrency

| NVFP4 input | Reused tokens | First token | Wall time | Markers |
| ---: | ---: | ---: | ---: | ---: |
| 199,991 | 0 | 11.34 s | 11.76 s | 3/3 |
| 500,016 | 0 | 32.75 s | 33.44 s | 3/3 |

A separate high-thinking turn started at 500,001 tokens with an empty cache. All three markers appeared in the tool arguments. The tool result returned with the matching call ID, and the model gave the expected receipt at 500,118 input tokens. The follow-up reused 500,094 tokens. The two HTTP calls took 34.60 seconds in total.

Two simultaneous requests generated 768 tokens in 3.99 seconds, or 192.5 output tokens per second including prefill. Those requests used 9,209 input tokens each. A repeated-word synthetic prompt can prefill differently from a codebase or a multi-turn agent session.

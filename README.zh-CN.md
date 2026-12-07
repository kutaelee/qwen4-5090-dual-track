# 在单张 RTX 5090 上运行 Qwen4-35B-A3B

[English](README.md) · [한국어](README.ko.md) · [日本語](README.ja.md) · [测试结果](#测试结果) · [启动服务](#启动服务)

在本机运行 Qwen4，通过 OpenAI 兼容接口接入 OpenCode、T3 Code 或 Hermes。Basalt NVFP4 支持长输入、图像和工具调用。Basalt UD-Q6_K 用于 200,000 token 的文本输入和工具调用。每次只运行一个推理服务。

| 配置 | 运行方式 | 上下文总长度 | 端口 | 下载大小 |
| --- | --- | ---: | ---: | ---: |
| `a` | Basalt NVFP4、int8 KV、DFlash 2 | 368,640 | 8093 | 32.0 GiB |
| `q6-basalt` | Basalt UD-Q6_K、INT8 弹性 KV、纯文本 | 204,800 | 8094 | 48.3 GiB，转换文件另占 48.6 GiB |
| `b` | llama.cpp UD-Q6_K、FP16 KV、MTP 1 | 65,536 | 8094 | 48.3 GiB |
| `reference` | llama.cpp UD-Q4_K_XL、FP16 KV | 204,800 | 8091 | 33.7 GiB |

上下文总长度包含输入和输出。A 使用单槽位，OpenCode 的输入和输出上限分别为 350,000 和 16,384 token。原先 524,288 token、四槽位的配置保留为 `a-mtp`。

## 测试结果

[单张 96 GB Blackwell GPU 的八会话配置](multi-session.md)提供 Basalt 设置、完成时间和资源余量实测数据。

### NVFP4 DFlash 2 的 350K 测试

![同一项 OpenCode 任务的耗时](assets/benchmark-dflash2.svg)

单张 RTX 5090 在未命中缓存的情况下，通过了 **349,996 token** 的工具测试。模型找到了三个标记，并在收到工具结果后返回正确回执。随后在同一对话中加入图像，**350,232 token** 的请求也通过了。首 token 延迟为 **12.11 秒**，预填充平均 **29,690 tok/s**，整卡显存峰值为 **27,019 MiB**。OpenCode 2.4.4 使用每种配置各执行一次相同的编码任务，两次均通过测试和工具检查。旧配置关闭了推测解码，本次同时更新了模型包、引擎和服务设置。 [测量数据](assets/nvfp4-dflash2-350k.json)

下方的 200K、500K 和四槽位结果来自旧版 NVFP4 模型包。复现时使用 `a-mtp`。

### 200,000 token 工具调用往返

![三种配置的 200K 首 token 延迟及工具调用往返耗时](assets/benchmark-200k.svg)

| 配置 | 首 token | 冷缓存预填充 | 后续回复生成 | 工具往返 | 显存峰值 | 标记和工具 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| A · NVFP4，int8 KV | 12.36 秒 | 16,455.8 tok/s | 242.1 tok/s | 14.33 秒 | 23,483 MiB | 3/3 · 通过 |
| Basalt · UD-Q6_K，INT8 弹性 KV | 14.53 秒 | 13,968.3 tok/s | 216.9 tok/s | 16.76 秒 | 30,049 MiB | 3/3 · 通过 |
| B · UD-Q6_K，Q8_0 KV | 94.43 秒 | 2,122.6 tok/s | 68.9 tok/s | 100.94 秒 | 29,970 MiB | 3/3 · 通过 |

三个配置均使用单槽位、204,800 token 上下文，并关闭思考和推测解码。套用聊天模板后，200,000 token 提示词逐字节相同。首次请求未命中缓存，生成了 54 token 的工具调用，参数中包含三个标记。后续请求复用了 200,053 token，返回了正确的回执，并达到 384 token 的输出上限。生成速度取自后续回复。显存为各次测试期间的整卡峰值。

B 将 PLE 表、视觉编码器以及第 37 至 39 层的路由专家放在 CPU。GPU 上的注意力 K/V 占 2,125 MiB，索引器另占 531.25 MiB。Q8_0 配置相同、所有专家留在 GPU 时，启动阶段占用 31,369 MiB。标准 `b` 配置的上下文上限为 65,536 token。下文 Q4 的 62.24 秒来自另一条提示词。

Basalt Q6 再次通过 200,000 token 测试，后续回复为 241.0 tok/s。对服务进程树采样 17 次，PSS 合计从请求前的 **27.47 GiB** 升至峰值 **27.63 GiB**。

在相同的 204,800 token 服务上限下，OpenCode 2.4.4 用 `high` 思考级别单独运行短编程任务。A 用时 **16.62 秒**，Basalt Q6 用时 **17.35 秒**，llama.cpp Q6 用时 **32.39 秒**。三组均通过测试和工具调用检查，每组各测一次。

### 9,205 token 输入与 OpenCode 任务

![Q4 200K、Basalt NVFP4 和 llama.cpp UD-Q6_K 的生成速度及 OpenCode 任务耗时](assets/benchmark.svg)

A 在没有复用缓存的情况下，用 **33.44 秒**找回了 **500,016 个输入 token** 中的全部三个标记。另一次 **500,001 token 的工具调用往返耗时 34.60 秒**。三个配置都通过了同一项 OpenCode 任务，每个配置测试一次。

<details>
<summary>完整数据和测试条件</summary>

**测试环境。** RTX 5090（驱动报告 32,607 MiB）、Ryzen 9 9950X3D、128 GB 内存和 NVMe SSD。系统为 Windows 11 Pro build 26200，驱动版本为 610.88。Basalt 运行在 WSL2 的 Ubuntu 26.04 中，虚拟机可用内存约为 47 GiB。llama.cpp 使用 Windows CUDA 13.5 构建。编码任务使用 OpenCode 2.4.4。

复现旧版 500K 和并发测试时，先运行 `bash build-basalt.sh "$HOME/.cache/qwen4-5090/basalt" a-mtp`，再下载 `a-mtp` 模型包并按默认设置启动。

| 配置 | 首 token | 生成速度 | 总耗时 | 显存峰值 | 标记 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Q4 200K | 6.44 秒 | 137.9 tok/s | 9.22 秒 | 29,060 MiB | 3/3 |
| A · NVFP4 | 3.42 秒 | 294.1 tok/s | 4.73 秒 | 30,448 MiB | 3/3 |
| B · UD-Q6_K | 2.33 秒 | 203.5 tok/s | 4.22 秒 | 31,805 MiB | 3/3 |

A 每层的 256 个专家都在 GPU 上，接受了 252 个 MTP 草稿 token 中的 168 个。B 的 42 层均在 GPU 上，20,752 MiB 的 PLE 缓冲区映射在 CPU 侧。B 接受了 215 个草稿 token 中的 168 个，显存峰值比整卡容量低 802 MiB。

**准确性与客户端。** 测试题涵盖坐标旋转、状态机和取模运算。工具测试检查参数，并用原来的调用 ID 回传结果，再检查最终答复。OpenCode 每次使用相同的初始文件和验收测试，耗时包含工具调用。Q4 关闭思考，A 和 B 使用高强度思考。A 和 B 均通过了图像输入及 OpenCode、Hermes 的实际请求。Hermes 拒绝了 B 的 32,768 token 设置，在 65,536 token 下通过。此项编码任务中，B 比 Q4 快约 30%。

| 配置 | 关闭思考 | 高强度思考 | 工具调用往返 | OpenCode 任务 |
| --- | ---: | ---: | --- | ---: |
| Q4 200K | 1/3 | — | 通过 | 通过 · 18.42 秒 |
| A · NVFP4 | 0/3 | 3/3 | 通过 | 通过 · 17.79 秒 |
| B · UD-Q6_K | 2/3 | 3/3 | 通过 | 通过 · 12.87 秒 |

**长输入与并发。** 回传工具结果后，A 在总计 500,118 个输入 token 时给出正确答复，复用了 500,094 个 token。两个各含 9,209 个输入 token 的并发请求在 3.99 秒内生成了 768 个 token，计入预填充时为 192.5 tok/s。这里使用的是合成输入，代码和多轮对话的预填充耗时可能不同。

| A 输入 token | 复用 token | 首 token | 总耗时 | 标记 |
| ---: | ---: | ---: | ---: | ---: |
| 199,991 | 0 | 11.34 秒 | 11.76 秒 | 3/3 |
| 500,016 | 0 | 32.75 秒 | 33.44 秒 | 3/3 |

在另一次使用不同提示词的测试中，Q4 的 200,000 token 配置完成检索和工具调用往返耗时 62.24 秒，首 token 延迟为 60.69 秒。

</details>

## 硬件和软件

直接使用这套配置时，请准备一张 32 GB 显存的 Blackwell GPU。建议按 64 GB 系统内存规划。NVMe 可用空间为 A 预留 50 GiB、B 预留 55 GiB，两套配置连同构建文件共预留 110 GiB。测试机配有一张 RTX 5090、128 GB 内存和两块 NVMe SSD。64 GB 内存和更小显存的设备没有实测数据。

需要 Python 3.11 或更高版本。Basalt 在 Linux 或 WSL2 中构建，需要 CUDA 13、CMake 3.24+、Ninja 和 GCC 13+。在 WSL 中，请将 Basalt 源码和模型放在 Linux 文件系统。B 使用 [llama.cpp b12973](https://github.com/ggml-org/llama.cpp/releases/tag/b12973) 的 CUDA 构建。如果 Windows 上缺少 CUDA 运行库，将同一版本的运行库压缩包解压到 `llama-server.exe` 所在目录。

## 启动服务

安装 Basalt Q6 200K 时，使用[英文 README 中的构建与转换命令](README.md#start-a-server)。用 `b` 下载 Unsloth GGUF 原始文件，转换结果放入模型目录的 `q6-basalt` 子目录。预留 110 GiB NVMe 空间用于原始文件、转换文件和构建。

克隆仓库后，在仓库根目录执行下面的命令。`fetch` 只下载所选配置的文件，并校验 SHA-256。若用 `--models` 指定模型目录，下载和启动时都要使用同一个路径。

**A · Basalt，Linux 或 WSL2**

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install huggingface_hub
export CUDACXX=/usr/local/cuda/bin/nvcc
bash build-basalt.sh
python recipe.py fetch a
python recipe.py serve a --binary "$HOME/.cache/qwen4-5090/basalt-dflash2/bin/basalt"
```

**B · llama.cpp，PowerShell**

```powershell
python -m pip install huggingface_hub
python recipe.py fetch b --models E:/models/qwen4
python recipe.py serve b --models E:/models/qwen4 --binary C:/tools/llama/llama-server.exe
```

Linux 版 `llama-server` 也能使用 B 配置。运行 Q4 对照组时，把 `b` 换成 `reference`。另开终端运行 `python recipe.py check a`，把 `a` 换成当前配置，检查文本生成和工具调用。切换配置前用 `Ctrl+C` 停止当前服务。若分别在 Windows 和 WSL 中启动，请确认另一侧的服务也已退出。

## 接入客户端

在 T3 Code 中使用 Q6 200K 时，运行 `python recipe.py client q6-basalt opencode` 生成提供方配置，将其添加到 T3 Code 所用的 OpenCode 配置。刷新提供方列表后，选择 `qwen4-precision/qwen4-35b-a3b-ud-q6-k-basalt`。

**OpenCode 2.4.4。** 运行 `python recipe.py client a opencode` 生成配置。可以保存为独立配置，也可以只将其中的提供方合并到现有配置。若会话标题也要在本地生成，将 `model` 和 `small_model` 指向同一个本地模型。

在 Bash 中，可以运行 `OPENCODE_CONFIG_CONTENT="$(python recipe.py client a opencode)" opencode --standalone` 试用 A，无需修改配置文件。在 PowerShell 中，先在新终端执行 `$env:OPENCODE_CONFIG_CONTENT = (python recipe.py client a opencode | Out-String)`，再在同一个终端运行 `opencode --standalone`。

**Hermes Agent。** 运行 `hermes model`，选择 **Custom endpoint**，输入 `http://127.0.0.1:端口/v1`，模型 ID 取自 `/v1/models`。`python recipe.py client a hermes` 会生成对应的配置片段。如果还使用其他提供方，为本地模型单独建一个 Hermes 配置。[Hermes 接入说明](https://hermes-agent.nousresearch.com/docs/integrations/providers)

其他 OpenAI 兼容客户端也可以使用同一接口地址和模型 ID。Windows 客户端连接 WSL 服务时，先在 Windows 侧确认环回地址可以访问。

更新 NVFP4 时，用 `python recipe.py client a opencode` 生成配置，替换原来的 `qwen4-basalt` 项，再刷新 T3 Code 的提供方列表。模型 ID 为 `qwen4-basalt/qwen4-35b-a3b-nvfp4`。OpenCode 对话变长后，可以在一个任务阶段结束时用 `/compact` 进行摘要。

## 复现测试

启动 ~a~ 后，运行下面的命令验证 350K 的工具调用和图像输入。

```sh
python benchmark.py a --long-tool 350000 --vision --output a-350k.json
```

复现旧版 200K 对照测试时，启动 `a-mtp` 或 `b` 时加上 `--matched-200k`。`q6-basalt` 默认使用这套限制。依次运行各服务，并使用同一个输入文件。

```sh
python benchmark.py a-mtp --matched-200k fixture-200k.json --output a-200k.json
python benchmark.py b --matched-200k fixture-200k.json --output b-200k.json
```

要将 OpenCode 接入 200K 测试服务，运行 `python recipe.py client b opencode --matched-200k` 生成配置。使用 Basalt 时将 `b` 改成 `a-mtp`，使用 Hermes Agent 时将 `opencode` 改成 `hermes`。

短输入测试和 A 的 500K 测试使用默认服务配置。

```sh
python benchmark.py a-mtp --parallel --long 200000 --long 500000
python benchmark.py a-mtp --long-tool 500000
python benchmark.py b
python benchmark.py reference
```

逐个启动对应服务，然后运行测试。公共测试使用同一段输入，记录服务返回的 token 数，并检查三个标记是否找回。准确性测试涵盖坐标旋转、状态机和取模运算。工具测试检查参数，并用原来的调用 ID 回传结果。

让代理代为安装时，提供本仓库链接、操作系统、GPU、NVMe 剩余空间，以及所选客户端和配置。[AGENTS.md](AGENTS.md) 写明了安装和验证步骤。

模型版本与校验值见 [models.json](models.json)。脚本和文档使用 [MIT 许可证](LICENSE)，模型文件遵循各自的分发许可证。[Basalt](https://github.com/jesdga95/basalt) · [NVFP4 模型包](https://huggingface.co/kaushikvira/Qwen4-35B-A3B-nvfp4-basalt) · [Unsloth GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)

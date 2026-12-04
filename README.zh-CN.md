# 在单张 RTX 5090 上运行 Qwen4-35B-A3B

[English](README.md) · [한국어](README.ko.md) · [测试结果](benchmarks.md)

在本机运行 Qwen4，再通过 OpenAI 兼容接口接入 OpenCode、Hermes 或其他客户端。长输入和并发请求用 Basalt NVFP4，核对数学、坐标变换或状态机的结果时用 llama.cpp UD-Q6_K。两个配置都启用了图像输入和工具调用。每次只运行一个推理服务。

| 配置 | 运行方式 | 上下文总长度 | 端口 | 下载大小 |
| --- | --- | ---: | ---: | ---: |
| `a` | Basalt NVFP4、int8 KV、MTP 8 | 524,288 | 8093 | 42.3 GiB |
| `b` | llama.cpp UD-Q6_K、FP16 KV、MTP 1 | 65,536 | 8094 | 48.3 GiB |
| `reference` | llama.cpp UD-Q4_K_XL、FP16 KV | 204,800 | 8091 | 33.7 GiB |

上下文总长度包含输入和输出。A 使用共享 KV 池，最多同时处理四个请求。B 使用固定大小的 KV 缓存，并在 CPU 侧映射 PLE 表。B 的上下文满足 Hermes Agent 至少 64,000 token 的要求。实测输入长度和验证结果见[测试报告](benchmarks.md)。

实测中，A 在未复用缓存的情况下，用 33.44 秒找回了 500,016 个输入 token 中的全部三个标记。

## 硬件和软件

直接使用这套配置时，请准备一张 32 GB 显存的 Blackwell GPU。建议按 64 GB 系统内存规划。NVMe 可用空间为 A 预留 50 GiB、B 预留 55 GiB，两套配置连同构建文件共预留 110 GiB。测试机配有一张 RTX 5090、128 GB 内存和两块 NVMe SSD。64 GB 内存和更小显存的设备没有实测数据。

需要 Python 3.11 或更高版本。Basalt 在 Linux 或 WSL2 中构建，需要 CUDA 13、CMake 3.24+、Ninja 和 GCC 13+。在 WSL 中，请将 Basalt 源码和模型放在 Linux 文件系统。B 使用 [llama.cpp b12973](https://github.com/ggml-org/llama.cpp/releases/tag/b12973) 的 CUDA 构建。如果 Windows 上缺少 CUDA 运行库，将同一版本的运行库压缩包解压到 `llama-server.exe` 所在目录。

## 启动服务

克隆仓库后，在仓库根目录执行下面的命令。`fetch` 只下载所选配置的文件，并校验 SHA-256。若用 `--models` 指定模型目录，下载和启动时都要使用同一个路径。

**A · Basalt，Linux 或 WSL2**

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install huggingface_hub
export CUDACXX=/usr/local/cuda/bin/nvcc
bash build-basalt.sh
python recipe.py fetch a
python recipe.py serve a --binary "$HOME/.cache/qwen4-5090/basalt/bin/basalt"
```

**B · llama.cpp，PowerShell**

```powershell
python -m pip install huggingface_hub
python recipe.py fetch b --models E:/models/qwen4
python recipe.py serve b --models E:/models/qwen4 --binary C:/tools/llama/llama-server.exe
```

Linux 版 `llama-server` 也能使用 B 配置。运行 Q4 对照组时，把 `b` 换成 `reference`。另开终端运行 `python recipe.py check a`，把 `a` 换成当前配置，检查文本生成和工具调用。切换配置前用 `Ctrl+C` 停止当前服务。若分别在 Windows 和 WSL 中启动，请确认另一侧的服务也已退出。

## 接入客户端

**OpenCode 2.4.4。** 运行 `python recipe.py client a opencode` 生成配置。可以保存为独立配置，也可以只将其中的提供方合并到现有配置。若会话标题也要在本地生成，将 `model` 和 `small_model` 指向同一个本地模型。

在 Bash 中，可以运行 `OPENCODE_CONFIG_CONTENT="$(python recipe.py client a opencode)" opencode --standalone` 试用 A，无需修改配置文件。在 PowerShell 中，先在新终端执行 `$env:OPENCODE_CONFIG_CONTENT = (python recipe.py client a opencode | Out-String)`，再在同一个终端运行 `opencode --standalone`。

**Hermes Agent。** 运行 `hermes model`，选择 **Custom endpoint**，输入 `http://127.0.0.1:端口/v1`，模型 ID 取自 `/v1/models`。`python recipe.py client a hermes` 会生成对应的配置片段。如果还使用其他提供方，为本地模型单独建一个 Hermes 配置。[Hermes 接入说明](https://hermes-agent.nousresearch.com/docs/integrations/providers)

其他 OpenAI 兼容客户端也可以使用同一接口地址和模型 ID。Windows 客户端连接 WSL 服务时，先在 Windows 侧确认环回地址可以访问。

## 复现测试

```sh
python benchmark.py a --parallel --long 200000 --long 500000
python benchmark.py a --long-tool 500000
python benchmark.py b
python benchmark.py reference
```

逐个启动对应服务，然后运行测试。公共测试使用同一段输入，记录服务返回的 token 数，并检查三个标记是否找回。准确性测试涵盖坐标旋转、状态机和取模运算。工具测试检查参数，并用原来的调用 ID 回传结果。

让代理代为安装时，提供本仓库链接、操作系统、GPU、NVMe 剩余空间，以及所选客户端和配置。[AGENTS.md](AGENTS.md) 写明了安装和验证步骤。

模型版本与校验值见 [models.json](models.json)。脚本和文档使用 [MIT 许可证](LICENSE)，模型文件遵循各自的分发许可证。[Basalt](https://github.com/jesdga95/basalt) · [NVFP4 模型包](https://huggingface.co/kaushikvira/Qwen4-35B-A3B-nvfp4-basalt) · [Unsloth GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)

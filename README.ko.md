# RTX 5090 한 장에서 실행하는 Qwen4-35B-A3B

[English](README.md) · [简体中文](README.zh-CN.md) · [벤치마크](benchmarks.md)

Qwen4를 로컬에서 실행하고 OpenCode, Hermes 또는 OpenAI 호환 클라이언트에 연결한다. 긴 입력·병렬 요청에는 Basalt NVFP4를, 수학이나 상태 전이처럼 답을 다시 확인할 때는 llama.cpp UD-Q6_K를 쓴다. 두 프로필 모두 이미지와 도구 호출을 지원하도록 구성했다. 서버는 한 번에 하나만 실행한다.

| 프로필 | 구성 | 전체 컨텍스트 | 포트 | 다운로드 |
| --- | --- | ---: | ---: | ---: |
| `a` | Basalt NVFP4, int8 KV, MTP 8 | 524,288 | 8093 | 42.3 GiB |
| `b` | llama.cpp UD-Q6_K, FP16 KV, MTP 1 | 65,536 | 8094 | 48.3 GiB |
| `reference` | llama.cpp UD-Q4_K_XL, FP16 KV | 204,800 | 8091 | 33.7 GiB |

컨텍스트는 입력과 출력의 합계다. A는 공유 KV 풀에서 요청을 최대 4개 처리한다. B는 고정 KV 캐시를 사용하며 PLE 테이블은 CPU에서 메모리 매핑한다. B의 컨텍스트는 Hermes Agent의 최소 요구치 64,000토큰을 충족한다. 실제 입력 길이와 검증 결과는 [벤치마크](benchmarks.md)에 있다.

테스트에서 A는 캐시를 재사용하지 않고 500,016토큰 입력의 표식 세 개를 33.44초에 모두 찾아냈다.

## 필요한 환경

설정 그대로 실행하려면 32 GB Blackwell GPU를 준비한다. 시스템 RAM은 64 GB를 기준으로 잡고, NVMe 여유 공간은 A 50 GiB, B 55 GiB, 두 트랙과 빌드 파일을 함께 두면 110 GiB를 확보한다. 테스트는 RTX 5090 한 장, RAM 128 GB, NVMe SSD 두 개를 장착한 PC에서 했다. 64 GB RAM이나 더 작은 GPU에서는 실측하지 않았다.

Python 3.11 이상이 필요하다. Basalt는 Linux 또는 WSL2에서 CUDA 13, CMake 3.24 이상, Ninja, GCC 13 이상으로 빌드한다. WSL에서는 소스와 모델을 Linux 파일시스템에 둔다. B는 [llama.cpp b12973](https://github.com/ggml-org/llama.cpp/releases/tag/b12973)의 CUDA 빌드를 사용한다. Windows에서 CUDA 라이브러리가 없다면 같은 릴리스의 런타임 압축 파일도 `llama-server.exe` 옆에 푼다.

## 서버 기동

저장소를 받은 뒤 루트에서 실행한다. `fetch`는 선택한 모델만 내려받고 SHA-256을 검증한다. 모델 디렉터리를 지정할 때는 `fetch`와 `serve`에 같은 `--models` 경로를 넘긴다.

**A · Basalt, Linux 또는 WSL2**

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

Linux용 `llama-server`에도 B 설정을 쓸 수 있다. Q4 대조군은 `b` 대신 `reference`를 지정한다. 별도 터미널에서 `python recipe.py check a`를 실행해 텍스트와 도구 호출을 확인한다. `a`는 실행한 프로필로 바꾼다. 전환할 때는 먼저 기존 서버를 `Ctrl+C`로 정지한다. Windows와 WSL에서 따로 실행한다면 양쪽에서 기존 서버가 종료됐는지 확인한다.

## OpenCode와 Hermes 연결

**OpenCode 2.4.4.** `python recipe.py client a opencode`로 설정을 출력한다. 별도 OpenCode 프로필에 저장하거나, 기존 설정에 해당 제공자만 추가한다. 제목 생성도 로컬에서 하려면 `model`과 `small_model`에 같은 로컬 모델을 지정한다.

Bash에서 설정 파일을 편집하지 않고 A를 써 보려면 `OPENCODE_CONFIG_CONTENT="$(python recipe.py client a opencode)" opencode --standalone`을 실행한다. PowerShell에서는 새 터미널에 `$env:OPENCODE_CONFIG_CONTENT = (python recipe.py client a opencode | Out-String)`을 입력한 뒤 같은 터미널에서 `opencode --standalone`을 실행한다.

**Hermes Agent.** `hermes model`에서 **Custom endpoint**를 고른다. `http://127.0.0.1:포트/v1`과 `/v1/models`에 표시된 모델 ID를 입력한다. `python recipe.py client a hermes`로 같은 설정을 출력할 수 있다. 다른 제공자를 쓰고 있다면 로컬 모델용 프로필을 따로 둔다. [Hermes 연결 문서](https://hermes-agent.nousresearch.com/docs/integrations/providers)

다른 OpenAI 호환 클라이언트도 같은 주소와 모델 ID를 사용한다. Windows 클라이언트에서 WSL 서버로 연결할 때는 먼저 Windows 쪽에서 루프백 주소에 접근할 수 있는지 확인한다.

## 측정 재현

```sh
python benchmark.py a --parallel --long 200000 --long 500000
python benchmark.py a --long-tool 500000
python benchmark.py b
python benchmark.py reference
```

해당 서버가 실행 중일 때 명령을 하나씩 실행한다. 공통 입력에서 실제 토큰 수와 세 표식의 검색 결과를 기록한다. 좌표 회전, 상태 머신, 나머지 연산을 채점하고, 도구 인자와 결과를 원래 호출 ID로 주고받는지 확인한다.

에이전트에게 설정을 맡길 때는 이 저장소 링크와 OS, GPU, NVMe 여유 공간, 사용할 클라이언트와 프로필을 알려준다. [AGENTS.md](AGENTS.md)에 설치와 확인 순서가 있다.

모델 리비전과 해시는 [models.json](models.json)에 있다. 스크립트와 문서는 [MIT 라이선스](LICENSE)를 따르며 모델에는 각 배포처의 라이선스가 적용된다. [Basalt](https://github.com/jesdga95/basalt) · [NVFP4 팩](https://huggingface.co/kaushikvira/Qwen4-35B-A3B-nvfp4-basalt) · [Unsloth GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)

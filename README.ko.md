# RTX 5090 한 장에서 실행하는 Qwen4-35B-A3B

[English](README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [벤치마크](#벤치마크) · [서버 기동](#서버-기동)

Qwen4를 로컬에서 실행하고 OpenCode, T3 Code, Hermes에 연결한다. Basalt NVFP4는 장문 입력, 이미지, 도구 호출을 처리한다. Basalt UD-Q6_K는 200,000토큰 텍스트와 도구 호출에 쓴다. 서버는 한 번에 하나만 실행한다.

| 프로필 | 구성 | 전체 컨텍스트 | 포트 | 다운로드 |
| --- | --- | ---: | ---: | ---: |
| `a` | Basalt NVFP4, int8 KV, DFlash 2 | 368,640 | 8093 | 32.0 GiB |
| `q6-basalt` | Basalt UD-Q6_K, INT8 Elastic KV, 텍스트 | 204,800 | 8094 | 48.3 GiB, 변환 팩 48.6 GiB 별도 |
| `b` | llama.cpp UD-Q6_K, FP16 KV, MTP 1 | 65,536 | 8094 | 48.3 GiB |
| `reference` | llama.cpp UD-Q4_K_XL, FP16 KV | 204,800 | 8091 | 33.7 GiB |

컨텍스트는 입력과 출력의 합계다. A는 1슬롯이며 OpenCode의 입력 한도는 350,000토큰, 출력 한도는 16,384토큰이다. 기존 524,288 컨텍스트와 4슬롯 설정은 `a-mtp`로 실행한다.

## 벤치마크

[96 GB Blackwell GPU 한 장의 8세션 설정](multi-session.md)에서 Basalt 설정, 처리 시간, 자원 여유 실측을 확인할 수 있다.

### NVFP4 DFlash 2의 350K 실측

![같은 OpenCode 작업의 완료 시간](assets/benchmark-dflash2.svg)

RTX 5090 한 장에서 캐시 없이 **349,996토큰**을 넣어 표식 세 개와 도구 왕복을 확인했다. 같은 대화에 이미지를 추가한 **350,232토큰** 요청도 통과했다. 첫 토큰은 **12.11초**, 프리필은 평균 **29,690 tok/s**, GPU 전체 VRAM 피크는 **27,019 MiB**였다. OpenCode 2.4.4에서 같은 작업을 구성별로 한 번 실행했고, 두 번 모두 테스트와 도구 왕복을 통과했다. 이전 측정은 드래프팅을 껐으며, 이번에는 팩과 엔진, 서버 설정이 함께 바뀌었다. [측정 데이터](assets/nvfp4-dflash2-350k.json)

아래 200K·500K·4슬롯 결과는 이전 NVFP4 팩에서 측정했다. 재현에는 `a-mtp`를 쓴다.

### 200,000토큰 도구 왕복

![세 프로필의 200K 첫 토큰 지연과 도구 왕복 시간](assets/benchmark-200k.svg)

| 프로필 | 첫 토큰 | 콜드 프리필 | 후속 응답 생성 | 도구 왕복 | VRAM 피크 | 표식과 도구 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| A · NVFP4, int8 KV | 12.36초 | 16,455.8 tok/s | 242.1 tok/s | 14.33초 | 23,483 MiB | 3/3 · 통과 |
| Basalt · UD-Q6_K, INT8 Elastic KV | 14.53초 | 13,968.3 tok/s | 216.9 tok/s | 16.76초 | 30,049 MiB | 3/3 · 통과 |
| B · UD-Q6_K, Q8_0 KV | 94.43초 | 2,122.6 tok/s | 68.9 tok/s | 100.94초 | 29,970 MiB | 3/3 · 통과 |

세 서버 모두 한도 204,800토큰, 슬롯 1개로 실행하고 thinking과 추측 디코딩을 껐다. 채팅 템플릿을 적용한 200,000토큰 프롬프트가 바이트 단위까지 일치했다. 첫 요청은 캐시를 재사용하지 않았고, 세 표식을 인자로 담은 54토큰 도구 호출을 반환했다. 후속 응답은 200,053토큰을 재사용하고 올바른 영수증을 반환한 뒤 출력 한도 384토큰에 도달했다. 생성 속도는 이 후속 응답에서 측정했다. VRAM은 각 검증 중 GPU 전체 피크다.

B는 PLE 테이블, 비전 인코더, 37~39번 층의 라우팅 엑스퍼트를 CPU에 뒀다. GPU에는 어텐션 K/V 2,125 MiB와 인덱서 531.25 MiB가 잡혔다. 같은 Q8_0 설정에서 엑스퍼트를 GPU에 모두 둔 경우 기동 시 31,369 MiB를 사용했다. `b` 기본 프로필의 한도는 65,536토큰이다. 아래 Q4의 62.24초는 다른 프롬프트로 측정했다.

Basalt Q6를 다시 실행했을 때 200,000토큰 도구 왕복을 통과했고 후속 응답은 241.0 tok/s였다. 서버 프로세스의 PSS를 17번 합산해 본 결과, 요청 직전 **27.47 GiB**에서 최대 **27.63 GiB**를 기록했다.

같은 204,800토큰 서버 한도에서 OpenCode 2.4.4의 짧은 코딩 작업을 thinking `high`로 실행했다. A는 **16.62초**, Basalt Q6는 **17.35초**, llama.cpp Q6는 **32.39초**였고 모두 판정 테스트와 도구 검사를 통과했다. 각 프로필에서 1회 측정했다.

### 9,205토큰 입력과 OpenCode 작업

![Q4 200K, Basalt NVFP4, llama.cpp UD-Q6_K의 생성 속도와 OpenCode 작업 시간](assets/benchmark.svg)

A는 캐시 재사용 없이 **500,016토큰** 입력에서 표식 세 개를 **33.44초**에 찾았다. 별도의 **500,001토큰 도구 왕복은 34.60초**에 마쳤다. 세 프로필 모두 같은 OpenCode 작업을 통과했다. 작업 시간은 프로필당 1회 측정값이다.

<details>
<summary>전체 측정값과 테스트 조건</summary>

**환경.** RTX 5090(GPU 드라이버 기준 32,607 MiB), Ryzen 9 9950X3D, RAM 128 GB, NVMe SSD. Windows 11 Pro 빌드 26200과 NVIDIA 드라이버 610.88을 사용했다. Basalt는 Ubuntu 26.04 WSL2에서 실행했고 게스트 RAM은 약 47 GiB였다. llama.cpp는 Windows CUDA 13.5 빌드, 에이전트는 OpenCode 2.4.4를 사용했다.

**공통 입력.** 세 프로필에 같은 9,205토큰을 넣고 thinking OFF, 시드 4831, 출력 384토큰 한도를 적용했다. 첫 토큰은 HTTP 클라이언트에서, 생성 속도는 서버에서 측정했다. VRAM은 A의 500K, B의 이미지 입력까지 포함한 GPU 전체 최대값이다.

| 프로필 | 첫 토큰 | 생성 속도 | 전체 시간 | VRAM 최대 | 표식 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Q4 200K | 6.44초 | 137.9 tok/s | 9.22초 | 29,060 MiB | 3/3 |
| A · NVFP4 | 3.42초 | 294.1 tok/s | 4.73초 | 30,448 MiB | 3/3 |
| B · UD-Q6_K | 2.33초 | 203.5 tok/s | 4.22초 | 31,805 MiB | 3/3 |

A는 레이어당 전문가 256개를 모두 GPU에 올렸고 MTP 후보 252개 중 168개를 채택했다. B는 레이어 42개를 모두 GPU에 올리고 CPU에 PLE 버퍼 20,752 MiB를 매핑했다. MTP 후보 215개 중 168개를 채택했으며, VRAM 최대값은 드라이버가 보고한 전체 용량보다 802 MiB 낮았다.

**정답과 클라이언트.** 좌표 회전, 상태 전이, 나머지 연산을 채점했다. 도구 테스트는 호출 인자와 같은 호출 ID로 결과를 돌려준 뒤의 답변을 확인했다. OpenCode는 같은 초기 파일과 판정 테스트를 썼다. 소요 시간에는 도구 호출이 포함되며 Q4는 thinking OFF, A와 B는 high로 실행했다. A와 B는 이미지 입력과 OpenCode·Hermes 요청을 통과했다. Hermes에서 B는 32,768토큰으로 시작할 수 없었고 65,536토큰 설정으로 통과했다. 이번 작업에서 B는 Q4보다 약 30% 빨랐다.

| 프로필 | Thinking OFF | High | 도구 왕복 | OpenCode 작업 |
| --- | ---: | ---: | --- | ---: |
| Q4 200K | 1/3 | — | 통과 | 통과 · 18.42초 |
| A · NVFP4 | 0/3 | 3/3 | 통과 | 통과 · 17.79초 |
| B · UD-Q6_K | 2/3 | 3/3 | 통과 | 통과 · 12.87초 |

**장문과 병렬 요청.** A는 도구 호출 후 500,094토큰을 재사용했고, 총 500,118토큰 시점에 도구 결과를 올바르게 답했다. 9,209토큰 요청 두 개를 동시에 보냈을 때는 3.99초에 768토큰을 생성했다. 입력 처리를 포함하면 192.5 tok/s다. 합성 입력을 사용했으므로 실제 코드나 여러 턴의 대화에서는 입력 처리 시간이 달라질 수 있다.

| A 입력 토큰 | 재사용 토큰 | 첫 토큰 | 전체 시간 | 표식 |
| ---: | ---: | ---: | ---: | ---: |
| 199,991 | 0 | 11.34초 | 11.76초 | 3/3 |
| 500,016 | 0 | 32.75초 | 33.44초 | 3/3 |

Q4 운영 프로필은 다른 프롬프트로 진행한 별도 200,000토큰 검색·도구 왕복에서 62.24초를 기록했다. 첫 토큰은 60.69초였다.

</details>

## 필요한 환경

설정 그대로 실행하려면 32 GB Blackwell GPU를 준비한다. 시스템 RAM은 64 GB를 기준으로 잡고, NVMe 여유 공간은 A 50 GiB, B 55 GiB, 두 트랙과 빌드 파일을 함께 두면 110 GiB를 확보한다. 테스트는 RTX 5090 한 장, RAM 128 GB, NVMe SSD 두 개를 장착한 PC에서 했다. 64 GB RAM이나 더 작은 GPU에서는 실측하지 않았다.

Python 3.11 이상이 필요하다. Basalt는 Linux 또는 WSL2에서 CUDA 13, CMake 3.24 이상, Ninja, GCC 13 이상으로 빌드한다. WSL에서는 소스와 모델을 Linux 파일시스템에 둔다. B는 [llama.cpp b12973](https://github.com/ggml-org/llama.cpp/releases/tag/b12973)의 CUDA 빌드를 사용한다. Windows에서 CUDA 라이브러리가 없다면 같은 릴리스의 런타임 압축 파일도 `llama-server.exe` 옆에 푼다.

## 서버 기동

Basalt Q6 200K는 [영문 README의 빌드·변환 명령](README.md#start-a-server)으로 설치한다. Unsloth GGUF 원본은 `b`로 받으며, 변환한 팩은 모델 경로의 `q6-basalt`에 둔다. 원본과 변환 팩, 빌드 파일을 합해 NVMe 여유 공간 110 GiB를 권장한다.

저장소를 받은 뒤 루트에서 실행한다. `fetch`는 선택한 모델만 내려받고 SHA-256을 검증한다. 모델 디렉터리를 지정할 때는 `fetch`와 `serve`에 같은 `--models` 경로를 넘긴다.

**A · Basalt, Linux 또는 WSL2**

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

Linux용 `llama-server`에도 B 설정을 쓸 수 있다. Q4 대조군은 `b` 대신 `reference`를 지정한다. 별도 터미널에서 `python recipe.py check a`를 실행해 텍스트와 도구 호출을 확인한다. `a`는 실행한 프로필로 바꾼다. 전환할 때는 먼저 기존 서버를 `Ctrl+C`로 정지한다. Windows와 WSL에서 따로 실행한다면 양쪽에서 기존 서버가 종료됐는지 확인한다.

## OpenCode와 Hermes 연결

T3 Code에서 Q6 200K를 쓰려면 `python recipe.py client q6-basalt opencode`로 만든 제공자 항목을 T3 Code의 OpenCode가 읽는 설정에 추가한다. 제공자 목록을 새로고침한 뒤 `qwen4-precision/qwen4-35b-a3b-ud-q6-k-basalt`를 선택한다.

**OpenCode 2.4.4.** `python recipe.py client a opencode`로 설정을 출력한다. 별도 OpenCode 프로필에 저장하거나, 기존 설정에 해당 제공자만 추가한다. 제목 생성도 로컬에서 하려면 `model`과 `small_model`에 같은 로컬 모델을 지정한다.

Bash에서 설정 파일을 편집하지 않고 A를 써 보려면 `OPENCODE_CONFIG_CONTENT="$(python recipe.py client a opencode)" opencode --standalone`을 실행한다. PowerShell에서는 새 터미널에 `$env:OPENCODE_CONFIG_CONTENT = (python recipe.py client a opencode | Out-String)`을 입력한 뒤 같은 터미널에서 `opencode --standalone`을 실행한다.

**Hermes Agent.** `hermes model`에서 **Custom endpoint**를 고른다. `http://127.0.0.1:포트/v1`과 `/v1/models`에 표시된 모델 ID를 입력한다. `python recipe.py client a hermes`로 같은 설정을 출력할 수 있다. 다른 제공자를 쓰고 있다면 로컬 모델용 프로필을 따로 둔다. [Hermes 연결 문서](https://hermes-agent.nousresearch.com/docs/integrations/providers)

다른 OpenAI 호환 클라이언트도 같은 주소와 모델 ID를 사용한다. Windows 클라이언트에서 WSL 서버로 연결할 때는 먼저 Windows 쪽에서 루프백 주소에 접근할 수 있는지 확인한다.

기존 NVFP4를 갱신할 때는 `python recipe.py client a opencode`로 만든 `qwen4-basalt` 항목을 적용하고 T3 Code 제공자 목록을 새로고침한다. 모델 ID는 `qwen4-basalt/qwen4-35b-a3b-nvfp4`다. OpenCode에서 대화가 길어지면 작업이 구분되는 지점에서 `/compact`로 요약할 수 있다.

## 측정 재현

현재 350K 도구·이미지 검증은 ~a~ 서버를 띄운 뒤 실행한다.

```sh
python benchmark.py a --long-tool 350000 --vision --output a-350k.json
```

이전 200K 비교를 재현하려면 `a-mtp`나 `b`를 띄울 때 `--matched-200k`를 붙인다. `q6-basalt`는 기본값으로 그 한도를 사용한다. 각 서버를 차례대로 기동하고 같은 입력 파일을 넘긴다.

```sh
python benchmark.py a-mtp --matched-200k fixture-200k.json --output a-200k.json
python benchmark.py b --matched-200k fixture-200k.json --output b-200k.json
```

200K 테스트 서버에 OpenCode를 연결할 때는 `python recipe.py client b opencode --matched-200k`로 설정을 출력한다. Basalt를 쓸 때는 `b`를 `a-mtp`로, Hermes Agent를 쓸 때는 `opencode`를 `hermes`로 바꾼다.

이전 500K와 동시 요청 측정은 `bash build-basalt.sh "$HOME/.cache/qwen4-5090/basalt" a-mtp`로 빌드한 뒤 `a-mtp` 팩을 받아 기본 설정으로 실행한다.

```sh
python benchmark.py a-mtp --parallel --long 200000 --long 500000
python benchmark.py a-mtp --long-tool 500000
python benchmark.py b
python benchmark.py reference
```

해당 서버가 실행 중일 때 명령을 하나씩 실행한다. 공통 입력에서 실제 토큰 수와 세 표식의 검색 결과를 기록한다. 좌표 회전, 상태 머신, 나머지 연산을 채점하고, 도구 인자와 결과를 원래 호출 ID로 주고받는지 확인한다.

에이전트에게 설정을 맡길 때는 이 저장소 링크와 OS, GPU, NVMe 여유 공간, 사용할 클라이언트와 프로필을 알려준다. [AGENTS.md](AGENTS.md)에 설치와 확인 순서가 있다.

모델 리비전과 해시는 [models.json](models.json)에 있다. 스크립트와 문서는 [MIT 라이선스](LICENSE)를 따르며 모델에는 각 배포처의 라이선스가 적용된다. [Basalt](https://github.com/jesdga95/basalt) · [NVFP4 팩](https://huggingface.co/kaushikvira/Qwen4-35B-A3B-nvfp4-basalt) · [Unsloth GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)

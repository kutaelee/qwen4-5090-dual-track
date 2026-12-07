# RTX 5090 1枚で動かす Qwen4-35B-A3B

[English](README.md) · [한국어](README.ko.md) · [简体中文](README.zh-CN.md) · [ベンチマーク](#ベンチマーク) · [サーバーを起動する](#サーバーを起動する)

Qwen4をローカルで動かし、OpenAI互換APIでOpenCode、T3 Code、Hermesに接続する。Basalt NVFP4は長い入力、画像、ツール呼び出しに対応する。Basalt UD-Q6_Kは200,000トークンのテキスト入力とツール呼び出しに使う。サーバーは同時に1つだけ起動する。

| プロファイル | 構成 | コンテキスト上限 | ポート | ダウンロード容量 |
| --- | --- | ---: | ---: | ---: |
| `a` | Basalt NVFP4、int8 KV、DFlash 2 | 368,640 | 8093 | 32.0 GiB |
| `q6-basalt` | Basalt UD-Q6_K、INT8可変KV、テキスト専用 | 204,800 | 8094 | 48.3 GiB、変換後のファイルは別途48.6 GiB |
| `b` | llama.cpp UD-Q6_K、FP16 KV、MTP 1 | 65,536 | 8094 | 48.3 GiB |
| `reference` | llama.cpp UD-Q4_K_XL、FP16 KV | 204,800 | 8091 | 33.7 GiB |

コンテキスト上限には入力と出力の両方が含まれる。Aは1スロットで、OpenCodeの入力上限は350,000トークン、出力上限は16,384トークン。以前の524,288トークン、4スロットの構成は `a-mtp` で実行できる。

## ベンチマーク

[96 GB Blackwell GPU 1枚での8セッション構成](multi-session.md)に、Basaltの設定、処理時間、リソースの実測値をまとめた。

### NVFP4 DFlash 2の350K計測

![同じOpenCodeタスクの所要時間](assets/benchmark-dflash2.svg)

RTX 5090 1枚でキャッシュを使わず **349,996トークン** を入力し、3つのマーカーとツールの往復を確認した。同じ会話に画像を追加した **350,232トークン** のリクエストにも合格した。最初のトークンまで **12.11秒**、プリフィルは平均 **29,690 tok/s**、GPU全体のVRAMピークは **27,019 MiB**。OpenCode 2.4.4で同じ課題を構成ごとに1回実行し、どちらもテストとツールの確認に合格した。旧構成では投機的デコードを無効にしていた。今回はモデルパック、エンジン、サーバー設定を更新した。 [測定データ](assets/nvfp4-dflash2-350k.json)

以下の200K、500K、4スロットの結果は以前のNVFP4パックで計測した。再現には `a-mtp` を使う。

### 200,000トークンのツール呼び出しと応答

![3つのプロファイルの200K初回トークンまでの時間とツールの往復時間](assets/benchmark-200k.svg)

| プロファイル | 初回トークン | コールドプリフィル | 後続応答の生成 | ツール往復 | VRAMピーク | マーカーとツール |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| A · NVFP4、int8 KV | 12.36秒 | 16,455.8 tok/s | 242.1 tok/s | 14.33秒 | 23,483 MiB | 3/3 · 合格 |
| Basalt · UD-Q6_K、INT8可変KV | 14.53秒 | 13,968.3 tok/s | 216.9 tok/s | 16.76秒 | 30,049 MiB | 3/3 · 合格 |
| B · UD-Q6_K、Q8_0 KV | 94.43秒 | 2,122.6 tok/s | 68.9 tok/s | 100.94秒 | 29,970 MiB | 3/3 · 合格 |

3つのプロファイルはすべて1スロット、204,800トークンのコンテキストで動かし、思考と投機的デコードを無効にした。チャットテンプレート適用後の200,000トークンの入力はバイト単位で一致した。初回リクエストはキャッシュを使わず、3つのマーカーを引数に含む54トークンのツール呼び出しを返した。後続リクエストは200,053トークンを再利用し、正しい受付コードを返した後、384トークンの出力上限に達した。生成速度はこの後続応答で計測した。VRAMは各検証中のGPU全体のピーク値。

BはPLEテーブル、画像エンコーダー、37～39層のルーティング対象エキスパートをCPUに置いた。GPUではアテンションK/Vに2,125 MiB、インデクサーに531.25 MiBを使用した。同じQ8_0設定で全エキスパートをGPUに置くと、起動時に31,369 MiBを使用した。標準の `b` プロファイルは65,536トークン。下記のQ4の62.24秒は別のプロンプトでの計測値。

Basalt Q6は200,000トークンの再試験にも合格し、後続応答の生成速度は241.0 tok/sだった。サーバーのプロセスツリーを17回計測したところ、PSSの合計はリクエスト直前の **27.47 GiB** から最大 **27.63 GiB** になった。

同じ204,800トークンのサーバー上限で、OpenCode 2.4.4の短いコーディング課題を思考レベル `high` で実行した。Aは **16.62秒**、Basalt Q6は **17.35秒**、llama.cpp Q6は **32.39秒**で、いずれもテストとツール呼び出しの確認に合格した。各プロファイル1回の計測値。

### 9,205トークン入力とOpenCodeの作業

![Q4 200K、Basalt NVFP4、llama.cpp UD-Q6_Kの生成速度とOpenCodeの作業時間](assets/benchmark.svg)

Aはキャッシュを再利用せず、**500,016トークン**の入力から3つのマーカーをすべて**33.44秒**で取得した。別の**500,001トークンのツール呼び出しは、結果を返した後の応答まで34.60秒**だった。3つのプロファイルはすべて同じOpenCodeタスクに合格した。タスクの計測は各プロファイル1回ずつ行った。

<details>
<summary>全測定値とテスト条件</summary>

**テスト環境。** RTX 5090（ドライバー報告値32,607 MiB）、Ryzen 9 9950X3D、RAM 128 GB、NVMe SSD。Windows 11 Pro build 26200、NVIDIAドライバー610.88。BasaltはWSL2のUbuntu 26.04で動かし、ゲスト側のRAMは約47 GiBだった。llama.cppはWindows CUDA 13.5ビルド、エージェントはOpenCode 2.4.4を使用した。

以前の500Kおよび並列テストは、`bash build-basalt.sh "$HOME/.cache/qwen4-5090/basalt" a-mtp` でビルドし、`a-mtp` のパックをダウンロードして標準設定で実行する。

| プロファイル | 最初のトークン | 生成速度 | 総時間 | VRAMピーク | マーカー |
| --- | ---: | ---: | ---: | ---: | ---: |
| Q4 200K | 6.44秒 | 137.9 tok/s | 9.22秒 | 29,060 MiB | 3/3 |
| A · NVFP4 | 3.42秒 | 294.1 tok/s | 4.73秒 | 30,448 MiB | 3/3 |
| B · UD-Q6_K | 2.33秒 | 203.5 tok/s | 4.22秒 | 31,805 MiB | 3/3 |

Aは各層のエキスパート256個をすべてGPUに置き、MTPのドラフトトークン252個のうち168個を採用した。Bは42層すべてをGPUに置き、20,752 MiBのPLEバッファーをCPU側にマップした。ドラフトトークン215個のうち168個を採用し、VRAMのピークはGPUの総容量を802 MiB下回った。

**正答とクライアントの動作。** 座標回転、状態遷移、剰余演算の3問を採点した。ツールのテストでは引数を確認し、同じ呼び出しIDで結果を返した後の最終応答を確認した。OpenCodeは初期ファイルとテストをそろえた。所要時間にはツール呼び出しを含む。Q4は思考オフ、AとBはhighで実行した。AとBは画像入力、OpenCode、Hermesの実リクエストに対応した。Bは32,768トークンではHermesで起動できず、65,536トークンで通過した。今回のタスクでBはQ4より約30%短い時間で完了した。

| プロファイル | 思考オフ | High | ツールの往復 | OpenCodeタスク |
| --- | ---: | ---: | --- | ---: |
| Q4 200K | 1/3 | — | 合格 | 合格 · 18.42秒 |
| A · NVFP4 | 0/3 | 3/3 | 合格 | 合格 · 17.79秒 |
| B · UD-Q6_K | 2/3 | 3/3 | 合格 | 合格 · 12.87秒 |

**長い入力と並列処理。** Aはツール結果を受け取った後に500,094トークンを再利用し、総入力500,118トークンで正しい受領内容を返した。9,209トークンのリクエストを2件同時に送ると、3.99秒で合計768トークンを生成した。プリフィル込みで192.5 tok/sだった。合成入力での測定なので、ソースコードや複数ターンの会話ではプリフィルの時間が変わり得る。

| Aの入力トークン | 再利用トークン | 最初のトークン | 総時間 | マーカー |
| ---: | ---: | ---: | ---: | ---: |
| 199,991 | 0 | 11.34秒 | 11.76秒 | 3/3 |
| 500,016 | 0 | 32.75秒 | 33.44秒 | 3/3 |

別のプロンプトを使った200,000トークンのテストでは、Q4運用プロファイルが検索とツールの往復を62.24秒で完了した。最初のトークンは60.69秒で返った。

</details>

## 必要な環境

掲載の設定で動かすには、VRAM 32 GBのBlackwell GPUを用意する。システムRAMは64 GBを目安にし、NVMe SSDの空き容量はAに50 GiB、Bに55 GiBを確保する。両方のモデルとビルドファイルを置くなら110 GiBが目安。測定環境はRTX 5090 1枚、RAM 128 GB、NVMe SSD 2台。RAM 64 GBやVRAMの少ないGPUでの実測値はない。

Python 3.11以上が必要。LinuxまたはWSL2でBasaltをビルドするには、CUDA 13、CMake 3.24以上、Ninja、GCC 13以上を使う。WSLではBasaltのソースとモデルをLinuxファイルシステムに置く。Bは[llama.cpp b12973](https://github.com/ggml-org/llama.cpp/releases/tag/b12973)のCUDAビルドを使う。WindowsでCUDAライブラリが不足している場合は、同じリリースのランタイムアーカイブも `llama-server.exe` の隣に展開する。

## サーバーを起動する

Basalt Q6 200Kは[英語版READMEのビルド・変換手順](README.md#start-a-server)で導入する。UnslothのGGUFは `b` で取得し、変換後のファイルはモデル格納先の `q6-basalt` に置く。GGUFと変換後のファイル、ビルド用にNVMeの空き容量を110 GiB確保する。

リポジトリをクローンし、ルートディレクトリでコマンドを実行する。`fetch` は選んだプロファイルのファイルだけを取得し、SHA-256を検証する。モデルを別のドライブに置く場合は、`fetch` と `serve` の両方に同じ `--models` パスを指定する。

**A · Basalt、LinuxまたはWSL2**

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install huggingface_hub
export CUDACXX=/usr/local/cuda/bin/nvcc
bash build-basalt.sh
python recipe.py fetch a
python recipe.py serve a --binary "$HOME/.cache/qwen4-5090/basalt-dflash2/bin/basalt"
```

**B · llama.cpp、PowerShell**

```powershell
python -m pip install huggingface_hub
python recipe.py fetch b --models E:/models/qwen4
python recipe.py serve b --models E:/models/qwen4 --binary C:/tools/llama/llama-server.exe
```

Linux版の `llama-server` でもBの設定を使える。Q4の比較用プロファイルは `b` を `reference` に置き換える。別のターミナルで `python recipe.py check a` を実行し、テキスト生成とツール呼び出しを確認する。`a` は起動したプロファイルに合わせる。切り替える前に `Ctrl+C` で現在のサーバーを停止する。WindowsとWSLを使い分ける場合は、もう一方のサーバーも停止したことを確認する。

## クライアントを接続する

T3 CodeでQ6 200Kを使う場合は、`python recipe.py client q6-basalt opencode` で生成したプロバイダー設定をT3 Codeが使うOpenCode設定に追加する。プロバイダー一覧を更新して `qwen4-precision/qwen4-35b-a3b-ud-q6-k-basalt` を選択する。

**OpenCode 2.4.4。** `python recipe.py client a opencode` で設定を出力する。専用のOpenCodeプロファイルに保存するか、既存の設定にプロバイダーだけを追加する。セッション名の生成もローカルで行うには、`model` と `small_model` に同じローカルモデルを指定する。

Bashで設定ファイルを編集せずにAを試すには、`OPENCODE_CONFIG_CONTENT="$(python recipe.py client a opencode)" opencode --standalone` を実行する。PowerShellでは、新しいターミナルで `$env:OPENCODE_CONFIG_CONTENT = (python recipe.py client a opencode | Out-String)` を設定してから `opencode --standalone` を実行する。

**Hermes Agent。** `hermes model` で **Custom endpoint** を選び、`http://127.0.0.1:ポート/v1` と `/v1/models` に表示されたモデルIDを入力する。`python recipe.py client a hermes` で対応する設定を出力できる。別のプロバイダーも使っている場合は、ローカル用のプロファイルを分けると切り替えやすい。[Hermesの接続手順](https://hermes-agent.nousresearch.com/docs/integrations/providers)

他のOpenAI互換クライアントでも同じアドレスとモデルIDを使える。WindowsのクライアントからWSLのサーバーへ接続するときは、Windows側からループバックアドレスにアクセスできることを先に確認する。

NVFP4を更新するには、`python recipe.py client a opencode` の出力で既存の `qwen4-basalt` を更新し、T3 Codeのプロバイダー一覧を更新する。モデルIDは `qwen4-basalt/qwen4-35b-a3b-nvfp4`。OpenCodeの会話が長くなったら、作業の区切りで `/compact` を使って要約できる。

## ベンチマークを再現する

現在の350Kツール・画像テストは、~a~ のサーバーを起動してから実行する。

```sh
python benchmark.py a --long-tool 350000 --vision --output a-350k.json
```

以前の200K比較を再現するには、`a-mtp` または `b` の起動時に `--matched-200k` を付ける。`q6-basalt` は標準でこの上限を使う。サーバーを順に起動・停止し、同じ入力ファイルを使う。

```sh
python benchmark.py a-mtp --matched-200k fixture-200k.json --output a-200k.json
python benchmark.py b --matched-200k fixture-200k.json --output b-200k.json
```

OpenCodeを200Kのテストサーバーに接続するには、`python recipe.py client b opencode --matched-200k` で設定を生成する。Basaltを使う場合は `b` を `a-mtp` に、Hermes Agentを使う場合は `opencode` を `hermes` に置き換える。

短い入力のテストとAの500Kテストには、標準のサーバー設定を使用する。

```sh
python benchmark.py a-mtp --parallel --long 200000 --long 500000
python benchmark.py a-mtp --long-tool 500000
python benchmark.py b
python benchmark.py reference
```

対応するサーバーを起動してから、コマンドを1つずつ実行する。共通テストでは実際のトークン数と3つのマーカーの取得結果を記録する。正答テストでは座標回転、状態遷移、剰余を採点する。ツールのテストでは引数を検証し、元の呼び出しIDを使って結果を返す。

エージェントに設定を任せる場合は、このリポジトリのリンクとOS、GPU、NVMeの空き容量、使うクライアントとプロファイルを伝える。手順は [AGENTS.md](AGENTS.md) にある。

モデルのリビジョンとハッシュは [models.json](models.json) にある。スクリプトと文書は [MITライセンス](LICENSE)、モデルは各配布元のライセンスに従う。[Basalt](https://github.com/jesdga95/basalt) · [NVFP4パック](https://huggingface.co/kaushikvira/Qwen4-35B-A3B-nvfp4-basalt) · [Unsloth GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)

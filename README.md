<p align="center">
  <img src="assets/ue8.png" width="230" alt="ue 戴着电台耳机，身后是 FT8 瀑布图">
</p>

<p align="center">
  <img src="assets/license.svg" alt="License MIT">
  <img src="assets/mode.svg" alt="Mode FT8">
  <img src="assets/status.svg" alt="Status Experimental">
  <img src="assets/cat.svg" alt="Named after ue">
</p>

# UE8 · FT8 receiver

**Decode a 15-second WAV offline.** UE8 searches for FT8 signals, estimates their timing and frequency, then feeds soft decisions from the LDPC decoder back into GFSK demodulation. No radio connection or callsign database is needed.

**离线解码 15 秒的 WAV。** UE8 自动搜索 FT8 信号，估计时间和频率，再把 LDPC 译码器的软判决反馈给 GFSK 解调器。无需连接电台或准备呼号库。

## Try it · 快速体验

Use Python 3.10+ and a 64-bit GNU C++17 compiler with 128-bit integers. Put g++ on PATH or set CXX to its executable. Tested on Windows x64 with MinGW-w64 GCC 16.2 and Python 3.12. OpenMP is required. Also tested on Debian x86-64 with Python 3.11. Rebuild the native library when upgrading.

需要 Python 3.10 及以上版本和支持 128 位整数的 64 位 GNU C++17 编译器。将 g++ 加入 PATH，或用 CXX 指定编译器。已在 Windows x64、MinGW-w64 GCC 16.2、Python 3.12 上测试。还需要 OpenMP 支持，已在 Debian x86-64 和 Python 3.11 上测试。升级时请重新编译原生库。

```sh
python -m pip install -r requirements.txt
python build.py
python demo.py
python ue8.py demo.wav --mode rc4 --workers 4
python -m unittest
```

```text
 1500.00 Hz  DT +0.000 s  coherent  K1ABC W9XYZ EN37
```

The demo creates a synthetic file and refuses to overwrite it. For your own recordings use one UTC-aligned FT8 slot, 12 kHz mono signed 16-bit PCM. DT is in seconds relative to the nominal 0.5 s start. Each invocation reads a single file. No transmit path.

示例生成合成音频，已有同名文件时停止。自备录音请按 UTC 的 15 秒时隙对齐，使用 12 kHz 单声道有符号 16 位 PCM。DT 表示相对于槽内 0.5 秒标称起点的秒数。每次读取一个文件，仅接收。

## Compare modes · 对照解码

| Option | Receiver | 接收方式 |
|---|---|---|
| `--mode base` | Two search passes with signal subtraction | 两轮搜索，抵消已解波形 |
| `--mode joint` | Default. Adds soft feedback on remaining candidates | 默认模式，未解候选追加软反馈 |
| `--mode cq` | Also tries a standard CQ prefix without a callsign hint | 再尝试普通 CQ 前缀，不预填呼号 |
| `--mode solo` | Adds searches on the original and whitened spectra and per-tone synchronization | 独立补搜原谱、白化谱和逐音同步候选 |
| `--mode rc3` | Solo plus bounded retries, raw PCM integration and an ordinary CQ search | 在 Solo 上追加有限次重试、原始采样积分和普通 CQ 搜索 |
| `--mode rc4` | RC3 plus coherent retries for standard CQ | 在 RC3 后追加普通 CQ 相干补解 |

Use `python ue8.py demo.wav --mode cq --json` for structured output. The mode field identifies the successful branch. CQ indicates assisted decoding. Score is a search statistic, not SNR. Experimental results can include missed signals and false decodes.

用上述 JSON 命令输出结构化结果。mode 标记实际命中的分支，CQ 表示辅助解码。score 是搜索统计量，不代表信噪比。实验版本可能漏解或误报。

## RC4 · Coherent CQ · 相干补解

With `--mode rc4`, UE8 uses the sync tones and the known CQ prefix to estimate phase and frequency on up to 12 peaks. It checks the remaining 49 data symbols before appending a `cq-coherent` result. Rapid phase changes can limit the gain. The default remains `joint`.

选择 `--mode rc4` 后，UE8 对最多 12 个候选峰用同步音和已知 CQ 前缀估计相位与频率，检查剩余 49 个数据符号后再追加 `cq-coherent` 结果。相位快速变化时收益可能受限。默认模式仍为 `joint`。

[RC4 results · RC4 实测](BENCHMARKS.md)

## RC3 benchmarks · 性能对照

On an Intel Celeron J6412, four cores reduced mean decode time from **8.008 to 3.638 s** per slot (2.20×). All 741 outputs stayed in order across 1–4 cores and a shuffled run. This test reused a running receiver.

在 Intel Celeron J6412 上，四核把每槽平均耗时从 **8.008 秒降到 3.638 秒**（加速 2.20 倍）。常驻接收机在单核至四核和乱序扰动下，741 条输出及顺序完全一致。

| Complete messages, fresh process per slot · 每槽重启，完整报文 | UE8 RC3 | WSJT-X | JTDX |
|---|---:|---:|---:|
| New recording, 100 slots · 新录盲测 100 槽 | 2 | 4 | 0 |
| Development replay, 100 slots · 开发集回放 100 槽 | 595 | 540 | 521 |

The new recording yielded only six messages across all receivers. Neither UE8 message passed the tone check. The development set informed tuning, so these counts cannot rank sensitivity.

新录音中三家合计仅输出六条，UE8 两条均未通过音调复核。开发集参与过调优，两组结果都不足以给灵敏度排名。

[Methods, overlap, tone checks and timing · 方法、交集、音调复核和耗时](BENCHMARKS.md)

## RC3 / RC4 · Ordered decoding · 顺序提交

Use `--mode rc3 --workers 4` for parallel candidate search. The default is one worker. RC3 and RC4 accept two to four workers. Each worker checks candidates against a read-only spectrum. The parent rechecks hits in rank order, unpacks messages, updates callsigns and removes duplicates before subtracting signals for the next pass. Later refinement stays in the parent.

用 `--mode rc3 --workers 4` 并行搜索候选。默认单进程，RC3 和 RC4 支持指定 2 到 4 个工作进程。各进程读取同一份只读频谱。主进程按排名复核命中项、解包、更新呼号表和去重，再抵消信号进入下一轮。后续精修留在主进程。

For a stream of slots, reuse the pool to amortize startup. Run this from a script with a main guard. Process one stream per parent process because callsign tables persist there. The worker count does not set CPU affinity or limit the parent’s OpenMP threads.

连续处理多个时隙时可以复用进程池来分摊启动成本。请在脚本主入口保护下运行。呼号表在主进程中持续保留，每个主进程只处理一路音频流。工作进程数不会设置 CPU 亲和性，也不会限制主进程的 OpenMP 线程数。

```python
from scipy.io import wavfile
from ordered import OrderedSearch
from ue8 import decode

if __name__ == "__main__":
    with OrderedSearch(4) as pool:
        for path in ["demo.wav"]:
            rate, pcm = wavfile.read(path)
            if rate != 12000:
                raise ValueError("Expected 12000 Hz")
            print(decode(pcm, "rc3", executor=pool))
```

## Solo · 独立解码

Solo searches the current audio slot. Reusing the same process retains callsign mappings for unpacking. It adds CPU work and filters unresolved callsign placeholders. For a four-core host, try setting OMP_NUM_THREADS=4, OPENBLAS_NUM_THREADS=1 and GOMP_SPINCOUNT=5000 before starting Python. Omit `--mode solo` to use the default joint receiver.

Solo 搜索当前时隙音频，复用进程会保留用于解包的呼号映射。额外搜索会增加计算量，并过滤未解析的呼号占位符。四核机器可在启动 Python 前设置上述三个环境变量。省略 `--mode solo` 时仍使用默认的 joint 模式。

## RC2 · 100 consecutive HF slots · 连续 100 槽盲测

The receiver was frozen before capture. Solo ran alone on a J6412. Its output was sealed before offline comparisons on identical audio. We added a fresh-process replay after noticing that a persistent receiver remembers callsigns.

录音前冻结接收机，J6412 独立运行 Solo，封存结果后才用相同音频离线对照。发现常驻进程会记住呼号后，追加了逐槽重启复测。

| Fresh process per slot · 每槽新进程 | Complete messages · 完整报文 | Exclusive · 独有 |
|---|---:|---:|
| UE8 Solo | 546 | 27 |
| WSJT-X 3.0.2-devel STD, depth 3 | 540 | 16 |
| JTDX 159, offline harness, depth 3 | 521 | 14 |

480 messages were common to all three. Count normalized text once per slot, excluding uncertain flags and unresolved placeholders. JTDX used its bundled callsign list and three cycles. These counts measure output, not RF ground truth or sensitivity.

三者共同解出 480 条。按槽对归一化文本去重，排除疑问标记与未解析占位符。JTDX 离线入口使用随附呼号表和三轮解码。统计的是输出量，无法据此确定真实正确率或灵敏度。

Persistent Solo returned 679 complete messages. Of 133 additional messages, 121 matched a partial reference within 4 Hz and under 0.5 s with the remaining fields equal. J6412 WAV read and decode time was 4.44 s median, 7.89 s P95 and 8.55 s maximum. These timings exclude capture and resampling.

常驻 Solo 输出 679 条完整报文。新增 133 条中，121 条与对照的部分报文在其余字段一致，频差不超过 4 Hz、时差小于 0.5 秒。J6412 读 WAV 和解码用时中位数 4.44 秒，P95 为 7.89 秒，最长 8.55 秒，不含录音和重采样。

## RC1 injection tests · RC1 注入测试

| Receiver | Development 开发集 | Held out 留出集 |
|---|---:|---:|
| WSJT-X 3.0.2-devel STD | 29/36 | 15/36 |
| UE8 base | 32/36 | 22/36 |
| UE8 joint | 33/36 | 22/36 |
| UE8 cq | 36/36 | 22/36 |

Each set used 12 recorded HF slots with three synthetic signals per slot. The development set repeated CQ messages. The held-out set varied carrier, phase and timing, with 18 CQ and 18 directed messages. Feedback added no extra injected hits on that set. These small tests do not establish a sensitivity advantage in dB. Recordings are excluded, so the demo checks functionality only.

每组在 12 段 HF 实录中各混入三条合成信号。开发集重复使用 CQ，留出集改变载频、相位和时偏，含 18 条 CQ 和 18 条定向消息。反馈没有增加留出集的注入命中数。小样本无法给出以 dB 表示的灵敏度优势。未附实录，示例仅供功能验证。

## Why UE8? · 名字由来

**UE8 的 UE 来自我家的蓝猫 ue（读作 U、E），8 来自 FT8。**

ue 听猫条袋响，UE8 听噪声里的 CQ。

UE8 takes its name from my cat **ue** (pronounced “U, E”) and the 8 in FT8.
ue listens for the rustle of a treat packet. UE8 listens for a CQ buried in noise.

## Special thanks · 特别鸣谢

**ue · 首席监听官 / Chief Listening Officer** 🐾

负责在满屋噪声中识别最微弱的开袋声。误报通常发生在拆快递时。

Detects the faintest rustle of a treat packet. Occasionally mistakes a parcel for dinner.

## License · 许可

UE8 original code · UE8 原创代码 · [MIT](LICENSE)
[Third-party notices · 第三方声明](THIRD_PARTY_NOTICES.md)

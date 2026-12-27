# UE8 RC4 · Coherent CQ retries · 相干补解

Select `--mode rc4` to append a bounded search for standard CQ. No external callsign or locator hints are used. RC3 remains available.

使用 `--mode rc4` 追加普通 CQ 搜索，搜索次数有限，不输入外部呼号或网格提示。可继续选择 RC3。

## Synthetic trials · 合成测试

| Input · 输入 | Slots · 时隙 | RC3 hits · 命中 | RC4 hits · 命中 |
|---|---:|---:|---:|
| CQ A, −23 dB, development · 开发集 | 48 | 17 | 24 |
| CQ A, −23 dB, new seeds · 新种子 | 64 | 30 | 34 |
| CQ B, −23 dB, different call and locator · 另一呼号及网格 | 48 | 15 | 19 |
| Report · 信号报告, −23 dB | 24 | 8 | 8 |
| Report · 信号报告, −20 dB | 24 | 24 | 24 |

One signal per slot in white Gaussian noise, 2500 Hz reference bandwidth, random phase, time and frequency, no fading. Each run started a new process. Both modes produced three extra outputs in the 64 injected slots and one in the corresponding 64 noise-only slots. Both also produced one extra per report level. All previous rows were retained. These small trials measure specific messages under controlled conditions.

每槽一个信号，叠加高斯白噪声，参考带宽 2500 Hz，随机相位、时间和频率，无衰落。每槽重启进程。64 个新种子注入槽两版均有 3 条额外输出，对应的 64 个纯噪声槽均有 1 条误报。两个信号报告档各有 1 条额外输出，两版相同。旧输出全部保留。小样本结果仅反映所测报文及条件。

## J6412 replay · J6412 回放

We reused the 100 busy development recordings below. Each row is a separate sequential pass with a persistent receiver. Worker count and OpenMP thread limit changed together. Times include the first worker launch and exclude WAV loading. P95 uses the 95th sorted slot.

复用下文 100 个繁忙开发时隙。每行用独立常驻接收机顺序回放一遍，同时调整工作进程数和 OpenMP 线程上限。计时含首次启动工作进程，不含读取 WAV。P95 取排序后第 95 个时隙。

| Mode · 模式 | Workers · 进程 | Rows · 输出 | Mean · 均值 (s) | Median · 中位 (s) | P95 (s) | Max · 最大 (s) | <5 s |
|---|---:|---:|---:|---:|---:|---:|---:|
| RC3 | 4 | 741 | 3.6216 | 3.4918 | 5.0850 | 5.5482 | 94 |
| RC4 before SIMD feedback · 优化前 | 4 | 742 | 3.6470 | 3.5158 | 5.1043 | 5.5710 | 93 |
| RC4 | 1 | 742 | 7.7405 | 7.2926 | 12.4638 | 13.9979 | 3 |
| RC4 | 2 | 742 | 4.9718 | 4.7336 | 7.4724 | 8.2722 | 61 |
| RC4 | 3 | 742 | 4.0357 | 3.8818 | 5.7291 | 6.2797 | 89 |
| RC4 | 4 | 742 | 3.5696 | 3.4524 | 4.8729 | 5.2896 | 97 |

All four RC4 worker counts produced the same 742 rows, including order and all reported fields. The 741 RC3 rows were preserved in order within each slot. One additional CQ matched text seen in 22 other slots within 2 Hz. These recordings were used during development.

RC4 在 1 至 4 个进程下的 742 条输出逐字段、逐顺序一致。每槽保留 RC3 原有输出及顺序，共 741 条。新增 1 条 CQ，另有 22 槽在 2 Hz 范围内出现相同文本。这批实录用于开发。

# UE8 RC3 benchmarks · 性能对照

[README](README.md) · v0.1.0-rc3 · 715f26e

## Receiver comparison · 接收机对照

We froze RC3 before recording 100 consecutive 15 s slots at 14.074 MHz (USB data, 2.4 kHz passband). We resampled 48 kHz audio to mono 12 kHz signed 16-bit PCM, checked all 100 distinct WAV hashes and sealed UE8 output before running the references. No samples clipped. All three receivers returned no complete text in 94 slots.

录音前冻结 RC3。在 14.074 MHz、USB 数据模式、2.4 kHz 通带连续录制 100 个 15 秒时隙。48 kHz 音频重采样为单声道 12 kHz 有符号 16 位 PCM。核对 100 份不同 WAV 的摘要，封存 UE8 输出后再跑参考程序。未见削波，94 槽三家均无完整报文。

We also replayed a busier 100-slot development set through RC3 and checked the saved reference outputs against input and executable hashes. These recordings informed RC3 tuning. The raw recordings and callsigns are private, so the procedure can be repeated on other audio but the exact counts cannot be independently reproduced here.

另用参与过 RC3 调优的繁忙开发集 100 槽重跑 RC3，按录音和程序摘要核对已保存的参考输出。原始录音与呼号不公开，读者可用其他录音重复流程，无法据此独立复现完全相同的计数。

| Dataset · 样本 | Receiver · 接收机 | Complete · 完整 | Exclusive · 独有 | Exclusive passing tone check · 独有且通过复核 |
|---|---|---:|---:|---:|
| New · 新录 | UE8 | 2 | 2 | 0 |
| | WSJT-X | 4 | 4 | 3 |
| | JTDX | 0 | 0 | — |
| Development · 开发 | UE8 | 595 | 58 | 54 |
| | WSJT-X | 540 | 10 | 4 |
| | JTDX | 521 | 24 | 2 |

All three shared 0 new and 482 development messages. On the development set, exactly two receivers agreed on 44 UE8/WSJT-X, 11 UE8/JTDX and 4 WSJT-X/JTDX messages. Of the 140 development messages reported at ≤ −18 dB by WSJT-X, UE8 matched 130 and JTDX 107. Neither matched the two such messages in the new set. Selecting by WSJT-X excludes signals it missed.

三家共同报文在新录集为 0，开发集为 482。开发集仅两家共有的报文分别为 UE8 与 WSJT-X 44 条、UE8 与 JTDX 11 条、WSJT-X 与 JTDX 4 条。以 WSJT-X 报告的 ≤ −18 dB 为筛选条件，开发集 140 条中 UE8 匹配 130 条，JTDX 匹配 107 条。新录集相应的 2 条两家均未匹配。这个筛选无法覆盖 WSJT-X 漏掉的信号。

### Scoring · 统计方法

Start a fresh process per WAV on Windows for each receiver. Use UE8 with `--mode rc3 --json` (one worker), WSJT-X 3.0.2-devel STD with `-8 -p 15 -d 3 -w 0`, and JTDX 159 offline harness with depth 3, three cycles and its bundled callsign list. Count uppercase, whitespace-normalized text once per slot. Drop uncertain flags, unresolved placeholders and unpack errors. Exclusive means absent from both other outputs in that slot.

Windows 下每个程序每份 WAV 启动新进程。UE8 使用 `--mode rc3 --json`（单工作进程），WSJT-X 3.0.2-devel STD 使用 `-8 -p 15 -d 3 -w 0`，JTDX 159 离线入口采用深度 3、三轮和随附呼号表。统一大写、合并空白，排除疑问标记、未解析占位符和解包错误，按槽对文本去重。独有表示同槽另两家均无该文本。

For each exclusive text, re-encode with ft8code. At the first reported frequency and time offset (0.5 s + DT), count how often the strongest of eight FFT bins over each 1,920-sample symbol matches the expected tone. Skip sync, keeping 58 data symbols. Require more hits than all 4,095 random permutations of the same tones (NumPy seed 27). UE8 scored 14 and 15 hits on the new set. This diagnostic reuses the decoded audio. Passing cannot prove correctness, and timing, frequency or re-encoding errors can cause failures.

用 ft8code 重编码每条独有文本。按首次报告的频率和时间（0.5 秒加 DT），每符号取 1,920 个采样点做 FFT，检查八个频点中最强者是否与预期音调一致。去掉同步段，保留 58 个数据符号。命中数须严格高于同组音调的全部 4,095 次随机排列（NumPy 种子 27）。新录集 UE8 两条分别命中 14 和 15 个。复核复用了同一音频，通过不能证明报文正确，时频偏差或重编码误差也可能导致未通过。

## J6412 scaling · 多核扩展

| Cores · 核数 | Mean · 平均 s | Median · 中位 s | P95 s | Max · 最慢 s | <5 s · 槽数 | Speedup · 加速比 |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 8.008 | 7.472 | 13.371 | 15.155 | 1 | 1.00× |
| 2 | 5.105 | 4.807 | 7.863 | 8.815 | 56 | 1.57× |
| 3 | 4.100 | 3.897 | 5.951 | 6.625 | 84 | 1.95× |
| 4 | 3.638 | 3.489 | 5.059 | 5.573 | 94 | 2.20× |

Intel Celeron J6412, Debian 12, one pass per configuration on the development set. Pin to N cores, use N workers (serial for one), OpenMP N in the parent and one per worker, OpenBLAS one thread. Keep the receiver alive across slots. Callsign memory changes the count to 741. Timing includes WAV input and pool startup, excludes imports, capture and resampling. P95 is the 95th sorted time.

Intel Celeron J6412，Debian 12，每种配置跑一遍开发集。绑定 N 核，使用 N 个工作进程（单核串行），主进程 OpenMP 用 N 线程，子进程各一线程，OpenBLAS 单线程。常驻接收机跨槽保留呼号映射，计数变为 741。计时包含读 WAV 和进程池启动，排除模块导入、采集和重采样。P95 取耗时升序第 95 项。

Workers finish out of order. The parent commits in candidate order. Shuffling deliveries displaced 9,272 of 9,542 batches. All five runs matched on every output field, message order and end-of-slot callsign table digest. A separate four-core rebuild from the release ZIP without instrumentation matched all 741 outputs in order, averaging 3.609 s (P95 5.064 s).

工作进程可乱序完成，主进程按候选顺序提交。扰动交付顺序后，9,542 批中有 9,272 批偏离原位。五组的全部输出字段、报文顺序和每槽结束时的呼号表摘要一致。另从发布 ZIP 独立构建无探针版，四核复测 741 条逐字段同序，平均 3.609 秒，P95 为 5.064 秒。

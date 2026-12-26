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

Use Python 3.10+ and a 64-bit GNU C++17 compiler with 128-bit integers. Put g++ on PATH or set CXX to its executable. Tested on Windows x64 with MinGW-w64 GCC 16.2 and Python 3.12. Linux builds are unverified.

需要 Python 3.10 及以上版本和支持 128 位整数的 64 位 GNU C++17 编译器。将 g++ 加入 PATH，或用 CXX 指定编译器。已在 Windows x64、MinGW-w64 GCC 16.2、Python 3.12 上测试。Linux 尚未实测。

```sh
python -m pip install -r requirements.txt
python build.py
python demo.py
python ue8.py demo.wav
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

Use `python ue8.py demo.wav --mode cq --json` for structured output. The mode field identifies the successful branch. CQ indicates assisted decoding. Score is a search statistic, not SNR. Experimental results can include missed signals and false decodes.

用上述 JSON 命令输出结构化结果。mode 标记实际命中的分支，CQ 表示辅助解码。score 是搜索统计量，不代表信噪比。实验版本可能漏解或误报。

## What changed in testing? · 测试结果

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

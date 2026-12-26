# Third-party notices · 第三方声明

UE8 original code is distributed under the [MIT License](LICENSE). The following sources retain their original notices.

UE8 原创代码采用 [MIT 许可证](LICENSE)。以下组件保留各自的授权和署名。

- [FT8MON](https://github.com/rtmrtmrtmrtm/ft8mon/tree/1b36a1336255a140516d32f4665b6e006eb82157) · Robert T. Morris · [MIT](vendor/FT8MON-LICENSE.txt)
  - Message unpacking in vendor/unpack.cc and vendor/unpack.h. Only whitespace normalized. The year 1021 is preserved as printed upstream.
  - 消息解包文件仅整理空白字符。上游版权年份原文为 1021，照录。
- [ft8_lib](https://github.com/kgoba/ft8_lib/blob/9fec6ca39886edbf96f4f5e71edc76da5074e871/ft8/constants.c) · Kārlis Goba · [MIT](vendor/ft8_lib-LICENSE.txt)
  - The 83 rows of kFTX_LDPC_Nm are reproduced as a C++ constant in vendor/ft8_checks.inc. The FT8MON arrays header is excluded.
  - 取固定校验表的 83 行数值，改用 C++ 常量声明。未沿用 FT8MON 的数组头文件。

NumPy and SciPy are external runtime dependencies. No libraries, compiler runtimes, recordings or WSJT-X executables are bundled. The demo contains a fixed test message represented as FT8 tones.

NumPy、SciPy 由运行环境提供。源码包不含依赖库、编译器运行时、录音或 WSJT-X 程序。示例用 FT8 音调序列表示固定测试消息。

The ue mascot was generated with ChatGPT Images. The distribution copy omits embedded metadata.

ue 吉祥物由 ChatGPT 图像工具生成。发布副本移除了嵌入的元数据。

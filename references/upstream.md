# 开源来源与二开范围

核对日期：2026-11-30。项目定位和代码以链接的官方仓库及固定提交为依据；不将本 Skill 宣称为这些项目的官方版本。

| 来源 | 核对位置 | 在零一精简中的处理 |
| --- | --- | --- |
| [Kondo](https://github.com/tbillington/kondo) · MIT | [项目标记、产物规则与清理实现](https://github.com/tbillington/kondo/blob/1d351ca80b3d3adfad9bbe7db872c27359190210/kondo-lib/src/lib.rs) | 实际代码改编：将其中部分项目标记和目录规则转成 Python `ARTIFACT_RULES`，缩小范围，只产生待核实候选；不移植删除器 |
| [organize](https://github.com/tfeldmann/organize) · MIT | [模拟执行与规则示例](https://github.com/tfeldmann/organize/blob/2651c4601fd4900e4db4bcbea4da028f97a5d396/README.md)；[重复筛选实现](https://github.com/tfeldmann/organize/blob/2651c4601fd4900e4db4bcbea4da028f97a5d396/organize/filters/duplicate.py) | 方法蒸馏：先识别、预览，再执行；区分筛选与动作。不复制其引擎或代码 |
| [fclones](https://github.com/pkolaczk/fclones) · MIT | [发现／处置分离和链接语义](https://github.com/pkolaczk/fclones/blob/a74f90d293e05856d19a4c0ac2b29b46ef16cf23/README.md) | 方法蒸馏：完整内容验证、独立判断路径用途、硬链接不重复计数；未打包其去重引擎 |
| [gdu](https://github.com/dundee/gdu) · MIT | [空间统计、文件系统边界、只读选项](https://github.com/dundee/gdu/blob/645ca65ed35badbab9374948d76fafc86b701c4f/README.md) | 方法蒸馏：先找大户、限制范围、区分逻辑与独占空间；扫描器另行实现，不含 TUI 或 Go 运行时 |
| [BleachBit](https://github.com/bleachbit/bleachbit) · GPL-3.0 | [缓存、Cookies、进程与平台分开的规则](https://github.com/bleachbit/bleachbit/blob/f342498d5876b4d1c2340951d9bf3694834fbe21/cleaners/chromium.xml)；[CLI 预览](https://docs.bleachbit.org/doc/command-line-interface/) | 方法蒸馏：核实应用归属、区分缓存与用户数据、检查占用。不复制其 GPL 代码或清理规则文件 |

这是一份以 Kondo 部分规则做轻量改编、结合其他工具方法制作的独立 Skill，不是将上游项目整体 fork 后重新包装。默认不依赖上述工具，不自动安装它们，不远程加载清理规则。

新增部分包括：按项目整理／磁盘清理选择流程；最少目录原则；重要性与可再生性证据；本地授权边界；移动后的引用检查；逐目录扫描完整性；嵌套缓存归属；Windows 元数据补齐与硬链接分层统计；清理后避免重建产物的验收方式。扫描器主体为本项目实现，没有自动删除或重复文件处置功能。

## Kondo 许可声明

下列许可适用于从 Kondo 改编的项目标记和产物规则；[原始许可证](https://github.com/tbillington/kondo/blob/1d351ca80b3d3adfad9bbe7db872c27359190210/LICENSE)保留如下。分发扫描器时须同时保留本文件中的声明。

```text
MIT License

Copyright (c) 2020 Trent Billington

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

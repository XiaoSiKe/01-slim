<h1 align="center">🧹 零一精简</h1>

<p align="center">精简项目与文件夹，清理磁盘空间，少建目录，保护重要内容。</p>

<p align="center"><a href="#安装">安装</a> · <a href="#用法">用法</a> · <a href="#开源基础">开源基础</a></p>

> [!IMPORTANT]
> 这是给 AI Agent 使用的轻量 Skill。附带扫描器只读，实际整理按用户授权和文件证据执行；不会仅凭名称、大小或日期批量删文件。

## 安装

```bash
npx -y skills add XiaoSiKe/01-slim -g --agent codex --yes
```

上面只安装到 Codex。使用其他客户端时，将 `codex` 替换为安装器支持的客户端名；省略 `--agent codex --yes` 可交互选择。也可将此仓库作为一个 Skill 放入客户端支持的技能目录。显示标题为「零一精简」，调用名为 `$01-slim`。

## 用法

```text
用零一精简整理当前项目。少建目录，清理无用残留，保留重要内容。

用零一精简检查 C 盘，找出占空间的大户，清理确认可再生的垃圾。

用零一精简整理 D:\Projects，只做本地文件整理，不修改代码逻辑。

用零一精简看看下载文件夹，先给方案，不执行删除。
```

项目模式检查入口、必要目录和路径引用，合并冗余层级，清理确认无用的残留。磁盘模式识别占用大户、应用归属与可再生性，优先使用系统或应用清理入口。

明确的整理请求可直接完成已授权且证据充分的操作；独有数据去留或不可逆动作需要对应决定。默认仅本地工作，不重构代码、不优化 Skill 正文、不创建 PR 或上传资料，也不往目标目录堆报告和备份。

## 轻量组成

| 文件 | 用途 |
| --- | --- |
| [SKILL.md](SKILL.md) | 任务选择、判断依据、执行与验收 |
| [scripts/scan.py](scripts/scan.py) | 一个只读元数据扫描器，Python 3.9+ 标准库，无第三方依赖 |
| [references/operations.md](references/operations.md) | 项目、Windows、macOS、Linux 和重复文件的按需参考 |
| [references/upstream.md](references/upstream.md) | 来源、固定提交、二开边界与上游许可 |
| [agents/openai.yaml](agents/openai.yaml) | Codex 中的中文显示标题和调用提示 |

扫描器示例，在仓库根目录运行：

```bash
python3 scripts/scan.py "/path/to/project" --top 15
```

Windows PowerShell：

```powershell
py -3 scripts/scan.py 'D:\' --top 15 --max-entries 100000
```

输出目录与文件的逻辑大小、项目产物候选、空目录、过滤和错误信息。未扫描的目录体积为 `null`；`size_complete: false` 的体积只是已知下限，不能当成空目录或完整结果。根目录总计去除硬链接别名，分目录保留各路径的逻辑体积，不能加总为物理收益。

扫描器不读文件内容，不做重复文件比较，不移动或删除任何文件。它跳过链接、跨文件系统目录、受保护目录与可识别的云端占位文件，记录遗漏路径样例，达到访问上限会标记截断。只处理证据充分的候选，保留受影响的未知项；清完缓存不会为验收再完整重装或重建。

## 开源基础

实际改编 [Kondo](https://github.com/tbillington/kondo) 的部分“项目标记 → 构建／依赖目录”规则为 Python 只读候选识别，保留 MIT 声明；结合 [organize](https://github.com/tfeldmann/organize) 的预览流程、[fclones](https://github.com/pkolaczk/fclones) 的重复与链接判断、[gdu](https://github.com/dundee/gdu) 的空间统计边界，以及 [BleachBit](https://github.com/bleachbit/bleachbit) 的应用分类方法。

未打包这些工具的运行时或自动删除引擎。具体移植与方法参考的区别见 [来源说明](references/upstream.md)。

## 验证与许可

```bash
python3 -B -m unittest discover -s tests -v
```

测试仅使用临时生成的数据，覆盖只读行为、Windows 文件标识、硬链接、Junction、中文输出、缓存归属、过滤、访问限额和权限失败。[自动测试](https://github.com/XiaoSiKe/01-slim/actions/workflows/check.yml)覆盖 macOS、Linux、Windows，以及 Python 3.9／3.13；Windows 专属用例在其他系统跳过。

这些验证不包含对用户真实磁盘的清理，也不证明所有第三方云盘或应用数据都能自动判断。实际删除与搬移仍需核实现场用途、引用与恢复条件。

本项目采用 [MIT](LICENSE)；改编规则的上游版权与许可保留在 [来源说明](references/upstream.md)。

# WezTerm Config

这是一套面向 Windows + WSL Ubuntu + ROS/长时开发的个人 WezTerm 工作台配置。它优先保证稳定、清晰和低干扰，而不是透明、动画或复杂状态栏。

## 当前体验

- 默认进入 `WSL:Ubuntu`，起始目录由 `WSL_HOME` 指定。部署前请将示例值 `/home/example` 改为自己在 WSL 中的主目录。
- 使用 Dracula-ROS 深灰配色；进入 `/prod/` 路径片段，或路径中包含 `production` / `staging` 时自动切换强调色。
- 使用软件渲染、1 FPS 动画、全不透明背景并禁用 Windows Acrylic，减少宿主进程抖动。
- 使用 4 px 稳定竖线光标；非活动窗格明显压暗，黄色分割线强化当前窗格识别。
- 支持标签、上下/左右分屏、工作区切换、右键动作菜单和常用目录跳转。
- 状态栏只显示工作区、电量和时间；Git 轮询默认关闭，避免周期性拉起外部进程。
- 自动重载关闭；修改配置后用 `Ctrl+Shift+R` 手动重载，避免半成品配置触发多窗口错误弹窗。

## 常用快捷键

| 操作 | 快捷键 |
|---|---|
| 手动重载配置 | `Ctrl+Shift+R` |
| 左右 / 上下分屏 | `Ctrl+Shift+L` / `Ctrl+Shift+Enter` |
| 在窗格间移动 | `Ctrl+Shift+方向键` |
| 新建标签 / 关闭窗格 | `Ctrl+Shift+T` / `Ctrl+Shift+W` |
| 切换或创建工作区 | `Ctrl+Shift+F9` |
| 智能工作区选择 | `Ctrl+Shift+Alt+F9` |
| 前后切换工作区 | `Ctrl+Shift+F10` / `Ctrl+Shift+F11` |
| 记录工作区信息 | `Ctrl+Shift+Alt+S` |
| 列出工作区 | `Ctrl+Shift+M` |
| 常用目录跳转 | `Ctrl+Shift+Z` |
| 右键动作菜单 | 在终端区域松开鼠标右键 |

更完整的操作说明见 [`Plan/do.md`](Plan/do.md)。

## 已知边界

- Windows 用户目录下的 `%USERPROFILE%\.wezterm_workspaces.json` 会记录标签、窗格和本机路径；当前恢复逻辑只会尝试使用第一个标签、第一个窗格的工作目录，不会重建完整分屏、标签、进程或比例。该文件可能包含隐私路径，不应提交。
- WSL 新分屏从 `WSL_HOME` 启动，不继承当前 WSL 窗格目录。
- `Ctrl+Shift+D` 和右键的「记录工作区并关闭本窗口」只在保存成功后关闭窗口。记录失败时窗口保持打开，可查看 WezTerm 错误日志。长任务持久化仍需 tmux 等工具。
- 保存前检查活动工作区窗口及已有记录，随后在同一目录写入临时文件，关闭并回读一致才替换原文件。Windows 若无法直接覆盖，会将原记录暂存到 `.wezterm_workspaces.json.tmp-*.bak` 并在替换失败时尝试恢复。若此时意外断电或回滚失败，请保留备份并核对内容。临时文件和备份也可能包含本机路径。
- `Ctrl+Shift+G` 只做一次 Git 分支查询并弹出通知，分支不会常驻状态栏。
- 常用目录别名是示例。部署前请检查 `.wezterm.lua` 中的 `WSL_DISTRO`、`WSL_HOME` 和 `projects` 表。
- 当前自定义标签标题使用了版本敏感的 pane API；若回退为默认标题，不影响终端主体功能，后续可单独修复并做 GUI 验收。
- 关闭窗格和窗口均不弹确认框；误触会直接终止其中的前台任务。

## 在仓库内验证配置

修改 [Lua 配置](.wezterm.lua)后，可用带有 Lupa 2.8 和 Lua 5.4 的 Python 环境离线运行。

```sh
python3 -B tests/check_config.py
python3 -B tests/workspace_edges.py
python3 -B tests/workspace_saves.py
```

[基础检查](tests/check_config.py)通过[模拟宿主](tests/config_contract.lua)执行实际配置里的键盘、菜单和状态回调。[边界检查](tests/workspace_edges.py)另验工作区目录在选择期间发生变化、输入中文或编号、缺失接口以及取消操作。模拟存储只在内存中，不访问用户配置、运行系统命令或打开窗口。

[保存故障回放](tests/workspace_saves.py)覆盖快捷键、右键菜单和目录跳转。模拟读写中断、缺少窗口、并发变更和 Windows 重命名失败，检查原文件内容、句柄释放、日志与关闭动作。测试不验证真实文件系统的断电恢复或多进程互斥。

WSL 默认与分屏目录集中在 `WSL_HOME`。选工作区时仍只恢复首个标签和首个窗格的目录。测试只证明这些回调请求了预期动作，实际 WezTerm 版本、窗口渲染及会话行为另验。

## 部署

1. 安装 WezTerm，核对 WSL 发行版。在 WSL 中运行 `echo "$HOME"`，将结果填入本机配置中的 `WSL_HOME`。
2. 将仓库的 `.wezterm.lua` 复制到 `%USERPROFILE%\.wezterm.lua`。
3. 完全重启 WezTerm，或按 `Ctrl+Shift+R` 手动重载。

PowerShell 示例：

```powershell
Copy-Item .\.wezterm.lua "$env:USERPROFILE\.wezterm.lua" -Force
wezterm.exe --config-file "$env:USERPROFILE\.wezterm.lua" show-keys --lua > $null
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
```

当前已在 `wezterm 20240203-110809-5046fc22` 上通过配置加载与快捷键解析；GUI 渲染、WSL 启动、事件回调和工作区行为仍需在真实窗口中冒烟验证。

## 仓库内容

- `.wezterm.lua`：唯一需要部署的主配置。
- `Plan/do.md`：功能、快捷键与行为边界的详细说明。
- `.gitignore`：排除便携版二进制、源码和安装产物。

仓库不包含 WezTerm 可执行文件、DLL、源码、安装产物或运行时生成的工作区数据。

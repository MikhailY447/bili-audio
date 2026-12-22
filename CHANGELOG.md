# Changelog

所有值得注意的改动都记在这里。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

## [0.8.5] - 2026-12-22

### Fixed

- 从 GitHub 首页「Code → Download ZIP」下载的源码包现在也能装了：仓库根目录新增 `安装.bat`，
  安装器在同目录找不到 wheel 时会自动从源码目录安装（需要联网）。
- 找不到安装文件时的提示写清楚了：源码包请到根目录运行 `安装.bat`，
  或者到 Releases 下载 `bili-audio-windows-setup.zip`。

### Changed

- 安装完成的提示改成新界面的用法：「解析 → 勾选 → 下载选中」。

## [0.8.4] - 2026-12-20

### Added

- 窗口改成「解析 → 勾选 → 下载」：粘贴链接点「解析」，多 P 视频、合集、列表里的每一集都会列在
  「视频列表」里（标题、时长、状态）；勾选后点「下载选中」。
- 列表支持搜索标题、全选 / 取消勾选 / 反选、双击一行勾选；状态列显示 等待中 / 下载中 / 完成 / 失败。
- `core.list_entries()`：只读链接背后的视频列表，不下载。

### Changed

- 窗口默认宽度 620 → 760，列表区随窗口放大显示更多行；链接框仍可粘多个链接。

## [0.8.3] - 2026-12-20

### Added

- 队列下载：窗口链接框改成多行（每行一个链接），点一次「下载」按顺序处理；状态显示
  「第 2/3 个 · …」，某个失败不会中断后面的，结束后给汇总。
- 窗口可以放大 / 最大化，链接框会跟着变高，显示更多行；超出时自动出现滚动条。
  标签精简成「视频链接」，右侧实时显示「已识别 N 个链接」。
- 命令行一次给多个链接：`bili-audio <链接1> <链接2> ...`；新增 `--batch <文件>`
  从文本文件读链接（每行一个或混在一行都行）。
- `core.find_links()`：从一段文字里按出现顺序取出所有 B 站链接 / BV 号 / av 号并去重。

## [0.8.2] - 2026-12-20

### Fixed

- Windows 安装器遇到“没有 pip”（`No module named pip`）不再直接失败：先自动运行
  `python -m ensurepip --upgrade`，仍不行再提示怎么用 python.org 安装包修好。
- 安装器额外支持 `py -3` 启动的 Python（安装时没勾 Add to PATH 也能装），
  并且用 Python 的真实路径来生成快捷方式。

## [0.8.1] - 2026-12-20

### Added

- macOS 支持：新增 `bili-audio-macos.zip`（wheel + `安装.command`），安装脚本建独立虚拟环境
  `~/.bili-audio/venv` 并在桌面创建「B站视频、音频提取.command」启动器；CI 增加 `macos-latest`。
- 窗口「打开文件 / 打开文件夹」改为按系统调用（Windows `os.startfile`、macOS `open`、Linux `xdg-open`）。
- 窗口字体按平台选择（Windows 雅黑 / macOS 苹方 / Linux Noto 等），设置文件也按系统放规范目录。

### Changed

- 非 Windows 上保存位置显示成「桌面/B站音频、视频」。

## [0.8.0] - 2026-12-16

### Added

- 用自己的 B 站账号下载：窗口右上角新增「账号」（不登录 / Edge / Chrome / Firefox / cookies.txt），
  会记住上次的选择。浏览器里登录过 B 站，就能下载大会员、已购课程等本来就有权限看的内容。
- 命令行新增 `--cookies-from-browser edge|chrome|firefox`（可写 `edge:Profile 1` 指定配置）。

### Changed

- 窗口默认宽度从 720 收窄到 620。
- 错误归类补上「需要购买课程」和「读不到 Chrome / Edge 的 cookie 库」两种情况。

## [0.7.1] - 2026-12-15

### Fixed

- Windows 窗口左上角和任务栏又显示成 Tk / Python 默认图标了。原因是 Tk 9 新窗口会忽略
  `iconphoto` 和 `iconbitmap(default=...)`；现在直接 `iconbitmap(<文件>)` 给当前窗口设图标。

## [0.7.0] - 2026-12-14

### Changed

- 程序改名为「B站视频/音频提取」：窗口标题、桌面快捷方式、README 和安装器文案都跟着换；
  安装时会删掉旧名字「下载B站音频」的快捷方式。
- 桌面快捷方式叫「B站视频、音频提取」（Windows 文件名不能带 `/`，用 `、` 代替）。
- 默认保存位置统一成桌面「B站音频、视频」一个文件夹，音频和视频都放这里。
- 进程标识改为 `bili-video-audio`，任务栏按新名字分组。

## [0.6.0] - 2026-12-14

### Added

- 整段视频下载：`-f mp4`（窗口里的「格式」也多了 `mp4`）。视频用最佳画面 + 最佳音频合并成一个
  mp4，需要 ffmpeg（已内置）。
- 窗口选 `mp4` 时，标题下的提示和默认保存位置会变成桌面「B站视频」；手动选过文件夹后不再自动改。

## [0.5.1] - 2026-12-12

### Fixed

- 重新发版。内容和 0.5.0 一样，只是把发布用的标签重建了一次。

## [0.5.0] - 2026-12-12

### Changed

- 窗口改成 B 站配色：粉色 `#FB7299` 主按钮、浅粉底、粉色进度条与链接。
- 窗口去掉标题旁的大图标（标题栏和任务栏的图标保留）。
- 窗口默认更大（720 px），并且可以自由拖动边缘调整大小；最小尺寸锁在内容不再挤压的位置。
- 「打开文件 / 打开文件夹」改到状态行右侧，下载完成才出现，不再整行推移。

## [0.4.0] - 2026-12-12

### Added

- 图形窗口（`bili_audio/gui.py`）：双击桌面图标打开的是普通程序窗口，不再是黑底终端。
  链接输入框、保存位置、mp3/m4a 格式、进度条、完成后「打开文件 / 打开文件夹」。
- 窗口打开时会自动从剪贴板取 B 站链接；分享文案里带标题也能只取出链接。
- 任务栏与标题栏显示项目图标（`iconphoto` + `AppUserModelID`），高 DPI 屏幕下文字清晰。
- `bili-audio-gui` 命令（`pythonw` 启动，不弹控制台）；`python -m bili_audio.gui` 同样可用。
- README 增加程序窗口截图；常见问题改为按窗口里看到的提示来写。

### Changed

- Windows 安装器的桌面快捷方式改成用 `pythonw -m bili_audio.gui` 启动，不再闪一下黑框。
- 没有 tkinter 的 Python 会自动退回原来的命令行启动方式，功能不受影响。
- 命令行用法与错误提示保持不变。

## [0.3.0] - 2026-12-11

### Added

- Windows 一键安装包：下载 `bili-audio-windows-setup.zip`，双击「安装.bat」，桌面出现带图标的「下载B站音频」快捷方式。
- 安装器会检查 Python、装好依赖、生成启动脚本，并在 `%LOCALAPPDATA%\bili-audio` 放图标与脚本。
- 项目图标（`assets/icon.png`、`icon.ico`），README 增加「装好之后长什么样」。

## [0.2.0] - 2026-12-11

### Added

- 终端输出重做：标题、实时进度条（速度 / 剩余时间）、完成卡片、失败提示带中文解释。
- 不带参数运行时显示欢迎页（用法与示例），不再报 "missing url"。
- `--help` 全中文，默认只列 5 个常用选项；限速、命名模板、JSON 等进阶项收进 `bili-audio --all`（功能不变）。
- 下载开始前先显示「正在解析链接…」，解析完自动替换成视频标题。
- `-q/--quiet`：只输出保存的文件路径；被管道或重定向时自动退回这个模式，脚本照旧能用。
- `--no-color`，并尊重 `NO_COLOR` 与 `TERM=dumb`。

## [0.1.0] - 2026-12-11

### Added

- `bili-audio <url|BV>`：把 B 站视频音轨保存为 m4a / mp3 / opus / wav。
- 内置 ffmpeg（来自 imageio-ffmpeg），无需用户单独安装。
- `m4a` 走无损封装，不重新编码；其他格式由 ffmpeg 转码。
- 稳定错误码与退出码：`bad-format` / `unavailable` / `auth-required` / `rate-limited` / `network` / `missing-output`。
- `--dry-run` 只读元信息、`--json` 结构化输出、`--skip-existing` 跳过已下载、`--limit-rate` 限速。
- 默认礼貌限速（每次请求间隔 1 秒），可用 `--no-rate-limit` 关闭。
- `--cookies` 支持用户自己的 cookies.txt（用于高码率音频）。
- 离线测试（假的 yt-dlp，不联网）+ 可选的真实网络测试（`BILI_AUDIO_LIVE=1`）。
- GitHub Actions：Windows / Ubuntu × Python 3.10 / 3.12 / 3.13。
- `docs/USAGE.md` 完整用法。
- `release.yml`：发布 GitHub Release 时构建 sdist + wheel 并挂到 Release 页面。
- `publish.yml`：同一时机把包上传 PyPI（Trusted Publishing，无需 token）；不配 PyPI 也不影响 Release 资产。

### Fixed

- 裸 BV 号 / av 号 / 缺 `https://` 的域名会被补成合法链接（此前 yt-dlp 报 `is not a valid URL`）。
- `--safe-names` 改用 Windows 文件名规则，保留中文标题（此前会把中文清成 `_`）。
- 「视频已删除 / 地区限制」现在归类为 `unavailable`（退出码 3），此前落入 `unknown`。

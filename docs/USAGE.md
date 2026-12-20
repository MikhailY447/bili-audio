# 用法详解

README 只放最常用的几条，这里放全部。

## 窗口版

双击桌面「B站视频、音频提取」，打开的是一个普通窗口：

![程序窗口](../assets/window.png)

- **视频链接**：打开窗口时会自动从剪贴板取 B 站链接；也可以手动粘贴或直接输 BV 号、av 号。
  支持多行，每行一个链接；点右边的 **解析**，链接背后的视频会出现在下面的列表里。
- **视频列表**：单个视频是一行；多 P 视频、合集、列表会把每一集都列出来（标题、时长）。
  双击一行或点「选」列勾选，也可以 **全选 / 取消勾选 / 反选**，右上角可按标题搜索。
  每行最后的「状态」会显示 等待中 / 下载中 / 完成 / 失败。
- **保存到**：默认桌面「B站音频、视频」（音频和视频都放这里），点一下可以换文件夹。
- **格式**：`mp3`（默认，320 kbps 转码）/ `m4a`（原始 AAC，不重编码）/ `mp4`（整段视频，音视频合并）。
- **账号**：`不登录` / `Edge` / `Chrome` / `Firefox` / `cookies.txt`。选浏览器就用你浏览器里已登录的 B 站账号，可以下载大会员、已购课程等你有权限看的内容；会记住上次的选择。
- **下载**：进度条走完变成「完成 · 大小 · 时长」，状态行右边出现「打开文件」「打开文件夹」。
- **下载选中**：按列表顺序下载勾选的视频，某个失败会继续后面的；多行时状态显示「第 2/3 个 · …」。
- 窗口可以拖动边缘调整或最大化；列表会随窗口变高，显示更多行。

窗口只暴露这几个最常用的东西，其余能力都在命令行里。

## macOS

Releases 里的 `bili-audio-macos.zip` 解压后双击 `安装.command`；它会在
`~/.bili-audio/venv` 建独立环境并装好程序，桌面出现「B站视频、音频提取.command」。

命令行可以用这个环境：

```bash
~/.bili-audio/venv/bin/python -m bili_audio BV1nrCizAE1Z
```

macOS 需要 Python 3.10+（推荐 python.org 的安装包，自带 tkinter）；窗口字体用系统的苹方。

## 全部参数

| 参数 | 说明 |
|---|---|
| `url` | 视频链接、BV 号（`BV1nrCizAE1Z`）、av 号（`av170001`），都行；可一次给多个，按顺序下载；缺 `https://` 的域名会自动补 |
| `-o, --out` | 输出目录，默认当前目录 |
| `-f, --format` | `m4a`（默认，原始 AAC 不重编码）/ `mp3` / `opus` / `wav` / `mp4`（整段视频） |
| `--cookies` | 浏览器导出的 cookies.txt，用于高码率音频 |
| `--cookies-from-browser` | 直接读浏览器登录状态：`edge` / `chrome` / `firefox`（可写 `edge:Profile 1` 指定配置） |
| `--naming` | yt-dlp 命名模板，默认 `%(title)s [%(id)s]` |
| `--limit-rate` | 限速，如 `2M`、`500k` |
| `--no-rate-limit` | 关掉默认的每次请求间隔 1 秒 |
| `--skip-existing` | 已下载过就跳过（会多一次元信息请求） |
| `--safe-names` | 按 Windows 规则清理文件名（去非法字符，**保留中文**） |
| `--batch` | 从文本文件读链接（每行一个，或混在一行都行），按队列依次下载 |
| `--dry-run` | 只读元信息，不下载 |
| `--json` | 结构化输出，方便脚本调用 |
| `--version` | 版本号 |

也可以当模块跑：`python -m bili_audio BV1nrCizAE1Z`。

## `--json` 输出

成功（stdout）：

```json
{"ok": true, "file": "D:\\music\\标题 [BV1nrCizAE1Z].m4a", "bytes": 2839767, "skipped": false, "title": "标题", "duration": 119.967}
```

失败（stderr，退出码非 0）：

```json
{"ok": false, "code": "unavailable", "message": "ERROR: [BiliBili] ...: This video may be deleted or geo-restricted."}
```

一次给多个链接时：`--json` 每个结果输出一行，并带上 `"url"` 字段；退出码取第一个失败的那个。

## 退出码

| 码 | 含义 | 常见原因 |
|---|---|---|
| 0 | 成功 | |
| 2 | 参数错误 | 格式不支持、限速值写错 |
| 3 | 内容不可用 | 视频已删除、地区限制、稿件不可见 |
| 4 | 需要登录或购买 | 大会员、私密视频、已下架课程、需要 cookie |
| 5 | 被限流 | 请求太快触发风控（HTTP 412/429） |
| 6 | 网络问题 | 超时、连接中断 |
| 7 | 下载了但没找到文件 | 极少见，通常与磁盘权限有关 |
| 1 | 其他 | 未分类错误 |

## 高音质 / 大会员（用自己的账号登录）

不登录时 B 站只给 64k / 132k 的音频流，大会员视频也看不了。做法二选一：

1. 浏览器里登录 B 站，窗口右上角「账号」选那个浏览器；或命令
   `bili-audio BV1nrCizAE1Z --cookies-from-browser edge`。
   Chrome / Edge 的 cookie 库被占用时会读不到，先把浏览器完全关掉再试。
2. 用浏览器插件（如 “Get cookies.txt LOCALLY”）导出 Netscape 格式的 `cookies.txt`；
   `bili-audio BV1nrCizAE1Z --cookies ./cookies.txt`

只能下载你账号本身有权限看的内容（大会员 / 已购课程）；没买的课程会提示要购买，程序不会绕过。

cookie 等价于登录凭证：不要提交到 Git（`.gitignore` 已排除 `cookies.txt`），不要发给别人。本项目不收集、不上传任何数据。

## 命名模板

用的是 yt-dlp 的模板语法，常用字段：

| 字段 | 含义 |
|---|---|
| `%(title)s` | 视频标题 |
| `%(id)s` | BV 号 |
| `%(uploader)s` | UP 主 |
| `%(duration)s` | 秒数 |
| `%(upload_date)s` | 上传日期 `YYYYMMDD` |

```bash
# 按 UP 主分文件夹，文件名带日期
bili-audio BV1nrCizAE1Z --naming "%(uploader)s/%(upload_date)s %(title)s [%(id)s]"
```

## 实测结果

2026-12-11 ~ 12-14，Windows 11 / Python 3.15.2 / yt-dlp 2026.12.06，**未使用 cookies**：

| 输入 | 命令 | 产出 |
|---|---|---|
| `BV16PCiztEJM`（110 秒） | `-f mp3` | 4.2 MB，320 kbps / 44.1 kHz，已写入 title、artist |
| `BV1nrCizAE1Z`（120 秒） | 默认 `m4a` | 2.8 MB，原始 AAC，未重编码 |
| `BV1saCezhEDj`（70 秒） | `--safe-names` | 中文标题保留，`我剪了个指甲… .m4a` |
| `BV1saCezhEDj`（70 秒） | `-f mp4` | 4.4 MB，AV1 1080×1920 + AAC，单文件 |

数据会随 yt-dlp 和 B 站接口变化；上面的日期就是给读者打折用的。

## 已知限制

- **视频只有 mp4**：画面 + 原声合并成一个 mp4，其他容器（mkv 等）请自己转。
- **多 P / 合集**：默认只取第一 P；批量下载还没做。
- **大会员 / 付费内容**：登录自己的账号后可以下载本来就能看的内容，不提供任何绕过付费的能力。
- **地区限制**：和网页端一样受限，不处理代理。
- **其他站点**：技术上能用（yt-dlp 支持），但只保证 B 站，不在承诺范围。
- **平台**：作者在 Windows + Python 3.15 实测；Linux 由 CI 覆盖；macOS 有 CI 和安装脚本，但没在真机上逐项走查窗口。
- **接口会变**：B 站改接口后升级即可：`pip install -U bili-audio`。

# bili-audio

把 B 站视频里的**声音**单独存成音频文件（mp3 / m4a），也可以把**整段视频**存成 mp4。

## 安装（Windows）

1. 打开 [Releases](https://github.com/MikhailY447/bili-audio/releases) 页面，下载最新的 `bili-audio-windows-setup.zip`；
2. 解压到一个文件夹，双击里面的 **安装.bat**；
3. 装完之后，**桌面上会出现这个图标**：

![桌面上的「B站视频、音频提取」图标](assets/shortcut.png)

图标在桌面，程序本体放在 `%LOCALAPPDATA%\bili-audio`

> 需要电脑上已有 Python 3.10 及以上。没有的话，安装程序会给你下载地址。
>
> 不要点仓库首页绿色的 **Code → Download ZIP**（那是源代码，里面没有一键安装包）。
> 如果不小心下成了源码：解压后双击根目录的 **安装.bat** 也能装（需要联网）。

## 安装（macOS）

1. 在 [Releases](https://github.com/MikhailY447/bili-audio/releases) 页面下载最新的 `bili-audio-macos.zip`，解压；
2. 双击里面的 **安装.command**（如果提示无法打开，右键 → 打开）；
3. 装完后桌面会出现 **「B站视频、音频提取.command」**，双击即可打开窗口。

> macOS 需要 Python 3.10 及以上，推荐装 python.org 的版本（自带 tkinter）。
> 安装脚本会建一个独立环境在 `~/.bili-audio/venv`，不会改你的全局 Python。

## 怎么用

1. 在 B 站打开视频，按 `Ctrl + L` 选中地址栏，再按 `Ctrl + C` 复制链接（macOS 是 `Command + L` / `Command + C`）；
2. 双击桌面上的 **「B站视频、音频提取」**，会弹出这个小窗口（链接一般已经自动填好）：

   ![程序窗口](assets/window.png)

3. 点「解析」：多 P 视频、合集会在下面的列表里列出每一集，勾选要下载的，点「下载选中」。

列表里可以搜索标题、全选 / 取消勾选 / 反选；链接框也能一次粘多个链接（每行一个）。
窗口可以放大 / 最大化，列表会跟着变高显示更多行。

窗口里还能改三件事：**保存到** 换个文件夹，**格式** 选 mp3 / m4a（只存声音）或 mp4（存整段视频），
**账号** 用你自己已登录的 B 站账号（Edge / Chrome / Firefox，或 cookies.txt）。
不管选哪种，默认都存到桌面「B站音频、视频」文件夹。

大会员和已购课程：先在浏览器里登录 B 站，再在窗口右上角「账号」选那个浏览器即可，
下载你本来就有权限看的内容。程序不会绕开付费。

## 常见问题

| 看到什么 | 怎么办 |
|---|---|
| 窗口里没有链接 | 先去 B 站复制视频链接，点输入框按 `Ctrl + V` |
| 安装时提示「没有 pip」 | 新版安装器会自动运行 `ensurepip` 补上；仍失败就用 python.org 的安装包选 Repair，把 pip 勾上 |
| 「这个视频放不出来」 | 视频已删除、有地区限制，或者稿件不可见 |
| 「这个视频要登录或购买」 | 浏览器登录 B 站 → 账号选那个浏览器；Chrome/Edge 要先完全关掉 |
| 「请求太快被 B 站限流了」 | 等几分钟，再点一次「下载」 |
| 「网络连不上」 | 检查网络，再点一次「下载」 |
| 双击图标没反应 | 大概率是 Python 被卸载了，重新跑一遍安装包 |

## 用命令行（进阶）

如果你习惯敲命令，装好后可以直接用：

```bash
pip install "git+https://github.com/MikhailY447/bili-audio.git"

bili-audio BV1saCezhEDj           # 默认 m4a，保持原始音质不重编码
bili-audio BV1saCezhEDj -f mp3    # 转成 mp3
bili-audio BV1saCezhEDj -f mp4    # 整段视频存成 mp4
bili-audio BV1saCezhEDj -o D:\音乐 # 指定保存目录
bili-audio BV1saCezhEDj BV1xx411c7mD  # 多个一起排队下载
bili-audio --batch 链接.txt           # 从文本文件读链接
```

BV 号、av 号、完整链接都可以直接粘。要登录账号（高码率、大会员）：
`--cookies-from-browser edge`，或 `--cookies cookies.txt`。

命令行版本跑起来是这样：

```
  bili-audio 0.8.5

  · 我剪了个指甲，我家猫以为我的爪子被咬掉了
  [█████████████░░░]  87%  1.8 MB/s  ETA 4s
  · 下载完成，正在处理…
  ✔ 已保存 D:\音乐\我剪了个指甲… [BV1saCezhEDj].mp3
    2.7 MB · 1:10
```

给脚本用的时候加 `-q`（只输出路径）或 `--json`，输出重定向时也会自动切换。

## 支持作者

免费、开源、无广告，也不收集任何数据。如果它帮到了你，可以自愿 [赞助作者](.github/SPONSOR.md)（微信 / 支付宝）——不影响任何功能。

## 说明

> 本项目仅用于**个人学习、离线收听与备份**。
>
> - 不提供绕过付费或地区限制的功能；用自己的账号登录后下载本来就能看的内容是支持的；
> - 不托管、不分发任何音视频内容，不内置任何账号或 cookie；
> - 请遵守哔哩哔哩服务条款与著作权法；下载内容的使用权归原作者，二次创作请先取得授权；
> - 因高频请求导致的风控、封号由使用者自行承担。

## 许可证

[MIT](LICENSE)

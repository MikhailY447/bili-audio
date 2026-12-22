# bili-audio

Save the **audio** of a Bilibili video (mp3 / m4a), or the **whole video** as an
mp4. No login, no separate ffmpeg install.

## Install (Windows / macOS)

Download the matching zip from [Releases](https://github.com/MikhailY447/bili-audio/releases):
`bili-audio-windows-setup.zip` or `bili-audio-macos.zip`, unzip it and double-click
`安装.bat` (Windows) / `安装.command` (macOS). Do not use the green **Code → Download ZIP**
button — that is source code without the installer bundle. If you did download the source,
run `安装.bat` in its root folder instead (it needs internet).

## How to use (three steps)

1. Open the video on Bilibili, press `Ctrl + L` then `Ctrl + C` to copy the URL;
2. Double-click **B站视频、音频提取** on the desktop — this small window opens with the
   link already filled in:

   ![the window](assets/window.png)

3. Press **解析**: multi-part videos and collections are listed below; tick the ones
   you want and press **下载选中** (download selected). Then click **打开文件夹**
   and the files are in the **B站音频、视频** folder on your desktop.

The list has a search box plus select-all / clear / invert, and the link box takes
several links, one per line. The window can be resized or maximised and the list
grows to show more rows.

The window can change three things: **保存到** (folder), **格式** (mp3 / m4a for
audio, mp4 for the whole video) and **账号** — your own logged-in Bilibili account
(Edge / Chrome / Firefox, or a cookies.txt). Everything goes to **B站音频、视频**
by default.

Members-only videos and purchased courses: sign in on Bilibili in your browser,
then pick that browser in 账号. Only content your account can already watch.

## Troubleshooting

| What you see | What to do |
|---|---|
| the link box is empty | copy a Bilibili link first, then `Ctrl + V` in the box |
| "这个视频放不出来" | deleted, geo-restricted, or not visible |
| "这个视频要登录或购买" | sign in at Bilibili in the browser, pick it in 账号 (close Chrome/Edge first) |
| "请求太快被 B 站限流了" | rate limited, wait a few minutes |
| "网络连不上" | check the network and press 下载 again |
| nothing happens on double-click | Python was probably uninstalled — run the setup again |

## Command line (optional)

```bash
pip install "git+https://github.com/MikhailY447/bili-audio.git"

bili-audio BV1saCezhEDj            # m4a by default, no re-encode
bili-audio BV1saCezhEDj -f mp3     # transcode to mp3
bili-audio BV1saCezhEDj -f mp4     # keep the whole video
bili-audio BV1saCezhEDj -o ./music # output directory
bili-audio BV1saCezhEDj BV1xx411c7mD  # queue several links
bili-audio --batch links.txt          # read links from a file
```

A BV id, an av number, or a full URL all work. For login-only content use
`--cookies-from-browser edge`, or `--cookies cookies.txt`.

## Support the author

Free, open source, no ads, no data collection. If this saved you some time you
can [buy the author a coffee](.github/SPONSOR.md) (WeChat / Alipay QR codes,
any amount) — it changes nothing about the features.

## Study and compliance

> For **personal study, offline listening and backup** only.
>
> - No bypass of payments, geo-restriction or any DRM; downloading what your own
>   account can already watch is supported;
> - No hosting or redistribution of media, no bundled accounts or cookies;
> - Respect Bilibili's terms of service and copyright law; the downloaded
>   material belongs to its original author, get permission before reuse;
> - You are responsible for any rate limiting or account action caused by
>   excessive requests.

## License

[MIT](LICENSE)

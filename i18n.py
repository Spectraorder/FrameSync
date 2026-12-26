"""Interface text in English and Chinese.

The code is written in English: `tr("Open folder")` returns the Chinese text when the interface is Chinese.
To change text, edit it at the tr() call and here. To add a language, add another table next to ZH.
"""
from PySide6.QtCore import QLocale

from osinfo import IS_LINUX, IS_MAC

LANGUAGES = {"en": "English", "zh": "中文"}
_lang = "en"


def system_language() -> str:
    """'zh' if the system is shown in Chinese, otherwise 'en'."""
    langs = QLocale.system().uiLanguages()
    return "zh" if langs and langs[0].lower().startswith("zh") else "en"


def set_language(code: str):
    """code: 'en', 'zh', or anything else to follow the system. Call before building the interface."""
    global _lang
    _lang = code if code in LANGUAGES else system_language()


# the texts are written for Windows; these words differ elsewhere
WORDS = (
    {"File Explorer": "Finder", "资源管理器": "访达", "ffmpeg.exe": "ffmpeg", "older PC": "older Mac",
     "Same as Windows": "Same as macOS", "Ctrl+Shift+": "⇧⌘", "Ctrl+": "⌘"} if IS_MAC else
    {"File Explorer": "Files", "资源管理器": "文件管理器", "ffmpeg.exe": "ffmpeg",
     "Same as Windows": "Same as the system"} if IS_LINUX else {})


def tr(text: str) -> str:
    out = ZH.get(text, text) if _lang == "zh" else text
    for word, local in WORDS.items():
        out = out.replace(word, local)
    return out


ZH = {
    "{1}_01 to {2}_999 already exist in {0}":
        "{0} 里 {1}_01 到 {2}_999 都已存在",
    "Export clip":
        "截取片段",
    "Video":
        "视频",
    "h:m:s, for example 00:09:59":
        "时:分:秒，例如 00:09:59",
    "Current position":
        "当前位置",
    "Use the playback position (shortcuts I / O)":
        "用播放进度作为这个时间 (快捷键 I / O)",
    "Start":
        "开始时间",
    "End":
        "结束时间",
    "Lossless and fast (original quality; may start at an earlier keyframe)":
        "无损快速 (不重新编码，与原视频画质相同；起点可能对齐到之前的关键帧)",
    "Exact to the frame (re-encodes to H.264/MP4, slower)":
        "精确到帧 (重新编码为 H.264/MP4，较慢)",
    "Mode":
        "方式",
    "Change…":
        "更改…",
    "Save to":
        "保存到",
    "Choose ffmpeg.exe…":
        "选择 ffmpeg.exe…",
    "The original video is never changed.":
        "原视频不会被修改。",
    "Loop preview":
        "循环预览",
    "Open folder":
        "打开文件夹",
    "Play clip":
        "播放片段",
    "Export":
        "开始截取",
    "(no video playing)":
        "(没有正在播放的视频)",
    "FFmpeg not found: install it or choose ffmpeg.exe":
        "未找到 ffmpeg：请安装 FFmpeg 或手动选择 ffmpeg.exe",
    "Press I for the start and O for the end, or type the times":
        "按 I 设开始、O 设结束，或直接输入时间",
    "The end must be after the start":
        "结束时间必须晚于开始时间",
    "The end is past the end of the video ({0})":
        "结束时间超过了视频长度 ({0})",
    "Clip length {0}":
        "片段长度 {0}",
    "FrameSync Clips":
        "FrameSync 片段",
    "Choose where to save clips":
        "选择片段保存位置",
    "Choose ffmpeg.exe":
        "选择 ffmpeg.exe",
    "ffmpeg (ffmpeg.exe);;Programs (*.exe)":
        "ffmpeg (ffmpeg.exe);;程序 (*.exe)",
    "Stop preview":
        "停止预览",
    "FFmpeg not found. Click “Choose ffmpeg.exe…”.":
        "未找到 ffmpeg，请点击“选择 ffmpeg.exe…”。",
    "Can't write to that folder: {0}":
        "无法写入保存位置：{0}",
    "Exporting…":
        "正在截取…",
    "Re-encoding, please wait…":
        "正在重新编码，请稍候…",
    "Done: {0}":
        "完成：{0}",
    "Export failed.":
        "截取失败。",
    "Can't read the current display mode of {0}":
        "无法读取 {0} 的当前显示模式",
    "Can't play this file (mpv error {0})":
        "无法播放此文件 (mpv error {0})",
    "Choose a color":
        "选择颜色",
    "Subtitle settings":
        "字幕设置",
    "Text":
        "文字",
    "Bold":
        "粗体",
    "Font":
        "字体",
    "Size":
        "字号",
    "Text color":
        "文字颜色",
    "Outline and background":
        "描边与背景",
    "Show a background box (easier to read on bright scenes)":
        "显示背景框 (亮画面上更易读)",
    " % opaque":
        " % 不透明",
    "Outline color":
        "描边颜色",
    "Outline width":
        "描边粗细",
    "Background box":
        "背景框",
    "Position":
        "位置",
    "Bottom":
        "底部",
    "Top":
        "顶部",
    " % of picture height":
        " % (画面高度)",
    "Center":
        "居中",
    "Left":
        "靠左",
    "Right":
        "靠右",
    " % of picture width":
        " % (画面宽度)",
    "Distance from the left or right edge (when aligned left or right)":
        "字幕与左/右边缘的距离 (靠左或靠右时生效)",
    "Vertical position":
        "垂直位置",
    "Distance from top/bottom":
        "距上/下边缘",
    "Horizontal alignment":
        "水平对齐",
    "Distance from left/right":
        "距左/右边缘",
    "Timing":
        "时间",
    " s":
        " 秒",
    "Positive = subtitles later, negative = earlier":
        "正数 = 字幕延后显示，负数 = 提前显示",
    "Subtitle delay":
        "字幕延迟",
    "Reset":
        "归零",
    "Advanced":
        "高级",
    "Use this style and position for ASS subtitles too":
        "ASS 特效字幕也使用以上样式和位置",
    "ASS subtitles bring their own fonts and layout; tick this to override them":
        "ASS 字幕自带字体与排版；勾选后强制使用这里的设置",
    "Close":
        "关闭",
    "Restore defaults":
        "恢复默认样式",
    "Applies to this video only, saved automatically: {0}":
        "只对当前视频生效并自动保存：{0}",
    "Open a video to adjust it; saved separately for each video":
        "打开视频后可调整；每个视频单独保存",
    "{0}/{1} watched":
        "{0}/{1} 已看",
    "Playing":
        "正在播放",
    "Paused":
        "已暂停",
    "Watched":
        "已看完",
    "Stopped at {0} / {1} · {2}%":
        "看到 {0} / {1} · {2}%",
    "Not watched":
        "未观看",
    "Drop videos or a folder here, or click “Open folder” on the right":
        "拖入视频或文件夹，或点击右侧「打开文件夹」",
    "Show playlist (L)":
        "展开播放列表 (L)",
    "Previous (P)":
        "上一个 (P)",
    "Play / pause (Space)":
        "播放/暂停 (空格)",
    "Next (N)":
        "下一个 (N)",
    "Mute (M)":
        "静音 (M)",
    "Export clip (C); I sets the start, O the end":
        "截取片段 (C)；I 设开始，O 设结束",
    "Subtitles (S to switch)":
        "字幕选择与设置 (S 切换)",
    "Settings":
        "设置",
    "Playlist (L)":
        "播放列表 (L)",
    "Fullscreen (F / double-click)":
        "全屏 (F / 双击)",
    "Playlist":
        "播放列表",
    "Open folder (Ctrl+Shift+O)":
        "打开文件夹 (Ctrl+Shift+O)",
    "Add files (Ctrl+O)":
        "添加文件 (Ctrl+O)",
    "Hide playlist (L)":
        "收起播放列表 (L)",
    "Remove from list":
        "从列表移除",
    "Remove the whole folder":
        "移除整个文件夹",
    "Press Space or click here to resume":
        "按空格或单击画面继续播放",
    "Choose a video folder":
        "选择视频文件夹",
    "Choose videos":
        "选择视频",
    "Videos ({0});;All files (*)":
        "视频文件 ({0});;所有文件 (*)",
    "Playlist ({0})":
        "播放列表 ({0})",
    "Play this folder":
        "播放此文件夹",
    "Expand":
        "展开",
    "Collapse":
        "折叠",
    "Collapse all":
        "全部折叠",
    "Expand all":
        "全部展开",
    "Remove this folder from the list":
        "从列表移除此文件夹",
    "Open in File Explorer":
        "在资源管理器中打开",
    "Play":
        "播放",
    "Mark as not watched":
        "标记为未看",
    "Mark as watched":
        "标记为已看",
    "Show in File Explorer":
        "在资源管理器中显示",
    "Clear list":
        "清空列表",
    "Resuming from {0}":
        "从 {0} 继续播放",
    "Match refresh rate to frame rate":
        "按帧率自动切换刷新率",
    "Prefer the lowest matching rate (24 Hz rather than 120 Hz)":
        "优先使用最低匹配刷新率 (如 24Hz 而非 120Hz)",
    "High-quality scaling (turn off if an older PC stutters)":
        "高画质缩放 (较旧电脑卡顿时可关闭)",
    "Fast seeking (arrow keys jump to keyframes: quicker, but not exactly 5 s)":
        "快速跳转 (方向键对齐到关键帧，更快但可能不是正好 5 秒)",
    "Restore the normal refresh rate":
        "恢复默认刷新率",
    "Show this monitor's refresh rates…":
        "查看当前显示器支持的模式…",
    "{0:.3f} fps · no matching rate, back to normal ({1} Hz)":
        "{0:.3f} fps · 无匹配刷新率，已恢复默认 ({1}Hz)",
    "{0:.3f} fps · no matching rate, staying at {1} Hz":
        "{0:.3f} fps · 显示器没有匹配的刷新率，保持 {1}Hz",
    "{0:.3f} fps · {1} Hz already matches":
        "{0:.3f} fps · {1}Hz 已匹配",
    "{0:.3f} fps · refresh rate {1} Hz → {2} Hz":
        "{0:.3f} fps · 刷新率 {1}Hz → {2}Hz",
    "{0:.3f} fps · couldn't switch to {1} Hz":
        "{0:.3f} fps · 切换到 {1}Hz 失败",
    "Normal refresh rate restored ({0} Hz)":
        "已恢复默认刷新率 ({0}Hz)",
    "High-quality scaling: on":
        "高画质缩放: 开",
    "High-quality scaling: off":
        "高画质缩放: 关 (省电模式)",
    "Monitor: {0}\nNow: {1}\nRefresh rates at this resolution: {2}":
        "显示器: {0}\n当前: {1}\n该分辨率支持的刷新率: {2}",
    "\n\nThis video: {0:.3f} fps → best match {1} Hz":
        "\n\n当前视频 {0:.3f} fps → 推荐 {1}Hz",
    "Display mode":
        "显示模式",
    "External #{0}":
        "外部 #{0}",
    " (image-based)":
        " (图形字幕)",
    "Embedded #{0}: {1}{2}":
        "内嵌 #{0}: {1}{2}",
    "untitled":
        "未命名",
    "Subtitles: off":
        "字幕: 关闭",
    "Subtitles: {0}":
        "字幕: {0}",
    "Couldn't load subtitles: {0}":
        "字幕加载失败: {0}",
    "Choose a subtitle file":
        "选择字幕文件",
    "Subtitles (*.srt *.ass *.ssa *.vtt *.sup *.sub *.idx);;All files (*)":
        "字幕 (*.srt *.ass *.ssa *.vtt *.sup *.sub *.idx);;所有文件 (*)",
    "Off":
        "关闭字幕",
    "Subtitle files":
        "外部字幕",
    "Embedded subtitles":
        "内嵌字幕",
    "Load a subtitle file…":
        "加载字幕文件…",
    "Show 0.1 s earlier (Z)":
        "字幕提前 0.1 秒 (Z)",
    "Show 0.1 s later (X)":
        "字幕延后 0.1 秒 (X)",
    "Reset delay (now {0:+.2f} s)":
        "重置延迟 (当前 {0:+.2f}s)",
    "Subtitle settings…":
        "字幕设置…",
    "The language changes the next time you start the player":
        "将在下次启动播放器时切换语言",
    "Same as Windows":
        "跟随系统",
    "Update automatically":
        "自动更新",
    "Check for updates (this is {0})":
        "检查更新 (当前 {0})",
    "This is the latest version ({0})":
        "已经是最新版本 ({0})",
    "Checking for updates…":
        "正在检查更新…",
    "Version {0} is available":
        "有新版本 {0}",
    "Version {0} is available · Update now":
        "有新版本 {0} · 立即更新",
    "Version {0} is ready · Update now":
        "新版本 {0} 已就绪 · 立即更新",
    "Otherwise it is installed when you close the player":
        "不点也行：关闭播放器时会自动安装",
    "Couldn't update: {0}":
        "更新失败：{0}",
    "Downloading the update…":
        "正在下载更新…",
    "Installing the update…":
        "正在安装更新…",
    "the installation was cancelled or failed":
        "安装已取消或失败",
    "This desktop doesn't let apps change the refresh rate":
        "当前桌面环境不支持切换刷新率",
    "the installer could not be started":
        "无法启动安装程序",
}

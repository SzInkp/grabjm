# grabjm

JM 漫画下载与 PDF 转换工具。

## 使用方法

1. 安装 Python 3（安装时启用 Python Launcher，或确保 `py` 命令可用）。
2. 双击 `启动工具.cmd`。脚本会根据 `requirements.txt` 安装依赖，再启动程序。
3. 输入专辑 ID、登录信息和 PDF 保存目录，开始下载和转换。

`vendor/` 是本机依赖目录，不需要上传到 GitHub；使用者通过 `pip` 安装 `requirements.txt` 中的依赖。下载文件、个人设置和临时目录也会被 `.gitignore` 排除。密码使用 Windows DPAPI 加密保存在本机 `settings.json` 中，请勿上传该文件。

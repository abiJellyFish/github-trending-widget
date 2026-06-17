# GitHub Trending Widget

Windows 桌面悬浮窗，展示 GitHub 热门仓库。支持默认趋势 / 24 小时 / 7 天三种时间范围。

## 运行

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 运行
python github_trending_widget.py

# 或双击 run.bat
```

## 打包为 exe

```bash
# 双击 build_exe.bat
# 或在终端执行
pyinstaller --onefile --noconsole --name GitHubTrendingWidget github_trending_widget.py
```

生成的文件在 `dist/GitHubTrendingWidget.exe`。

## 使用

- **拖动**: 点击窗口空白区域拖动
- **关闭**: 点击右上角 X
- **刷新**: 点击 Refresh 按钮
- **24 hours**: 查看过去 24 小时新创建的热门仓库
- **1 week**: 查看过去 7 天新创建的热门仓库
- **打开仓库**: 点击仓库名或链接在浏览器中打开

## 技术栈

- Python 3.11+
- PySide6 (Qt for Python)
- GitHub Search API

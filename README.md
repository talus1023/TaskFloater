# 📋 TaskFloater

桌面悬浮任务管理 · Daily / Weekly / Workflow

右键托盘退出 · 右下角悬浮药丸点开展开

---

## 功能

| 本日 | 每周/下周 | 流程 | 其他 |
|------|-----------|------|------|
| 每日任务，次日重置存档 | 按周管理，自动推移 | 模板带步骤，一键添加到本日/本周 | 子任务、倒计时、6主题、深/浅模式 |

数据存于 `%APPDATA%\TaskFloater\data.json`

---

## 使用

```bash
pip install PySide6-Essentials
python task_float.py
```

打包 exe：`pip install pyinstaller && pyinstaller --noconsole --onefile --name TaskFloater task_float.py`

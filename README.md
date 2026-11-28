# 📖 Local Comic Reader

轻量级本地与局域网流式漫画、小说、画册与视频阅读器。

[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg?style=flat-square)](LICENSE)

## 主要特性

- **全格式本地流式阅读**：支持 `.zip` / `.cbz` 压缩包、`.pdf`、散图文件夹、`.txt` / `.epub` / `.mobi` / `.azw3` / `.md` 电子书以及 `.mp4` / `.mkv` / `.webm` 视频（HTTP Range 206 流式播放）。
- **多端访问与远程直连**：同一局域网 Wi-Fi 浏览器直接访问；支持 IPv6 / DDNS 远程直连与密码鉴权锁。
- **阅读与书库体验**：支持单页 / 双页 / 条漫模式、RTL/LTR 切换、触屏手势缩放、弱网 WebP 加速、收藏/分类管理以及按名称/时间/大小排序。
- **外观与语言**：支持暗色 / 亮色 / 跟随系统无闪烁切换与中英双语界面。
- **E-Hentai 在线检索与下载**：支持通过代理搜索 E-Hentai，支持中英标签模糊搜索与双语翻译、详情标签点选联动，以及单本下载（散图或打包 ZIP）自动加入本地书架。

## 主界面截图

![主界面](docs/screenshot-main.png)

## 使用方法

- **Windows**：双击根目录 `run.bat`
- **macOS / Linux**：
  ```bash
  chmod +x run.sh
  ./run.sh
  ```
- **手动启动**：
  ```bash
  pip install -r requirements.txt
  python run.py
  ```

启动后浏览器会自动打开 `http://127.0.0.1:7891`。点击右上角「书架管理」添加本地目录，即可在电脑或同局域网下的手机/平板直接浏览阅读。

## 技术栈

- **后端**：Python 3.9+、FastAPI、Uvicorn、PyMuPDF、Pillow、httpx、BeautifulSoup4
- **前端**：Vue 3（Zero-Build，无构建依赖）、Tailwind CSS

## License

[MIT](LICENSE)

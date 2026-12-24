![PDF 合并器图标](assets/pdf_merger.svg)

# PDF 合并器

轻量、离线、无广告的 Windows 桌面 PDF 合并工具。

![平台](https://img.shields.io/badge/平台-Windows%2064%20位-4F6BED)
![版本](https://img.shields.io/badge/版本-v1.1.0-22C55E)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![许可证](https://img.shields.io/badge/许可证-MIT-blue)

## 项目简介

**PDF 合并器**是一个使用 Python 和 Tkinter 编写的中文桌面程序，用来把多个 PDF 按照指定顺序合并成一个文件。

它专注于 PDF 合并这一件小事：界面简单、完全离线、不修改原始文件，适合日常办公、整理课程资料或归档扫描件。核心合并能力基于 [pypdf](https://pypdf.readthedocs.io/)，拖放能力基于 [tkinterdnd2](https://github.com/petasis/tkinterdnd2)，并可通过 PyInstaller 打包成无需安装 Python 的单文件 Windows 程序。

## 主要功能（v1.1）

- **批量添加与拖放导入**：点击“＋ 添加 PDF”选择多个文件，或直接把 PDF 文件、整个文件夹拖进窗口
- **灵活排序**：在列表中直接拖动行排序，或使用“↑ 上移 / ↓ 下移”；支持多选后批量移除
- **页码范围**：为每个文件单独设置要合并的页面，例如 `1-3,5`、`全部`；不设置则合并整份文件
- **保留书签**：为每份源文件生成顶层书签，并保留源 PDF 内的多级书签（跳过的页面会自动忽略）
- **加密 PDF 支持**：遇到需要打开密码的文件时最多可输入 3 次密码，密码只保存在内存中、不写入设置
- **可取消合并**：合并过程中可随时取消，程序会清理临时文件，不改动已有输出文件
- **安全写入**：先写入临时文件，成功后再原子替换目标文件，并保护源文件不被覆盖
- **记住目录**：自动记住上次添加和保存的文件夹，下次打开更快
- **清晰引导**：空列表有操作提示，右键菜单可打开文件 / 设置页码范围 / 打开所在文件夹，合并完成后询问是否打开结果
- **本地处理**：所有内容仅在本机处理，不联网、不上传文件
- **快捷操作**：支持 `Ctrl + O` 添加、`Delete` 移除、`Alt + ↑/↓` 排序、`F2` 设置页码、`Ctrl + L` 清空、`Ctrl + Enter` 合并

## 界面说明

```text
┌────────────────────────────────────────────────────────────────────┐
│  PDF 合并器 v1.1.0                                                 │
│  把多个 PDF 按你的顺序，合并成一个文件                              │
├────────────────────────────────────────────────────────────────────┤
│ [＋ 添加 PDF] [移除所选] [清空列表] [页码范围…]  [↑ 上移] [↓ 下移] [开始合并] │
│ 按从上到下的顺序合并；拖动行可排序，双击可打开或编辑页码。 2 个文件 · 312 页 │
├────────────────────────────────────────────────────────────────────┤
│ 顺序 │ 文件名称            │ 页数 │ 合并范围 │ 所在文件夹           │
│ 1    │ 第一部分.pdf        │  12  │ 全部     │ C:\Documents\PDF     │
│ 2    │ 第二部分.pdf        │   8  │ 1-3,5    │ C:\Documents\PDF     │
├────────────────────────────────────────────────────────────────────┤
│ 保存为 [ C:\Documents\PDF\合并结果.pdf              ] [浏览…] [打开输出] │
│ [进度条与状态提示]                                                  │
└────────────────────────────────────────────────────────────────────┘
```

> “开始合并”按钮固定在上方列表工具栏最右侧；合并期间会切换为“取消合并”。

## 下载与使用

### 直接下载 EXE

前往 [Releases](https://github.com/uahz/pdf-merger/releases/latest) 下载最新版 Windows 64 位程序，解压后双击运行即可，无需安装 Python。

也可以查看离线版 [`使用说明.txt`](使用说明.txt)。

### 使用步骤

1. 运行 `PDF合并器.exe`（或源码运行 `python app.py`）。
2. 点击“＋ 添加 PDF”选择一个或多个文件，或直接把 PDF / 文件夹拖进窗口。
3. 拖动列表行，或使用“↑ 上移 / ↓ 下移”调整合并顺序。
4. 如需只合并部分页面：双击该行的“合并范围”列，或选中后点击“页码范围…”，输入如 `1-3,5`；留空或输入“全部”表示合并整份文件。
5. 在“保存为”处设置输出位置。
6. 点击列表工具栏最右侧的“开始合并”，等待进度完成；完成后可直接打开合并结果。

### 页码范围写法

| 写法 | 含义 |
| --- | --- |
| 留空 / `全部` | 合并该文件的全部页面 |
| `3` | 只合并第 3 页 |
| `3,1` | 按给定顺序只合并第 3 页、第 1 页 |
| `1-3` | 合并第 1 到第 3 页 |
| `1-3,5` | 合并第 1、2、3、5 页 |
| `1，3；5` | 支持中文逗号、分号与全角数字 |

页码范围超出总页数或格式错误时，程序会给出中文提示，不会开始合并。

## 快速开始（源码）

环境要求：Windows 64 位、Python 3.11 或更高版本，并包含 Tk 组件（Windows 官方 Python 安装包默认包含）。

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

### 运行测试

```powershell
python -m unittest discover -s tests -v
```

当前包含 **20 项**自动化测试，覆盖合并顺序、页码范围解析与自定义页序、书签保留、加密 PDF 密码、取消后的临时文件清理、原子输出、源文件保护、重复输入、损坏/空白 PDF、设置持久化等场景。

### 打包为 EXE

```powershell
pip install -r requirements-build.txt
python build.py
```

脚本会自动生成应用图标，并在项目根目录输出单文件程序 `PDF合并器.exe`。打包配置已显式收集 `tkinterdnd2` 及其 TkDnD 组件；如果运行环境缺少拖放组件，程序会自动降级为普通窗口，其余功能不受影响。

## 自动发布

仓库配置了 GitHub Actions 工作流 [`.github/workflows/build.yml`](.github/workflows/build.yml)：

1. 在 Windows 运行器上运行全部自动化测试；
2. 打包 `PDF合并器.exe` 并生成源码压缩包、`SHA256SUMS.txt`；
3. 读取 `pdf_merger.py` 中的 `APP_VERSION`，若对应版本 Release 不存在，则自动创建 GitHub Release 并上传 EXE、源码包和校验文件。

因此推送代码到 `main` 后，最新构建会自动出现在 [Releases](https://github.com/uahz/pdf-merger/releases) 页面。

## 项目结构

```text
.
├─ app.py                      # 中文 Tkinter 桌面界面
├─ pdf_merger.py               # PDF 检查、页码范围解析与合并核心逻辑
├─ settings.py                 # 记住最近目录（不保存密码）
├─ build.py                    # 图标生成与 PyInstaller 打包脚本
├─ tests/
│  ├─ test_pdf_merger.py       # 核心逻辑自动化测试
│  └─ test_settings.py         # 设置模块测试
├─ assets/
│  └─ pdf_merger.svg           # 项目图标（矢量）
├─ .github/workflows/build.yml # 自动测试、打包与发布
├─ CHANGELOG.md                # 版本更新记录
├─ requirements.txt            # 运行依赖
├─ requirements-build.txt      # 构建与打包依赖
├─ 使用说明.txt
└─ README.md
```

## 设计说明

- **前后端分离**：`pdf_merger.py` 只负责检查与合并，不依赖界面，方便测试和复用。
- **原子替换**：先写入目标目录中的临时文件，再使用 `os.replace` 替换输出文件，取消或失败时不会破坏已有输出文件。
- **隐私优先**：合并全程离线；加密 PDF 的密码只保留在当前会话内存中，不写入日志或设置文件。
- **设置位置**：最近输入 / 输出目录保存在 `%APPDATA%\PDFMerger\settings.json`，可通过环境变量 `PDF_MERGER_SETTINGS_DIR` 重定向。
- **构建产物不入库**：仓库不提交打包 EXE、虚拟环境或压缩包，构建产物已写入 `.gitignore`，由 GitHub Actions 自动发布到 Releases。

## 已知限制

- 打包后的 EXE 面向 Windows 64 位系统。
- 加密 PDF 每次运行都需要重新输入打开密码（程序不会保存密码）。
- 合并不会进行 OCR、压缩或页面编辑。
- 自行打包的程序没有商业代码签名证书，Windows 可能在首次运行时显示安全提示（选择“更多信息 → 仍要运行”即可）。
- 当前暂未提供 MSI 安装包、命令行批处理模式与自动更新。

## 版本记录

详见 [`CHANGELOG.md`](CHANGELOG.md)。当前版本：**v1.1.0**。

## 开源许可证

本项目采用 [MIT License](LICENSE) 开源，欢迎提交 Issue 或改进建议。
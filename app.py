"""Windows 桌面版 PDF 合并器。"""

from __future__ import annotations

import os
import queue
import sys
import threading
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from pdf_merger import (
    APP_VERSION,
    MergeCancelled,
    MergeResult,
    PdfFileInfo,
    PdfMergeError,
    PdfPasswordRequired,
    inspect_pdf,
    merge_pdfs,
    parse_page_ranges,
)
from settings import load_settings, save_settings

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:  # pragma: no cover - 缺少拖放库时自动降级为普通窗口
    DND_FILES = None
    TkinterDnD = None


APP_NAME = "PDF 合并器"
FONT_NAME = "Microsoft YaHei UI"
COLOR_BACKGROUND = "#F4F7FB"
COLOR_CARD = "#FFFFFF"
COLOR_TEXT = "#172033"
COLOR_MUTED = "#667085"
COLOR_ACCENT = "#4F6BED"
COLOR_ACCENT_ACTIVE = "#3D56D4"
COLOR_BORDER = "#E2E8F0"
COLOR_DANGER = "#D64545"
COLOR_DANGER_ACTIVE = "#B83232"


@dataclass(slots=True)
class PdfItem:
    info: PdfFileInfo
    page_spec: str = ""
    password: str | None = None


def resource_path(relative_path: str) -> Path:
    """同时兼容源码运行和 PyInstaller 单文件运行。"""
    base_path = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base_path / relative_path


def path_key(path: str | os.PathLike[str]) -> str:
    return os.path.normcase(os.path.abspath(os.fspath(path)))


class PdfMergerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.files: list[PdfItem] = []
        self.events: queue.Queue[tuple] = queue.Queue()
        self.settings = load_settings()
        self.is_merging = False
        self.cancel_requested = False
        self.cancel_event: threading.Event | None = None
        self._poll_job: str | None = None
        self._window_icon: tk.PhotoImage | None = None
        self._drag_index: int | None = None
        self._drag_active = False
        self.dnd_enabled = bool(
            DND_FILES is not None and hasattr(root, "drop_target_register")
        )

        self.output_var = tk.StringVar()
        self.summary_var = tk.StringVar(value="0 个文件 · 0 页")
        self.status_var = tk.StringVar(value="请添加至少两个 PDF 文件")
        self.progress_var = tk.DoubleVar(value=0)

        self._configure_window()
        self._configure_styles()
        self._build_interface()
        self._enable_drag_and_drop()
        self._bind_shortcuts()
        self.output_var.trace_add("write", lambda *_: self._refresh_controls())
        self._refresh_controls()

    def _configure_window(self) -> None:
        self.root.title(APP_NAME)
        self.root.configure(background=COLOR_BACKGROUND)
        self.root.minsize(820, 580)
        self._center_window(940, 680)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        icon_path = resource_path("assets/pdf_merger.png")
        if icon_path.is_file():
            try:
                self._window_icon = tk.PhotoImage(file=str(icon_path))
                self.root.iconphoto(True, self._window_icon)
            except tk.TclError:
                pass

    def _center_window(self, width: int, height: int) -> None:
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = max(0, (screen_width - width) // 2)
        y = max(0, (screen_height - height) // 2 - 20)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")

        style.configure(
            "TButton",
            font=(FONT_NAME, 10),
            padding=(12, 8),
            background="#EEF2F7",
            foreground=COLOR_TEXT,
            bordercolor=COLOR_BORDER,
            focuscolor=COLOR_ACCENT,
        )
        style.map(
            "TButton",
            background=[("active", "#E2E8F0"), ("disabled", "#F1F5F9")],
            foreground=[("disabled", "#A0AEC0")],
        )
        style.configure(
            "Accent.TButton",
            font=(FONT_NAME, 11, "bold"),
            padding=(20, 11),
            background=COLOR_ACCENT,
            foreground="#FFFFFF",
            bordercolor=COLOR_ACCENT,
        )
        style.map(
            "Accent.TButton",
            background=[("active", COLOR_ACCENT_ACTIVE), ("disabled", "#B7C3F5")],
            foreground=[("disabled", "#F8FAFC")],
            bordercolor=[("active", COLOR_ACCENT_ACTIVE), ("disabled", "#B7C3F5")],
        )
        style.configure(
            "Danger.TButton",
            font=(FONT_NAME, 11, "bold"),
            padding=(20, 11),
            background=COLOR_DANGER,
            foreground="#FFFFFF",
            bordercolor=COLOR_DANGER,
        )
        style.map(
            "Danger.TButton",
            background=[("active", COLOR_DANGER_ACTIVE), ("disabled", "#F0B8B8")],
            foreground=[("disabled", "#FFF5F5")],
            bordercolor=[("active", COLOR_DANGER_ACTIVE), ("disabled", "#F0B8B8")],
        )
        style.configure(
            "Treeview",
            font=(FONT_NAME, 10),
            rowheight=34,
            background="#FFFFFF",
            fieldbackground="#FFFFFF",
            foreground=COLOR_TEXT,
            bordercolor=COLOR_BORDER,
            borderwidth=0,
        )
        style.configure(
            "Treeview.Heading",
            font=(FONT_NAME, 10, "bold"),
            padding=(8, 9),
            background="#F8FAFC",
            foreground="#475467",
            bordercolor=COLOR_BORDER,
        )
        style.map(
            "Treeview",
            background=[("selected", "#E7EDFF")],
            foreground=[("selected", "#243B8F")],
        )
        style.configure(
            "TEntry",
            font=(FONT_NAME, 10),
            padding=9,
            fieldbackground="#FFFFFF",
            foreground=COLOR_TEXT,
            bordercolor=COLOR_BORDER,
        )
        style.map("TEntry", bordercolor=[("focus", COLOR_ACCENT)])
        style.configure(
            "Horizontal.TProgressbar",
            background=COLOR_ACCENT,
            troughcolor="#E8EDF5",
            bordercolor="#E8EDF5",
            lightcolor=COLOR_ACCENT,
            darkcolor=COLOR_ACCENT,
        )

    def _build_interface(self) -> None:
        container = tk.Frame(self.root, background=COLOR_BACKGROUND)
        container.pack(fill="both", expand=True)
        self.container = container

        header = tk.Frame(container, background=COLOR_BACKGROUND)
        header.pack(fill="x", padx=26, pady=(20, 12))

        badge = tk.Label(
            header,
            text="PDF",
            background=COLOR_ACCENT,
            foreground="#FFFFFF",
            font=(FONT_NAME, 12, "bold"),
            padx=13,
            pady=10,
        )
        badge.pack(side="left", padx=(0, 14))

        title_group = tk.Frame(header, background=COLOR_BACKGROUND)
        title_group.pack(side="left", fill="x", expand=True)
        tk.Label(
            title_group,
            text=APP_NAME,
            background=COLOR_BACKGROUND,
            foreground=COLOR_TEXT,
            font=(FONT_NAME, 22, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_group,
            text="把多个 PDF 按你的顺序，合并成一个文件",
            background=COLOR_BACKGROUND,
            foreground=COLOR_MUTED,
            font=(FONT_NAME, 10),
        ).pack(anchor="w", pady=(3, 0))

        tk.Label(
            header,
            text=f"v{APP_VERSION}",
            background=COLOR_BACKGROUND,
            foreground=COLOR_MUTED,
            font=(FONT_NAME, 9),
        ).pack(side="right", anchor="n", pady=(4, 0))

        self.list_card = tk.Frame(
            container,
            background=COLOR_CARD,
            highlightbackground=COLOR_BORDER,
            highlightthickness=1,
        )

        toolbar = tk.Frame(self.list_card, background=COLOR_CARD)
        toolbar.pack(fill="x", padx=16, pady=(14, 8))

        self.add_button = ttk.Button(toolbar, text="＋ 添加 PDF", command=self._choose_files)
        self.add_button.pack(side="left", padx=(0, 7))
        self.remove_button = ttk.Button(toolbar, text="移除所选", command=self._remove_selected)
        self.remove_button.pack(side="left", padx=(0, 7))
        self.clear_button = ttk.Button(toolbar, text="清空列表", command=self._clear_files)
        self.clear_button.pack(side="left", padx=(0, 7))
        self.range_button = ttk.Button(toolbar, text="页码范围…", command=self._edit_page_range)
        self.range_button.pack(side="left")

        self.merge_button = ttk.Button(
            toolbar,
            text="开始合并",
            style="Accent.TButton",
            command=self._start_merge,
        )
        self.merge_button.pack(side="right", padx=(10, 0))

        self.down_button = ttk.Button(toolbar, text="↓ 下移", command=lambda: self._move_selected(1))
        self.down_button.pack(side="right", padx=(7, 0))
        self.up_button = ttk.Button(toolbar, text="↑ 上移", command=lambda: self._move_selected(-1))
        self.up_button.pack(side="right")

        hint_row = tk.Frame(self.list_card, background=COLOR_CARD)
        hint_row.pack(fill="x", padx=18, pady=(0, 10))
        drag_hint = "，也可直接拖入 PDF" if self.dnd_enabled else ""
        tk.Label(
            hint_row,
            text=f"按从上到下的顺序合并{drag_hint}；拖动行可排序，双击可打开或编辑页码。",
            background=COLOR_CARD,
            foreground=COLOR_MUTED,
            font=(FONT_NAME, 9),
        ).pack(side="left")
        tk.Label(
            hint_row,
            textvariable=self.summary_var,
            background=COLOR_CARD,
            foreground=COLOR_ACCENT,
            font=(FONT_NAME, 9, "bold"),
        ).pack(side="right")

        tree_frame = tk.Frame(self.list_card, background=COLOR_CARD)
        tree_frame.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)
        self.tree_frame = tree_frame

        columns = ("order", "name", "pages", "range", "folder")
        self.tree = ttk.Treeview(
            tree_frame,
            columns=columns,
            show="headings",
            selectmode="extended",
        )
        self.tree.heading("order", text="顺序")
        self.tree.heading("name", text="文件名称")
        self.tree.heading("pages", text="页数")
        self.tree.heading("range", text="合并范围")
        self.tree.heading("folder", text="所在文件夹")
        self.tree.column("order", width=52, minwidth=46, anchor="center", stretch=False)
        self.tree.column("name", width=215, minwidth=130, anchor="w")
        self.tree.column("pages", width=58, minwidth=52, anchor="center", stretch=False)
        self.tree.column("range", width=92, minwidth=70, anchor="center", stretch=False)
        self.tree.column("folder", width=360, minwidth=160, anchor="w")
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.tree.tag_configure("alternate", background="#FAFBFD")
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._refresh_controls())
        self.tree.bind("<ButtonPress-1>", self._on_tree_press)
        self.tree.bind("<B1-Motion>", self._on_tree_motion)
        self.tree.bind("<ButtonRelease-1>", self._on_tree_release)
        self.tree.bind("<Double-1>", self._on_tree_double_click)
        self.tree.bind("<Button-3>", self._on_tree_context_menu)

        vertical_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        vertical_scroll.grid(row=0, column=1, sticky="ns")
        horizontal_scroll = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        horizontal_scroll.grid(row=1, column=0, sticky="ew")
        self.tree.configure(
            yscrollcommand=vertical_scroll.set,
            xscrollcommand=horizontal_scroll.set,
        )

        empty_lines = ["还没有 PDF 文件"]
        empty_lines.append(
            "点击“＋ 添加 PDF”，或把 PDF 拖进窗口"
            if self.dnd_enabled
            else "点击“＋ 添加 PDF”，一次可多选"
        )
        empty_lines.append("添加至少两个文件后即可开始合并")
        self.empty_state = tk.Label(
            tree_frame,
            text="\n".join(empty_lines),
            background=COLOR_CARD,
            foreground=COLOR_MUTED,
            font=(FONT_NAME, 11),
            justify="center",
            pady=12,
        )
        self.empty_state.place(relx=0.5, rely=0.47, anchor="center")
        self.empty_state.lift()

        self._build_context_menu()

        output_card = tk.Frame(
            container,
            background=COLOR_CARD,
            highlightbackground=COLOR_BORDER,
            highlightthickness=1,
        )

        output_row = tk.Frame(output_card, background=COLOR_CARD)
        output_row.pack(fill="x", padx=16, pady=(14, 10))
        tk.Label(
            output_row,
            text="保存为",
            background=COLOR_CARD,
            foreground=COLOR_TEXT,
            font=(FONT_NAME, 10, "bold"),
        ).pack(side="left", padx=(0, 12))
        self.browse_button = ttk.Button(output_row, text="浏览…", command=self._browse_output)
        self.browse_button.pack(side="right")
        self.open_output_button = ttk.Button(
            output_row,
            text="打开输出",
            command=self._open_output,
        )
        self.open_output_button.pack(side="right", padx=(0, 8))
        self.output_entry = ttk.Entry(output_row, textvariable=self.output_var)
        self.output_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))

        action_row = tk.Frame(output_card, background=COLOR_CARD)
        action_row.pack(fill="x", padx=16, pady=(0, 14))

        status_group = tk.Frame(action_row, background=COLOR_CARD)
        status_group.pack(side="left", fill="x", expand=True)
        self.progress = ttk.Progressbar(
            status_group,
            orient="horizontal",
            mode="determinate",
            maximum=100,
            variable=self.progress_var,
        )
        self.progress.pack(fill="x")
        self.status_label = tk.Label(
            status_group,
            textvariable=self.status_var,
            background=COLOR_CARD,
            foreground=COLOR_MUTED,
            font=(FONT_NAME, 9),
            anchor="w",
        )
        self.status_label.pack(fill="x", pady=(7, 0))

        footer = tk.Label(
            container,
            text="所有处理均在本机完成，不会上传文件；密码仅保存在内存中",
            background=COLOR_BACKGROUND,
            foreground=COLOR_MUTED,
            font=(FONT_NAME, 9),
        )
        # 先固定底部区域，再让中间列表占用剩余空间，避免窗口变矮时底栏被挤出。
        footer.pack(side="bottom", pady=(0, 12))
        output_card.pack(side="bottom", fill="x", padx=26, pady=(0, 12))
        self.list_card.pack(fill="both", expand=True, padx=26, pady=(0, 12))

    def _build_context_menu(self) -> None:
        self.context_menu = tk.Menu(self.root, tearoff=False)
        self.context_menu.add_command(label="打开文件", command=self._open_selected_file)
        self.context_menu.add_command(label="设置页码范围…", command=self._edit_page_range)
        self.context_menu.add_command(label="打开所在文件夹", command=self._open_selected_folder)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="移除所选", command=self._remove_selected)

    def _enable_drag_and_drop(self) -> None:
        if not self.dnd_enabled:
            return
        try:
            # 只注册顶层窗口一次，子控件的虚拟事件会沿 bindtags 汇聚到这里。
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind("<<Drop>>", self._on_drop_files)
        except Exception:
            self.dnd_enabled = False

    def _on_drop_files(self, event: tk.Event) -> str:
        if self.is_merging:
            return "refuse_drop"
        try:
            raw_paths = self.root.tk.splitlist(event.data)
        except (tk.TclError, AttributeError):
            raw_paths = [getattr(event, "data", "")]

        expanded_paths: list[str] = []
        for raw_path in raw_paths:
            text = str(raw_path).strip()
            if not text:
                continue
            path = Path(text)
            if path.is_dir():
                pdf_children = sorted(
                    (child for child in path.iterdir() if child.is_file() and child.suffix.lower() == ".pdf"),
                    key=lambda child: child.name.lower(),
                )
                expanded_paths.extend(str(child) for child in pdf_children)
            else:
                expanded_paths.append(text)

        if not expanded_paths:
            self.status_var.set("没有找到可添加的 PDF 文件")
        else:
            self._add_paths(expanded_paths)
        return getattr(event, "action", "copy")

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-o>", lambda _event: self._choose_files())
        self.root.bind("<Control-Return>", lambda _event: self._start_merge())
        self.root.bind("<F2>", lambda _event: self._edit_page_range())
        self.root.bind("<Control-l>", lambda _event: self._clear_files())
        self.tree.bind("<Delete>", self._delete_from_keyboard)
        self.tree.bind("<Alt-Up>", lambda _event: self._move_selected(-1))
        self.tree.bind("<Alt-Down>", lambda _event: self._move_selected(1))

    def _delete_from_keyboard(self, _event: tk.Event) -> str:
        self._remove_selected()
        return "break"

    def _selected_indices(self) -> list[int]:
        return sorted(int(item_id) for item_id in self.tree.selection())

    def _ready_status(self) -> str:
        if not self.files:
            return "请添加至少两个 PDF 文件"
        missing = 2 - len(self.files)
        if missing > 0:
            return f"已添加 {len(self.files)} 个文件，还需添加 {missing} 个 PDF 才能合并"
        return "文件已就绪，点击上方“开始合并”即可生成"

    def _refresh_list(self, select_index: int | None = None) -> None:
        self.tree.delete(*self.tree.get_children())
        for index, item in enumerate(self.files):
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    index + 1,
                    item.info.path.name,
                    item.info.page_count,
                    item.page_spec.strip() or "全部",
                    str(item.info.path.parent),
                ),
                tags=("alternate",) if index % 2 else (),
            )

        total_pages = sum(item.info.page_count for item in self.files)
        selected_pages = 0
        has_custom_range = False
        for item in self.files:
            try:
                chosen = len(parse_page_ranges(item.page_spec, item.info.page_count))
            except PdfMergeError:
                chosen = item.info.page_count
            selected_pages += chosen
            if item.page_spec.strip() or chosen != item.info.page_count:
                has_custom_range = True

        summary = f"{len(self.files)} 个文件 · {total_pages} 页"
        if has_custom_range:
            summary += f" · 将合并 {selected_pages} 页"
        self.summary_var.set(summary)

        if self.files:
            self.empty_state.place_forget()
        else:
            self.empty_state.place(relx=0.5, rely=0.47, anchor="center")
            self.empty_state.lift()

        if select_index is not None and 0 <= select_index < len(self.files):
            item_id = str(select_index)
            self.tree.selection_set(item_id)
            self.tree.focus(item_id)
            self.tree.see(item_id)
        self._refresh_controls()

    def _set_button_state(self, button: ttk.Button, enabled: bool) -> None:
        button.configure(state="normal" if enabled else "disabled")

    def _output_path_value(self) -> Path | None:
        raw = self.output_var.get().strip()
        if not raw:
            return None
        try:
            return Path(raw).expanduser()
        except (OSError, ValueError):
            return None

    def _refresh_controls(self) -> None:
        if not hasattr(self, "merge_button"):
            return
        selected = self._selected_indices()
        if self.is_merging:
            self._set_button_state(self.merge_button, not self.cancel_requested)
            for button in (
                self.add_button,
                self.remove_button,
                self.clear_button,
                self.range_button,
                self.up_button,
                self.down_button,
                self.browse_button,
                self.open_output_button,
            ):
                self._set_button_state(button, False)
            self.output_entry.configure(state="disabled")
            self.tree.configure(selectmode="none")
            return

        enabled = True
        self.merge_button.configure(
            text="开始合并",
            style="Accent.TButton",
            command=self._start_merge,
        )
        output_path = self._output_path_value()
        output_exists = bool(output_path and output_path.is_file())

        self._set_button_state(self.add_button, enabled)
        self._set_button_state(self.remove_button, enabled and bool(selected))
        self._set_button_state(self.clear_button, enabled and bool(self.files))
        self._set_button_state(self.range_button, enabled and len(selected) == 1)
        self._set_button_state(self.up_button, enabled and len(selected) == 1 and selected[0] > 0)
        self._set_button_state(
            self.down_button,
            enabled and len(selected) == 1 and selected[0] < len(self.files) - 1,
        )
        self._set_button_state(
            self.merge_button,
            enabled and len(self.files) >= 2 and bool(self.output_var.get().strip()),
        )
        self._set_button_state(self.browse_button, enabled)
        self._set_button_state(self.open_output_button, enabled and output_exists)
        self.output_entry.configure(state="normal" if enabled else "disabled")
        self.tree.configure(selectmode="extended" if enabled else "none")

    def _remember_directory(self, key: str, directory: Path | str) -> None:
        path = Path(directory)
        if not path.is_dir():
            return
        normalized = str(path)
        if self.settings.get(key) == normalized:
            return
        self.settings[key] = normalized
        save_settings(self.settings)

    def _initial_input_directory(self) -> str:
        candidates = []
        if self.files:
            candidates.append(self.files[-1].info.path.parent)
        saved = self.settings.get("last_input_dir")
        if saved:
            candidates.append(Path(saved))
        for candidate in candidates:
            if candidate.is_dir():
                return str(candidate)
        return str(Path.home())

    def _set_default_output(self) -> None:
        if self.output_var.get().strip() or not self.files:
            return
        source_keys = {path_key(item.info.path) for item in self.files}
        candidate = self.files[0].info.path.parent / "合并结果.pdf"
        counter = 2
        while path_key(candidate) in source_keys:
            candidate = self.files[0].info.path.parent / f"合并结果_{counter}.pdf"
            counter += 1
        self.output_var.set(str(candidate))

    def _choose_files(self) -> None:
        if self.is_merging:
            return
        selected_paths = filedialog.askopenfilenames(
            parent=self.root,
            title="选择要合并的 PDF（可多选）",
            initialdir=self._initial_input_directory(),
            filetypes=[("PDF 文件", "*.pdf"), ("所有文件", "*.*")],
        )
        if selected_paths:
            self._add_paths(selected_paths)

    def _load_pdf_item(self, raw_path: str) -> PdfItem | None:
        pdf_path = Path(raw_path).expanduser()
        try:
            info = inspect_pdf(pdf_path)
        except PdfPasswordRequired:
            for attempt in range(3):
                if attempt == 0:
                    prompt = f"“{pdf_path.name}”已加密，请输入打开密码："
                else:
                    prompt = f"密码不正确，请重新输入“{pdf_path.name}”的打开密码："
                password = simpledialog.askstring(
                    "输入 PDF 密码",
                    prompt,
                    show="*",
                    parent=self.root,
                )
                if password is None:
                    return None
                try:
                    info = inspect_pdf(pdf_path, password=password)
                except PdfPasswordRequired:
                    continue
                return PdfItem(info=info, password=password)
            raise PdfMergeError(f"“{pdf_path.name}”密码不正确，未添加。")
        return PdfItem(info=info)

    def _add_paths(self, paths: tuple[str, ...] | list[str]) -> None:
        if self.is_merging:
            return
        existing_keys = {path_key(item.info.path) for item in self.files}
        errors: list[str] = []
        added = 0
        duplicate_count = 0
        first_added_directory: Path | None = None

        for raw_path in paths:
            raw_text = os.fspath(raw_path)
            if not raw_text.strip():
                continue
            try:
                key = path_key(raw_text)
            except (OSError, ValueError):
                continue
            if key in existing_keys:
                duplicate_count += 1
                continue
            try:
                item = self._load_pdf_item(raw_text)
            except PdfMergeError as exc:
                errors.append(str(exc))
                continue
            if item is None:
                continue
            self.files.append(item)
            existing_keys.add(key)
            added += 1
            if first_added_directory is None:
                first_added_directory = item.info.path.parent

        if first_added_directory is not None:
            self._remember_directory("last_input_dir", first_added_directory)
        self._set_default_output()
        self._refresh_list()

        if errors:
            details = "\n".join(errors[:6])
            if len(errors) > 6:
                details += f"\n……另有 {len(errors) - 6} 个文件未添加"
            messagebox.showwarning("部分文件未添加", details, parent=self.root)

        if added:
            missing = 2 - len(self.files)
            if missing > 0:
                message = f"已添加 {added} 个文件，还需添加 {missing} 个 PDF 才能合并"
            else:
                message = f"已添加 {added} 个文件，点击“开始合并”即可生成"
            if duplicate_count:
                message += f"（另跳过 {duplicate_count} 个重复文件）"
            self.status_var.set(message)
        elif duplicate_count:
            self.status_var.set(f"已跳过 {duplicate_count} 个重复文件")
        elif not errors:
            self.status_var.set("没有找到可添加的 PDF 文件")

    def _remove_selected(self) -> None:
        if self.is_merging:
            return
        selected = self._selected_indices()
        if not selected:
            return
        for index in reversed(selected):
            del self.files[index]
        self._refresh_list()
        self.status_var.set(f"已移除 {len(selected)} 个文件。{self._ready_status()}")

    def _clear_files(self) -> None:
        if self.is_merging or not self.files:
            return
        self.files.clear()
        self.progress_var.set(0)
        self._refresh_list()
        self.status_var.set(self._ready_status())

    def _move_selected(self, direction: int) -> str:
        if self.is_merging:
            return "break"
        selected = self._selected_indices()
        if len(selected) != 1:
            return "break"
        old_index = selected[0]
        new_index = old_index + direction
        if not 0 <= new_index < len(self.files):
            return "break"

        self.files[old_index], self.files[new_index] = self.files[new_index], self.files[old_index]
        self._refresh_list(select_index=new_index)
        self.status_var.set(f"已将文件移动到第 {new_index + 1} 位")
        return "break"

    def _on_tree_press(self, event: tk.Event) -> None:
        if self.is_merging:
            return
        region = self.tree.identify_region(event.x, event.y)
        if region not in ("cell", "tree"):
            return
        row_id = self.tree.identify_row(event.y)
        self._drag_index = int(row_id) if row_id else None
        self._drag_active = False

    def _on_tree_motion(self, event: tk.Event) -> None:
        if self._drag_index is None or self.is_merging:
            return
        row_id = self.tree.identify_row(event.y)
        if not row_id:
            return
        target_index = int(row_id)
        if target_index == self._drag_index:
            return
        if not (0 <= self._drag_index < len(self.files)):
            return
        if not 0 <= target_index < len(self.files):
            return
        item = self.files.pop(self._drag_index)
        self.files.insert(target_index, item)
        self._drag_index = target_index
        self._drag_active = True
        self.tree.configure(cursor="fleur")
        self._refresh_list(select_index=target_index)

    def _on_tree_release(self, _event: tk.Event) -> None:
        if self._drag_index is None:
            return
        was_dragging = self._drag_active
        self._drag_index = None
        self._drag_active = False
        if self.tree.cget("cursor") != "":
            self.tree.configure(cursor="")
        if was_dragging:
            self.status_var.set("已调整合并顺序")

    def _on_tree_double_click(self, event: tk.Event) -> str:
        if self.is_merging:
            return "break"
        row_id = self.tree.identify_row(event.y)
        if not row_id:
            return "break"
        column = self.tree.identify_column(event.x)
        index = int(row_id)
        self.tree.selection_set(row_id)
        self.tree.focus(row_id)
        self._refresh_controls()
        if column == "#4":
            self._edit_page_range(index)
        else:
            self._open_item(index)
        return "break"

    def _on_tree_context_menu(self, event: tk.Event) -> str:
        if self.is_merging:
            return "break"
        row_id = self.tree.identify_row(event.y)
        if not row_id:
            return "break"
        if row_id not in self.tree.selection():
            self.tree.selection_set(row_id)
            self.tree.focus(row_id)
        self._refresh_controls()
        selection_count = len(self._selected_indices())
        single_state = "normal" if selection_count == 1 else "disabled"
        for entry_index in (0, 1, 2):
            self.context_menu.entryconfigure(entry_index, state=single_state)
        self.context_menu.entryconfigure(4, state="normal" if selection_count else "disabled")
        try:
            self.context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.context_menu.grab_release()
        return "break"

    def _open_path(self, path: Path) -> None:
        starter = getattr(os, "startfile", None)
        if starter is None:
            messagebox.showinfo("无法打开", f"当前系统不支持直接打开：{path}", parent=self.root)
            return
        try:
            starter(str(path))
        except OSError as exc:
            messagebox.showwarning("无法打开", f"无法打开：{path}\n{exc}", parent=self.root)

    def _open_item(self, index: int) -> None:
        if not 0 <= index < len(self.files):
            return
        self._open_path(self.files[index].info.path)

    def _open_selected_file(self) -> None:
        selected = self._selected_indices()
        if len(selected) == 1:
            self._open_item(selected[0])

    def _open_selected_folder(self) -> None:
        selected = self._selected_indices()
        if len(selected) == 1:
            self._open_path(self.files[selected[0]].info.path.parent)

    def _open_output(self) -> None:
        output_path = self._output_path_value()
        if output_path is None or not output_path.is_file():
            messagebox.showinfo("尚未生成文件", "请先完成一次合并，再打开输出文件。", parent=self.root)
            return
        self._open_path(output_path)

    def _edit_page_range(self, index: int | None = None) -> None:
        if self.is_merging:
            return
        if index is None:
            selected = self._selected_indices()
            if len(selected) != 1:
                messagebox.showinfo(
                    "请选择一个文件",
                    "请先在列表中只选中一个 PDF，再设置页码范围。",
                    parent=self.root,
                )
                return
            index = selected[0]
        if not 0 <= index < len(self.files):
            return

        item = self.files[index]
        value = simpledialog.askstring(
            "设置页码范围",
            f"“{item.info.path.name}”共 {item.info.page_count} 页。\n"
            "输入页码，如 1-3,5；留空表示全部：",
            initialvalue=item.page_spec,
            parent=self.root,
        )
        if value is None:
            return

        raw = value.strip()
        if raw.lower() in {"", "全部", "全部页面", "所有页面", "all"}:
            item.page_spec = ""
            message = f"“{item.info.path.name}”将合并全部页面"
        else:
            try:
                parse_page_ranges(raw, item.info.page_count)
            except PdfMergeError as exc:
                messagebox.showerror("页码范围有误", str(exc), parent=self.root)
                return
            item.page_spec = raw
            message = f"“{item.info.path.name}”将合并页码：{raw}"

        self._refresh_list(select_index=index)
        self.status_var.set(message)

    def _browse_output(self) -> None:
        if self.is_merging:
            return
        current = self._output_path_value()
        initial_directory: Path | None = None
        if current is not None and current.parent.is_dir():
            initial_directory = current.parent
        elif self.files and self.files[0].info.path.parent.is_dir():
            initial_directory = self.files[0].info.path.parent
        else:
            saved_output = self.settings.get("last_output_dir", "")
            if saved_output and Path(saved_output).is_dir():
                initial_directory = Path(saved_output)
            else:
                initial_directory = Path.home()

        initial_file = current.name if current is not None else "合并结果.pdf"
        selected = filedialog.asksaveasfilename(
            parent=self.root,
            title="选择合并后的保存位置",
            initialdir=str(initial_directory),
            initialfile=initial_file,
            defaultextension=".pdf",
            filetypes=[("PDF 文件", "*.pdf")],
            confirmoverwrite=True,
        )
        if selected:
            self.output_var.set(selected)
            self._remember_directory("last_output_dir", Path(selected).parent)
            self.status_var.set("保存位置已设置")
            self._refresh_controls()

    def _start_merge(self) -> None:
        if self.is_merging:
            return
        if len(self.files) < 2:
            messagebox.showinfo("需要更多文件", "请至少添加两个 PDF 文件。", parent=self.root)
            return

        output = self.output_var.get().strip()
        if not output:
            messagebox.showinfo("请选择保存位置", "请先选择合并后 PDF 的保存位置。", parent=self.root)
            return
        if not output.lower().endswith(".pdf"):
            output += ".pdf"
            self.output_var.set(output)
        output_path = Path(output)
        if output_path.exists():
            overwrite = messagebox.askyesno(
                "文件已存在",
                "目标位置已有同名 PDF，是否用合并结果替换它？",
                parent=self.root,
            )
            if not overwrite:
                return

        input_paths = [item.info.path for item in self.files]
        page_ranges = [item.page_spec or None for item in self.files]
        passwords = [item.password for item in self.files]

        self.is_merging = True
        self.cancel_requested = False
        self.cancel_event = threading.Event()
        self.progress_var.set(0)
        self.status_var.set("正在检查并合并，请稍候…")
        self.merge_button.configure(
            text="取消合并",
            style="Danger.TButton",
            command=self._cancel_merge,
        )
        self._refresh_controls()

        worker = threading.Thread(
            target=self._merge_worker,
            args=(input_paths, output, page_ranges, passwords, self.cancel_event),
            daemon=True,
        )
        worker.start()
        self._poll_job = self.root.after(80, self._poll_events)

    def _cancel_merge(self) -> None:
        if not self.is_merging or self.cancel_requested:
            return
        self.cancel_requested = True
        if self.cancel_event is not None:
            self.cancel_event.set()
        self.status_var.set("正在取消合并，请稍候…")
        self.merge_button.configure(text="正在取消…")
        self._refresh_controls()

    def _merge_worker(
        self,
        input_paths: list[Path],
        output: str,
        page_ranges: list[str | None],
        passwords: list[str | None],
        cancel_event: threading.Event,
    ) -> None:
        def report_progress(completed: int, total: int) -> None:
            self.events.put(("progress", completed, total))

        try:
            result = merge_pdfs(
                input_paths,
                output,
                progress_callback=report_progress,
                page_ranges=page_ranges,
                passwords=passwords,
                cancel_event=cancel_event,
            )
        except MergeCancelled:
            self.events.put(("cancelled",))
        except PdfMergeError as exc:
            self.events.put(("error", str(exc)))
        except Exception as exc:
            self.events.put(("error", f"发生未预期的错误：{exc}"))
        else:
            self.events.put(("success", result))

    def _poll_events(self) -> None:
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break

            event_type = event[0]
            if event_type == "progress":
                _, completed, total = event
                self.progress_var.set(completed / total * 100)
                self.status_var.set(f"正在合并：已完成 {completed}/{total} 个文件")
            elif event_type == "success":
                self._handle_success(event[1])
            elif event_type == "cancelled":
                self._handle_cancelled()
            elif event_type == "error":
                self._handle_error(event[1])

        if self.is_merging:
            self._poll_job = self.root.after(80, self._poll_events)

    def _reset_merge_state(self) -> None:
        self.is_merging = False
        self.cancel_requested = False
        self.cancel_event = None
        self.merge_button.configure(
            text="开始合并",
            style="Accent.TButton",
            command=self._start_merge,
        )

    def _handle_success(self, result: MergeResult) -> None:
        self._reset_merge_state()
        self.progress_var.set(100)
        self._remember_directory("last_output_dir", result.output_path.parent)
        self.status_var.set(f"合并完成：{result.page_count} 页，已保存到 {result.output_path}")
        self._refresh_controls()

        open_file = messagebox.askyesno(
            "合并完成",
            f"已将 {result.file_count} 个 PDF 合并为 {result.page_count} 页。\n\n"
            f"保存位置：{result.output_path}\n\n是否立即打开合并后的 PDF？",
            parent=self.root,
        )
        if open_file:
            self._open_path(result.output_path)

    def _handle_cancelled(self) -> None:
        self._reset_merge_state()
        self.progress_var.set(0)
        self.status_var.set("已取消合并，原文件与目标文件均未修改")
        self._refresh_controls()

    def _handle_error(self, error_message: str) -> None:
        self._reset_merge_state()
        self.progress_var.set(0)
        self.status_var.set("合并失败，请检查文件和保存位置后重试")
        self._refresh_controls()
        messagebox.showerror("无法完成合并", error_message, parent=self.root)

    def _on_close(self) -> None:
        if self.is_merging:
            messagebox.showinfo(
                "正在合并",
                "请先点击“取消合并”，等待当前任务结束后再关闭程序。",
                parent=self.root,
            )
            return
        if self._poll_job is not None:
            self.root.after_cancel(self._poll_job)
        self.root.destroy()


def main() -> None:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Local.PDFMerger.1")
        except Exception:
            pass

    if TkinterDnD is not None and DND_FILES is not None:
        try:
            root = TkinterDnD.Tk()
        except Exception:
            root = tk.Tk()
    else:
        root = tk.Tk()

    PdfMergerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
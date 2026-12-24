"""Windows 桌面版 PDF 合并器。"""

from __future__ import annotations

import os
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from pdf_merger import MergeResult, PdfFileInfo, PdfMergeError, inspect_pdf, merge_pdfs


APP_NAME = "PDF 合并器"
FONT_NAME = "Microsoft YaHei UI"
COLOR_BACKGROUND = "#F4F7FB"
COLOR_CARD = "#FFFFFF"
COLOR_TEXT = "#172033"
COLOR_MUTED = "#667085"
COLOR_ACCENT = "#4F6BED"
COLOR_ACCENT_ACTIVE = "#3D56D4"
COLOR_BORDER = "#E2E8F0"


def resource_path(relative_path: str) -> Path:
    """同时兼容源码运行和 PyInstaller 单文件运行。"""
    base_path = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base_path / relative_path


def path_key(path: str | os.PathLike[str]) -> str:
    return os.path.normcase(os.path.abspath(os.fspath(path)))


class PdfMergerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.files: list[PdfFileInfo] = []
        self.events: queue.Queue[tuple] = queue.Queue()
        self.is_merging = False
        self._poll_job: str | None = None
        self._window_icon: tk.PhotoImage | None = None

        self.output_var = tk.StringVar()
        self.summary_var = tk.StringVar(value="0 个文件 · 0 页")
        self.status_var = tk.StringVar(value="请添加至少两个 PDF 文件")
        self.progress_var = tk.DoubleVar(value=0)

        self._configure_window()
        self._configure_styles()
        self._build_interface()
        self._bind_shortcuts()
        self.output_var.trace_add("write", lambda *_: self._refresh_controls())
        self._refresh_controls()

    def _configure_window(self) -> None:
        self.root.title(APP_NAME)
        self.root.configure(background=COLOR_BACKGROUND)
        self.root.minsize(780, 580)
        self._center_window(900, 660)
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
            padding=(13, 8),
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
            padding=(22, 11),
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

        header = tk.Frame(container, background=COLOR_BACKGROUND)
        header.pack(fill="x", padx=26, pady=(22, 14))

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

        list_card = tk.Frame(
            container,
            background=COLOR_CARD,
            highlightbackground=COLOR_BORDER,
            highlightthickness=1,
        )
        list_card.pack(fill="both", expand=True, padx=26, pady=(0, 12))

        toolbar = tk.Frame(list_card, background=COLOR_CARD)
        toolbar.pack(fill="x", padx=16, pady=(15, 8))

        self.add_button = ttk.Button(toolbar, text="＋ 添加 PDF", command=self._choose_files)
        self.add_button.pack(side="left", padx=(0, 8))
        self.remove_button = ttk.Button(toolbar, text="移除所选", command=self._remove_selected)
        self.remove_button.pack(side="left", padx=(0, 8))
        self.clear_button = ttk.Button(toolbar, text="清空列表", command=self._clear_files)
        self.clear_button.pack(side="left")

        self.merge_button = ttk.Button(
            toolbar,
            text="开始合并",
            style="Accent.TButton",
            command=self._start_merge,
        )
        self.merge_button.pack(side="right", padx=(12, 0))

        self.down_button = ttk.Button(toolbar, text="↓ 下移", command=lambda: self._move_selected(1))
        self.down_button.pack(side="right", padx=(8, 0))
        self.up_button = ttk.Button(toolbar, text="↑ 上移", command=lambda: self._move_selected(-1))
        self.up_button.pack(side="right")

        hint_row = tk.Frame(list_card, background=COLOR_CARD)
        hint_row.pack(fill="x", padx=18, pady=(0, 10))
        tk.Label(
            hint_row,
            text="文件将按列表从上到下合并；可一次选择多个 PDF。",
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

        tree_frame = tk.Frame(list_card, background=COLOR_CARD)
        tree_frame.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)

        columns = ("order", "name", "pages", "folder")
        self.tree = ttk.Treeview(
            tree_frame,
            columns=columns,
            show="headings",
            selectmode="extended",
        )
        self.tree.heading("order", text="顺序")
        self.tree.heading("name", text="文件名称")
        self.tree.heading("pages", text="页数")
        self.tree.heading("folder", text="所在文件夹")
        self.tree.column("order", width=58, minwidth=52, anchor="center", stretch=False)
        self.tree.column("name", width=230, minwidth=140, anchor="w")
        self.tree.column("pages", width=65, minwidth=58, anchor="center", stretch=False)
        self.tree.column("folder", width=390, minwidth=180, anchor="w")
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.tree.tag_configure("alternate", background="#FAFBFD")
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._refresh_controls())

        vertical_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        vertical_scroll.grid(row=0, column=1, sticky="ns")
        horizontal_scroll = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        horizontal_scroll.grid(row=1, column=0, sticky="ew")
        self.tree.configure(
            yscrollcommand=vertical_scroll.set,
            xscrollcommand=horizontal_scroll.set,
        )

        output_card = tk.Frame(
            container,
            background=COLOR_CARD,
            highlightbackground=COLOR_BORDER,
            highlightthickness=1,
        )
        output_card.pack(fill="x", padx=26, pady=(0, 14))

        output_row = tk.Frame(output_card, background=COLOR_CARD)
        output_row.pack(fill="x", padx=16, pady=(15, 12))
        tk.Label(
            output_row,
            text="保存为",
            background=COLOR_CARD,
            foreground=COLOR_TEXT,
            font=(FONT_NAME, 10, "bold"),
        ).pack(side="left", padx=(0, 12))
        self.output_entry = ttk.Entry(output_row, textvariable=self.output_var)
        self.output_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.browse_button = ttk.Button(output_row, text="浏览…", command=self._browse_output)
        self.browse_button.pack(side="right")

        action_row = tk.Frame(output_card, background=COLOR_CARD)
        action_row.pack(fill="x", padx=16, pady=(0, 16))

        status_group = tk.Frame(action_row, background=COLOR_CARD)
        status_group.pack(side="left", fill="x", expand=True, padx=(0, 18))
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
            text="所有处理均在本机完成，不会上传文件",
            background=COLOR_BACKGROUND,
            foreground=COLOR_MUTED,
            font=(FONT_NAME, 9),
        )
        footer.pack(pady=(0, 14))

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-o>", lambda _event: self._choose_files())
        self.root.bind("<Control-Return>", lambda _event: self._start_merge())
        self.tree.bind("<Delete>", self._delete_from_keyboard)
        self.tree.bind("<Alt-Up>", lambda _event: self._move_selected(-1))
        self.tree.bind("<Alt-Down>", lambda _event: self._move_selected(1))

    def _delete_from_keyboard(self, _event: tk.Event) -> str:
        self._remove_selected()
        return "break"

    def _selected_indices(self) -> list[int]:
        return sorted(int(item_id) for item_id in self.tree.selection())

    def _refresh_list(self) -> None:
        for item_id in self.tree.get_children():
            self.tree.delete(item_id)
        for index, info in enumerate(self.files):
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(index + 1, info.path.name, info.page_count, str(info.path.parent)),
                tags=("alternate",) if index % 2 else (),
            )
        total_pages = sum(info.page_count for info in self.files)
        self.summary_var.set(f"{len(self.files)} 个文件 · {total_pages} 页")
        self._refresh_controls()

    def _set_button_state(self, button: ttk.Button, enabled: bool) -> None:
        button.configure(state="normal" if enabled else "disabled")

    def _refresh_controls(self) -> None:
        if not hasattr(self, "merge_button"):
            return
        selected = self._selected_indices()
        enabled = not self.is_merging

        self._set_button_state(self.add_button, enabled)
        self._set_button_state(self.remove_button, enabled and bool(selected))
        self._set_button_state(self.clear_button, enabled and bool(self.files))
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
        self.output_entry.configure(state="normal" if enabled else "disabled")
        self.tree.configure(selectmode="extended" if enabled else "none")

    def _set_default_output(self) -> None:
        if self.output_var.get().strip() or not self.files:
            return
        source_keys = {path_key(info.path) for info in self.files}
        candidate = self.files[0].path.parent / "合并结果.pdf"
        counter = 2
        while path_key(candidate) in source_keys:
            candidate = self.files[0].path.parent / f"合并结果_{counter}.pdf"
            counter += 1
        self.output_var.set(str(candidate))

    def _choose_files(self) -> None:
        if self.is_merging:
            return
        initial_directory = str(self.files[-1].path.parent) if self.files else str(Path.home())
        selected_paths = filedialog.askopenfilenames(
            parent=self.root,
            title="选择要合并的 PDF",
            initialdir=initial_directory,
            filetypes=[("PDF 文件", "*.pdf"), ("所有文件", "*.*")],
        )
        if selected_paths:
            self._add_paths(selected_paths)

    def _add_paths(self, paths: tuple[str, ...] | list[str]) -> None:
        existing_keys = {path_key(info.path) for info in self.files}
        errors: list[str] = []
        added = 0
        duplicate_count = 0

        for raw_path in paths:
            if path_key(raw_path) in existing_keys:
                duplicate_count += 1
                continue
            try:
                info = inspect_pdf(raw_path)
            except PdfMergeError as exc:
                errors.append(str(exc))
                continue
            self.files.append(info)
            existing_keys.add(path_key(info.path))
            added += 1

        self._set_default_output()
        self._refresh_list()

        if added:
            self.status_var.set(f"已添加 {added} 个文件，可调整顺序后开始合并")
        if duplicate_count:
            self.status_var.set(f"已跳过 {duplicate_count} 个重复文件")
        if errors:
            details = "\n".join(errors[:6])
            if len(errors) > 6:
                details += f"\n……另有 {len(errors) - 6} 个文件未添加"
            messagebox.showwarning("部分文件未添加", details, parent=self.root)

    def _remove_selected(self) -> None:
        if self.is_merging:
            return
        selected = self._selected_indices()
        if not selected:
            return
        for index in reversed(selected):
            del self.files[index]
        self._refresh_list()
        self.status_var.set(f"已移除 {len(selected)} 个文件")

    def _clear_files(self) -> None:
        if self.is_merging or not self.files:
            return
        self.files.clear()
        self.progress_var.set(0)
        self._refresh_list()
        self.status_var.set("列表已清空，请添加至少两个 PDF 文件")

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
        self._refresh_list()
        self.tree.selection_set(str(new_index))
        self.tree.focus(str(new_index))
        self.tree.see(str(new_index))
        self.status_var.set(f"已将文件移动到第 {new_index + 1} 位")
        return "break"

    def _browse_output(self) -> None:
        if self.is_merging:
            return
        current = Path(self.output_var.get().strip()) if self.output_var.get().strip() else None
        initial_directory = current.parent if current and current.parent.is_dir() else (
            self.files[0].path.parent if self.files else Path.home()
        )
        initial_file = current.name if current else "合并结果.pdf"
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
            self.status_var.set("保存位置已设置")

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
        if Path(output).exists():
            overwrite = messagebox.askyesno(
                "文件已存在",
                "目标位置已有同名 PDF，是否用合并结果替换它？",
                parent=self.root,
            )
            if not overwrite:
                return

        input_paths = [info.path for info in self.files]
        self.is_merging = True
        self.progress_var.set(0)
        self.status_var.set("正在检查并合并，请稍候…")
        self._refresh_controls()

        worker = threading.Thread(
            target=self._merge_worker,
            args=(input_paths, output),
            daemon=True,
        )
        worker.start()
        self._poll_job = self.root.after(80, self._poll_events)

    def _merge_worker(self, input_paths: list[Path], output: str) -> None:
        def report_progress(completed: int, total: int) -> None:
            self.events.put(("progress", completed, total))

        try:
            result = merge_pdfs(input_paths, output, report_progress)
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
            elif event_type == "error":
                self._handle_error(event[1])

        if self.is_merging:
            self._poll_job = self.root.after(80, self._poll_events)

    def _handle_success(self, result: MergeResult) -> None:
        self.is_merging = False
        self.progress_var.set(100)
        self.status_var.set(f"合并完成：{result.page_count} 页，已保存到 {result.output_path}")
        self._refresh_controls()

        open_folder = messagebox.askyesno(
            "合并完成",
            f"已将 {result.file_count} 个 PDF 合并为 {result.page_count} 页。\n\n"
            f"保存位置：{result.output_path}\n\n是否打开所在文件夹？",
            parent=self.root,
        )
        if open_folder:
            try:
                os.startfile(str(result.output_path.parent))  # type: ignore[attr-defined]
            except OSError:
                pass

    def _handle_error(self, error_message: str) -> None:
        self.is_merging = False
        self.progress_var.set(0)
        self.status_var.set("合并失败，请检查文件和保存位置后重试")
        self._refresh_controls()
        messagebox.showerror("无法完成合并", error_message, parent=self.root)

    def _on_close(self) -> None:
        if self.is_merging:
            messagebox.showinfo("正在合并", "请等待当前合并完成后再关闭程序。", parent=self.root)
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

    root = tk.Tk()
    PdfMergerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

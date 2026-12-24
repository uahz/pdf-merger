"""PDF 合并核心逻辑，与图形界面相互独立。"""

from __future__ import annotations

import os
import re
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import Any

from pypdf import PdfReader, PdfWriter


APP_VERSION = "1.1.0"
_PAGE_TOKEN_RE = re.compile(r"^(\d+)(?:\s*-\s*(\d+))?$")
_FULLWIDTH_TRANSLATION = str.maketrans("０１２３４５６７８９", "0123456789")
_FULL_RANGE_WORDS = {"", "全部", "全部页面", "所有页面", "all"}


class PdfMergeError(Exception):
    """可直接展示给用户的 PDF 处理错误。"""


class PdfPasswordRequired(PdfMergeError):
    """PDF 已加密，且当前密码为空或不正确。"""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        super().__init__(f"“{self.path.name}”已加密，请输入打开密码。")


class MergeCancelled(PdfMergeError):
    """用户取消了当前合并任务。"""


@dataclass(frozen=True, slots=True)
class PdfFileInfo:
    path: Path
    page_count: int


@dataclass(frozen=True, slots=True)
class MergeResult:
    output_path: Path
    file_count: int
    page_count: int


def _normalized_path(path: str | os.PathLike[str]) -> str:
    return os.path.normcase(os.path.abspath(os.fspath(path)))


def parse_page_ranges(spec: str | None, total_pages: int) -> list[int]:
    """把 ``1-3,5`` 形式的页码范围解析为从 0 开始的页面索引。"""
    if total_pages <= 0:
        raise PdfMergeError("PDF 没有可合并的页面。")

    raw = "" if spec is None else spec.strip()
    normalized = (
        raw.translate(_FULLWIDTH_TRANSLATION)
        .replace("，", ",")
        .replace("；", ",")
        .replace(";", ",")
        .replace("–", "-")
        .replace("—", "-")
        .replace("~", "-")
        .replace("～", "-")
        .strip()
    )
    if normalized.lower() in _FULL_RANGE_WORDS:
        return list(range(total_pages))

    selected_pages: list[int] = []
    for raw_part in normalized.split(","):
        token = raw_part.strip()
        if not token:
            raise PdfMergeError("页码范围格式有误，请使用如 1-3,5 的格式。")
        match = _PAGE_TOKEN_RE.fullmatch(token)
        if match is None:
            raise PdfMergeError(f"页码范围“{token}”格式有误，请使用如 1-3,5 的格式。")

        start = int(match.group(1))
        end = int(match.group(2) or match.group(1))
        if start < 1 or end < 1:
            raise PdfMergeError("页码必须从 1 开始。")
        if start > end:
            raise PdfMergeError(f"页码范围“{token}”的起始页不能大于结束页。")
        if end > total_pages:
            raise PdfMergeError(f"页码范围“{token}”超出总页数（共 {total_pages} 页）。")
        selected_pages.extend(range(start - 1, end))

    if not selected_pages:
        raise PdfMergeError("请至少选择一页。")
    return selected_pages


def inspect_pdf(
    path: str | os.PathLike[str],
    password: str | None = None,
) -> PdfFileInfo:
    """检查 PDF 是否可读取，并返回页数。"""
    pdf_path = Path(path).expanduser()

    if not pdf_path.is_file():
        raise PdfMergeError(f"找不到文件：{pdf_path}")
    if pdf_path.suffix.lower() != ".pdf":
        raise PdfMergeError(f"不是 PDF 文件：{pdf_path.name}")

    try:
        reader = PdfReader(str(pdf_path), strict=False)
        if reader.is_encrypted:
            try:
                decrypted = reader.decrypt(password or "")
            except Exception:
                decrypted = False
            if not decrypted:
                raise PdfPasswordRequired(pdf_path)
        page_count = len(reader.pages)
    except PdfMergeError:
        raise
    except Exception as exc:
        raise PdfMergeError(f"无法读取“{pdf_path.name}”，文件可能已损坏或格式不受支持。") from exc

    if page_count == 0:
        raise PdfMergeError(f"“{pdf_path.name}”没有可合并的页面。")

    return PdfFileInfo(path=pdf_path, page_count=page_count)


def _copy_outline_items(
    reader: PdfReader,
    writer: PdfWriter,
    top_parent: Any,
    page_map: dict[int, int],
) -> None:
    """把源 PDF 书签复制到对应文件的顶层书签下；跳过未选中的页面。"""
    try:
        source_outline = reader.outline
    except Exception:
        return

    def walk(entries: list[Any], parent: Any) -> None:
        current_parent = parent
        for entry in entries:
            if isinstance(entry, list):
                walk(entry, current_parent)
                continue

            current_parent = parent
            try:
                source_page = reader.get_destination_page_number(entry)
            except Exception:
                continue
            target_page = page_map.get(source_page)
            if target_page is None:
                continue
            try:
                title = str(getattr(entry, "title", "") or "未命名书签")
                current_parent = writer.add_outline_item(
                    title=title,
                    page_number=target_page,
                    parent=parent,
                )
            except Exception:
                current_parent = parent

    walk(source_outline, top_parent)


def _safe_add_bookmark(
    writer: PdfWriter,
    title: str,
    page_number: int,
    parent: Any = None,
) -> Any | None:
    try:
        return writer.add_outline_item(title=title, page_number=page_number, parent=parent)
    except Exception:
        return None


def merge_pdfs(
    input_paths: Sequence[str | os.PathLike[str]],
    output_path: str | os.PathLike[str],
    progress_callback: Callable[[int, int], None] | None = None,
    page_ranges: Sequence[str | None] | None = None,
    passwords: Sequence[str | None] | None = None,
    cancel_event: Event | None = None,
) -> MergeResult:
    """按给定顺序合并 PDF，成功后以原子方式替换输出文件。

    ``page_ranges`` 中每一项对应一个输入文件，可填写 ``1-3,5``；空字符串、
    ``None`` 或 ``全部`` 表示整份文件。``passwords`` 同样按文件顺序传入。
    """
    if len(input_paths) < 2:
        raise PdfMergeError("请至少选择两个 PDF 文件。")
    if page_ranges is not None and len(page_ranges) != len(input_paths):
        raise PdfMergeError("页码范围数量与待合并文件数量不一致。")
    if passwords is not None and len(passwords) != len(input_paths):
        raise PdfMergeError("密码数量与待合并文件数量不一致。")

    output = Path(output_path).expanduser()
    if output.suffix.lower() != ".pdf":
        output = Path(f"{output}.pdf")
    if not output.parent.is_dir():
        raise PdfMergeError("输出文件夹不存在，请重新选择保存位置。")

    normalized_inputs = [_normalized_path(path) for path in input_paths]
    if len(set(normalized_inputs)) != len(normalized_inputs):
        raise PdfMergeError("文件列表中存在重复项目，请移除后再合并。")
    if _normalized_path(output) in normalized_inputs:
        raise PdfMergeError("输出文件不能与某个待合并的源文件相同。")

    file_infos: list[PdfFileInfo] = []
    selections: list[list[int]] = []
    for index, path in enumerate(input_paths):
        password = passwords[index] if passwords is not None else None
        info = inspect_pdf(path, password=password)
        file_infos.append(info)
        spec = page_ranges[index] if page_ranges is not None else None
        selections.append(parse_page_ranges(spec, info.page_count))

    total_pages = sum(len(pages) for pages in selections)
    if total_pages == 0:
        raise PdfMergeError("没有可合并的页面。")

    writer = PdfWriter()
    temporary_path: Path | None = None
    title_counts: dict[str, int] = {}

    def check_cancelled() -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise MergeCancelled("已取消合并。")

    try:
        check_cancelled()
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=f".{output.stem}_",
            suffix=".tmp",
            dir=output.parent,
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)

        for index, info in enumerate(file_infos):
            check_cancelled()
            password = passwords[index] if passwords is not None else None
            reader = PdfReader(str(info.path), strict=False)
            if reader.is_encrypted:
                try:
                    decrypted = reader.decrypt(password or "")
                except Exception:
                    decrypted = False
                if not decrypted:
                    raise PdfPasswordRequired(info.path)

            selected = selections[index]
            page_offset = len(writer.pages)
            page_map = {
                source_page: page_offset + local_index
                for local_index, source_page in enumerate(selected)
            }

            if len(selected) == info.page_count and selected == list(range(info.page_count)):
                writer.append(reader, import_outline=False)
            else:
                for source_page in selected:
                    check_cancelled()
                    writer.add_page(reader.pages[source_page])

            stem = info.path.stem
            title_counts[stem] = title_counts.get(stem, 0) + 1
            bookmark_title = stem if title_counts[stem] == 1 else f"{stem} ({title_counts[stem]})"
            file_root = _safe_add_bookmark(writer, bookmark_title, page_offset)
            if file_root is not None:
                _copy_outline_items(reader, writer, file_root, page_map)

            check_cancelled()
            if progress_callback is not None:
                progress_callback(index + 1, len(file_infos))

        check_cancelled()
        writer.add_metadata(
            {
                "/Title": output.stem,
                "/Producer": f"PDF 合并器 v{APP_VERSION}",
            }
        )
        with temporary_path.open("wb") as output_stream:
            writer.write(output_stream)
        writer.close()
        check_cancelled()
        os.replace(temporary_path, output)
        temporary_path = None
    except PdfMergeError:
        raise
    except PermissionError as exc:
        raise PdfMergeError("无法写入输出文件。请关闭已打开的同名 PDF，或选择其他保存位置。") from exc
    except Exception as exc:
        raise PdfMergeError(f"合并失败：{exc}") from exc
    finally:
        try:
            writer.close()
        except Exception:
            pass
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass

    return MergeResult(
        output_path=output,
        file_count=len(file_infos),
        page_count=total_pages,
    )
"""PDF 合并核心逻辑，与图形界面相互独立。"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader, PdfWriter


class PdfMergeError(Exception):
    """可直接展示给用户的 PDF 处理错误。"""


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


def inspect_pdf(path: str | os.PathLike[str]) -> PdfFileInfo:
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
                decrypted = reader.decrypt("")
            except Exception:
                decrypted = False
            if not decrypted:
                raise PdfMergeError(f"“{pdf_path.name}”已加密，请先解除密码保护后再合并。")
        page_count = len(reader.pages)
    except PdfMergeError:
        raise
    except Exception as exc:
        raise PdfMergeError(f"无法读取“{pdf_path.name}”，文件可能已损坏或格式不受支持。") from exc

    if page_count == 0:
        raise PdfMergeError(f"“{pdf_path.name}”没有可合并的页面。")

    return PdfFileInfo(path=pdf_path, page_count=page_count)


def merge_pdfs(
    input_paths: Sequence[str | os.PathLike[str]],
    output_path: str | os.PathLike[str],
    progress_callback: Callable[[int, int], None] | None = None,
) -> MergeResult:
    """按给定顺序合并 PDF，成功后以原子方式替换输出文件。"""
    if len(input_paths) < 2:
        raise PdfMergeError("请至少选择两个 PDF 文件。")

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

    # 先完整检查所有输入，避免在写入过程中才发现某个文件不可用。
    file_infos = [inspect_pdf(path) for path in input_paths]
    total_pages = sum(info.page_count for info in file_infos)
    writer = PdfWriter()
    temporary_path: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=f".{output.stem}_",
            suffix=".tmp",
            dir=output.parent,
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)

        for index, info in enumerate(file_infos, start=1):
            reader = PdfReader(str(info.path), strict=False)
            if reader.is_encrypted:
                decrypted = reader.decrypt("")
                if not decrypted:
                    raise PdfMergeError(f"“{info.path.name}”已加密，请先解除密码保护后再合并。")
            writer.append(reader, import_outline=False)
            if progress_callback is not None:
                progress_callback(index, len(file_infos))

        writer.add_metadata(
            {
                "/Title": output.stem,
                "/Producer": "PDF 合并器",
            }
        )
        with temporary_path.open("wb") as output_stream:
            writer.write(output_stream)
        writer.close()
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

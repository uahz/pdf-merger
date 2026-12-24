from __future__ import annotations

import hashlib
import tempfile
import threading
import unittest
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from pdf_merger import (
    MergeCancelled,
    PdfMergeError,
    PdfPasswordRequired,
    inspect_pdf,
    merge_pdfs,
    parse_page_ranges,
)


def create_pdf(path: Path, page_widths: list[float], password: str | None = None) -> None:
    writer = PdfWriter()
    for width in page_widths:
        writer.add_blank_page(width=width, height=500)
    if password:
        writer.encrypt(password)
    with path.open("wb") as stream:
        writer.write(stream)
    writer.close()


def create_pdf_with_outline(path: Path) -> None:
    writer = PdfWriter()
    for width in (100, 200, 300):
        writer.add_blank_page(width=width, height=500)
    chapter_one = writer.add_outline_item(title="第一章", page_number=0)
    writer.add_outline_item(title="1.1 小节", page_number=1, parent=chapter_one)
    writer.add_outline_item(title="第二章", page_number=2)
    with path.open("wb") as stream:
        writer.write(stream)
    writer.close()


def flatten_outline(items: list) -> list[str]:
    titles: list[str] = []
    for item in items:
        if isinstance(item, list):
            titles.extend(flatten_outline(item))
        else:
            titles.append(str(item.title))
    return titles


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PdfMergerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self._temporary_directory.name)

    def tearDown(self) -> None:
        self._temporary_directory.cleanup()

    def test_merge_preserves_file_order_and_page_order(self) -> None:
        first = self.directory / "第一份.pdf"
        second = self.directory / "第二份.pdf"
        output = self.directory / "合并结果.pdf"
        create_pdf(first, [111])
        create_pdf(second, [222, 333])

        result = merge_pdfs([first, second], output)

        self.assertEqual(result.file_count, 2)
        self.assertEqual(result.page_count, 3)
        self.assertEqual(result.output_path, output)
        reader = PdfReader(output)
        self.assertEqual(len(reader.pages), 3)
        self.assertEqual([float(page.mediabox.width) for page in reader.pages], [111, 222, 333])

    def test_source_files_are_not_modified(self) -> None:
        first = self.directory / "a.pdf"
        second = self.directory / "b.pdf"
        output = self.directory / "out.pdf"
        create_pdf(first, [100])
        create_pdf(second, [200])
        before = (file_hash(first), file_hash(second))

        merge_pdfs([first, second], output)

        self.assertEqual(before, (file_hash(first), file_hash(second)))

    def test_requires_at_least_two_files(self) -> None:
        source = self.directory / "a.pdf"
        create_pdf(source, [100])
        with self.assertRaisesRegex(PdfMergeError, "至少选择两个"):
            merge_pdfs([source], self.directory / "out.pdf")

    def test_rejects_duplicate_inputs(self) -> None:
        source = self.directory / "a.pdf"
        create_pdf(source, [100])
        with self.assertRaisesRegex(PdfMergeError, "重复项目"):
            merge_pdfs([source, source], self.directory / "out.pdf")

    def test_output_cannot_overwrite_an_input(self) -> None:
        first = self.directory / "a.pdf"
        second = self.directory / "b.pdf"
        create_pdf(first, [100])
        create_pdf(second, [200])
        with self.assertRaisesRegex(PdfMergeError, "不能与"):
            merge_pdfs([first, second], first)

    def test_rejects_password_protected_pdf(self) -> None:
        protected = self.directory / "encrypted.pdf"
        create_pdf(protected, [100], password="secret")
        with self.assertRaisesRegex(PdfMergeError, "已加密"):
            inspect_pdf(protected)

    def test_accepts_password_for_encrypted_pdf(self) -> None:
        protected = self.directory / "encrypted.pdf"
        output = self.directory / "out.pdf"
        first = self.directory / "a.pdf"
        create_pdf(first, [100])
        create_pdf(protected, [200], password="secret")

        self.assertEqual(inspect_pdf(protected, password="secret").page_count, 1)
        with self.assertRaises(PdfPasswordRequired):
            inspect_pdf(protected, password="wrong")

        result = merge_pdfs([first, protected], output, passwords=[None, "secret"])

        self.assertEqual(result.page_count, 2)
        self.assertEqual(
            [float(page.mediabox.width) for page in PdfReader(output).pages],
            [100, 200],
        )

    def test_rejects_empty_pdf(self) -> None:
        empty = self.directory / "empty.pdf"
        create_pdf(empty, [])
        with self.assertRaisesRegex(PdfMergeError, "没有可合并"):
            inspect_pdf(empty)

    def test_rejects_non_pdf_content(self) -> None:
        invalid = self.directory / "broken.pdf"
        invalid.write_text("这不是 PDF", encoding="utf-8")
        with self.assertRaisesRegex(PdfMergeError, "无法读取"):
            inspect_pdf(invalid)

    def test_appends_pdf_extension(self) -> None:
        first = self.directory / "a.pdf"
        second = self.directory / "b.pdf"
        create_pdf(first, [100])
        create_pdf(second, [200])

        result = merge_pdfs([first, second], self.directory / "无扩展名")

        self.assertEqual(result.output_path.name, "无扩展名.pdf")
        self.assertTrue(result.output_path.is_file())

    def test_parse_page_ranges_supports_lists_and_ranges(self) -> None:
        self.assertEqual(parse_page_ranges("", 5), [0, 1, 2, 3, 4])
        self.assertEqual(parse_page_ranges("全部", 3), [0, 1, 2])
        self.assertEqual(parse_page_ranges("1-3，5", 6), [0, 1, 2, 4])
        self.assertEqual(parse_page_ranges(" 2 - 3；6 ", 6), [1, 2, 5])

    def test_parse_page_ranges_reports_clear_errors(self) -> None:
        with self.assertRaisesRegex(PdfMergeError, "超出总页数"):
            parse_page_ranges("1-8", 5)
        with self.assertRaisesRegex(PdfMergeError, "起始页不能大于结束页"):
            parse_page_ranges("4-2", 5)
        with self.assertRaisesRegex(PdfMergeError, "格式有误"):
            parse_page_ranges("1,,3", 5)
        with self.assertRaisesRegex(PdfMergeError, "从 1 开始"):
            parse_page_ranges("0-2", 5)

    def test_merges_selected_pages_in_requested_order(self) -> None:
        first = self.directory / "first.pdf"
        second = self.directory / "second.pdf"
        output = self.directory / "selected.pdf"
        create_pdf(first, [101, 102, 103])
        create_pdf(second, [201, 202])

        result = merge_pdfs([first, second], output, page_ranges=["3,1", ""])

        self.assertEqual(result.page_count, 4)
        reader = PdfReader(output)
        self.assertEqual(
            [float(page.mediabox.width) for page in reader.pages],
            [103, 101, 201, 202],
        )

    def test_mismatched_page_ranges_length_is_rejected(self) -> None:
        first = self.directory / "a.pdf"
        second = self.directory / "b.pdf"
        create_pdf(first, [100])
        create_pdf(second, [200])
        with self.assertRaisesRegex(PdfMergeError, "页码范围数量"):
            merge_pdfs([first, second], self.directory / "out.pdf", page_ranges=["1"])

    def test_cancelled_merge_cleans_up_temporary_output(self) -> None:
        first = self.directory / "a.pdf"
        second = self.directory / "b.pdf"
        output = self.directory / "out.pdf"
        create_pdf(first, [100])
        create_pdf(second, [200])
        cancel_event = threading.Event()
        cancel_event.set()

        with self.assertRaises(MergeCancelled):
            merge_pdfs([first, second], output, cancel_event=cancel_event)

        self.assertFalse(output.exists())
        self.assertEqual(
            {path.name for path in self.directory.iterdir()},
            {"a.pdf", "b.pdf"},
        )

    def test_merge_builds_file_bookmarks_and_preserves_source_outline(self) -> None:
        first = self.directory / "第一份.pdf"
        second = self.directory / "第二份.pdf"
        output = self.directory / "outlined.pdf"
        create_pdf_with_outline(first)
        create_pdf_with_outline(second)

        result = merge_pdfs([first, second], output)

        self.assertEqual(result.page_count, 6)
        reader = PdfReader(output)
        titles = flatten_outline(reader.outline)
        self.assertEqual(titles.count("第一份"), 1)
        self.assertEqual(titles.count("第二份"), 1)
        self.assertGreaterEqual(titles.count("第一章"), 2)
        self.assertGreaterEqual(titles.count("1.1 小节"), 2)
        self.assertGreaterEqual(titles.count("第二章"), 2)

    def test_outline_skips_pages_not_selected(self) -> None:
        first = self.directory / "first.pdf"
        second = self.directory / "second.pdf"
        output = self.directory / "outlined-selected.pdf"
        create_pdf_with_outline(first)
        create_pdf(second, [400])

        merge_pdfs([first, second], output, page_ranges=["1", ""])

        reader = PdfReader(output)
        titles = flatten_outline(reader.outline)
        self.assertIn("first", titles)
        self.assertIn("第一章", titles)
        self.assertNotIn("1.1 小节", titles)
        self.assertNotIn("第二章", titles)


if __name__ == "__main__":
    unittest.main()
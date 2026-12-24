from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from pdf_merger import PdfMergeError, inspect_pdf, merge_pdfs


def create_pdf(path: Path, page_widths: list[float], password: str | None = None) -> None:
    writer = PdfWriter()
    for width in page_widths:
        writer.add_blank_page(width=width, height=500)
    if password:
        writer.encrypt(password)
    with path.open("wb") as stream:
        writer.write(stream)
    writer.close()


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


if __name__ == "__main__":
    unittest.main()

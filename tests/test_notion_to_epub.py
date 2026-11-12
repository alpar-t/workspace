"""Check that Notion exports become readable, self-contained EPUB files."""

from __future__ import annotations

import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from scripts.notion_to_epub import make_epub


class NotionToEpubTests(unittest.TestCase):
    def test_export_zip_keeps_pages_links_and_images(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "notion.zip"
            image = b"\x89PNG\r\n\x1a\nexample-image"
            with zipfile.ZipFile(source, "w") as archive:
                archive.writestr("Guide.md", "# Guide\n\nSee [Details](Details.md).\n")
                archive.writestr("Details.md", "# Details\n\n![Diagram](diagram.png)\n")
                archive.writestr("diagram.png", image)
            output = root / "guide.epub"

            self.assertEqual(make_epub(source, output, "Guide", {}), (2, 1))
            with zipfile.ZipFile(output) as epub:
                names = epub.namelist()
                self.assertEqual(names[0], "mimetype")
                self.assertEqual(epub.getinfo("mimetype").compress_type, zipfile.ZIP_STORED)
                self.assertEqual(epub.read("mimetype"), b"application/epub+zip")
                for name in names:
                    if name.endswith((".xml", ".opf", ".ncx", ".xhtml")):
                        ET.fromstring(epub.read(name))
                first = epub.read("OEBPS/chapter-1.xhtml").decode()
                second = epub.read("OEBPS/chapter-2.xhtml").decode()
                self.assertIn('href="chapter-2.xhtml"', first)
                self.assertIn('src="images/', second)
                image_name = next(name for name in names if name.startswith("OEBPS/images/"))
                self.assertEqual(epub.read(image_name), image)

    def test_fetched_notion_image_can_be_supplied_locally(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "page.md"
            source.write_text('### <b>Heading</b>\n\n<image source="notion-file-block://diagram">\n'
                              'A diagram\n</image>\n', encoding="utf-8")
            diagram = root / "diagram.jpeg"
            diagram.write_bytes(b"example-jpeg")
            output = root / "page.epub"

            self.assertEqual(make_epub(source, output, "Page", {"notion-file-block://diagram": diagram},
                                       compact=True),
                             (1, 1))
            with zipfile.ZipFile(output) as epub:
                chapter = epub.read("OEBPS/chapter-1.xhtml")
                ET.fromstring(chapter)
                self.assertIn(b"<strong>Heading</strong>", chapter)
                self.assertIn(b'id="section-1"', chapter)
                self.assertIn(b"A diagram", chapter)
                self.assertIn(b"chapter-1.xhtml#section-1", epub.read("OEBPS/toc.ncx"))
                self.assertIn(b"font-size:64%", epub.read("OEBPS/style.css"))

    def test_fetched_notion_markup_keeps_references_and_diagram_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "page.md"
            source.write_text(
                '<quote>\nA <b>note</b> with <mention url="https://app.notion.com/p/ref" />.\n</quote>\n'
                '```mermaid\nflowchart LR\n  A --> B\n```\n'
                '<database url="https://app.notion.com/p/decisions" inline="false">\n'
                'Decisions\n</database>\n',
                encoding="utf-8",
            )
            output = root / "page.epub"

            self.assertEqual(make_epub(source, output, "Page", {}, compact=True), (1, 0))
            with zipfile.ZipFile(output) as epub:
                chapter = epub.read("OEBPS/chapter-1.xhtml").decode()
                ET.fromstring(chapter)
                self.assertIn("<blockquote>", chapter)
                self.assertIn('href="https://app.notion.com/p/ref"', chapter)
                self.assertIn("Diagram (Mermaid source)", chapter)
                self.assertIn("A --&gt; B", chapter)
                self.assertIn('href="https://app.notion.com/p/decisions"', chapter)
                self.assertNotIn("&lt;mention", chapter)

    def test_mermaid_images_are_required_and_embedded(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "page.md"
            source.write_text('```mermaid\nflowchart LR\n  A --> B\n```\n', encoding="utf-8")
            output = root / "page.epub"
            with self.assertRaisesRegex(ValueError, "Missing rendered image"):
                make_epub(source, output, "Page", {}, compact=True,
                          require_rendered_mermaid=True)
            chart = root / "chart.png"
            chart.write_bytes(b"\x89PNG\r\n\x1a\nexample-chart")
            self.assertEqual(make_epub(source, output, "Page", {}, compact=True,
                                       mermaid_images={1: chart},
                                       mermaid_captions={1: "Brain to executor flow"},
                                       require_rendered_mermaid=True), (1, 1))
            with zipfile.ZipFile(output) as epub:
                chapter = epub.read("OEBPS/chapter-1.xhtml").decode()
                self.assertIn('alt="Brain to executor flow"', chapter)
                self.assertNotIn("flowchart LR", chapter)


if __name__ == "__main__":
    unittest.main()

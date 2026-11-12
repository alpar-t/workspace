#!/usr/bin/env python3
"""Convert a Notion Markdown export (file or ZIP) to an offline EPUB.

The converter has no network access or third-party dependencies. Export pages
from Notion as "Markdown & CSV", then pass the downloaded ZIP. A single Markdown
file also works, including content fetched from the connected Notion tool.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import mimetypes
import posixpath
import re
import sys
import uuid
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlparse


IMAGE_EXTENSIONS = {".gif", ".jpeg", ".jpg", ".png"}
IMAGE_TAG = re.compile(r'^<image\s+source="([^"]+)"\s*>$')
MARKDOWN_IMAGE = re.compile(r"^!\[([^]]*)\]\(([^)]+)\)$")
LIST_ITEM = re.compile(r"^\s*(?:([-*+])|(\d+)\.)\s+(.+)$")
HEADING = re.compile(r"^(#{1,6})\s+(.+)$")
LINK = re.compile(r"\[([^]]+)\]\(([^)]+)\)")
INLINE_IMAGE = re.compile(r"!\[([^]]*)\]\(([^)]+)\)")
NOTION_LINKED_BLOCK = re.compile(r'^<(database|page)\s+[^>]*url="([^"]+)"[^>]*>$')
NOTION_MENTION = re.compile(r'&lt;mention\s+url="([^"]+)"\s*/&gt;')


@dataclass
class Chapter:
    name: str
    title: str
    content: str
    labels: list[tuple[str, str]]


class Sources:
    def __init__(self, path: Path, image_overrides: dict[str, Path],
                 mermaid_images: dict[int, Path] | None = None,
                 mermaid_captions: dict[int, str] | None = None):
        self.path = path
        self.image_overrides = image_overrides
        self.archive = zipfile.ZipFile(path) if path.suffix.lower() == ".zip" else None
        self.members = set(self.archive.namelist()) if self.archive else set()
        self.assets: dict[str, tuple[str, bytes, str]] = {}
        self.chapter_names: dict[str, str] = {}
        self.mermaid_images = mermaid_images or {}
        self.mermaid_captions = mermaid_captions or {}
        self.mermaid_index = 0

    def close(self) -> None:
        if self.archive:
            self.archive.close()

    def markdown_files(self) -> list[tuple[str, str]]:
        if self.archive:
            names = [name for name in self.archive.namelist() if name.lower().endswith(".md")]
            if not names:
                raise ValueError("ZIP contains no Markdown pages; export from Notion as Markdown & CSV")
            return [(name, self.archive.read(name).decode("utf-8-sig")) for name in names]
        if self.path.suffix.lower() != ".md":
            raise ValueError("Input must be a .md file or a Notion Markdown & CSV .zip export")
        return [(self.path.name, self.path.read_text(encoding="utf-8-sig"))]

    def resolve(self, chapter: str, target: str) -> tuple[str, bytes] | None:
        if target in self.image_overrides:
            path = self.image_overrides[target]
            return path.name, path.read_bytes()
        parsed = urlparse(target)
        if parsed.scheme or target.startswith("/"):
            return None
        relative = posixpath.normpath(posixpath.join(posixpath.dirname(chapter), unquote(parsed.path)))
        if relative.startswith("../") or relative == "..":
            return None
        if self.archive:
            if relative not in self.members:
                return None
            return relative, self.archive.read(relative)
        path = self.path.parent / relative
        if not path.resolve().is_relative_to(self.path.parent.resolve()) or not path.is_file():
            return None
        return path.name, path.read_bytes()

    def image(self, chapter: str, target: str) -> str | None:
        resolved = self.resolve(chapter, target)
        if not resolved:
            return None
        name, data = resolved
        suffix = PurePosixPath(name).suffix.lower()
        if suffix not in IMAGE_EXTENSIONS:
            return None
        digest = hashlib.sha256(data).hexdigest()[:16]
        asset_path = f"images/{digest}{suffix}"
        mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
        self.assets[asset_path] = (name, data, mime)
        return asset_path

    def local_image(self, path: Path) -> str:
        suffix = path.suffix.lower()
        if suffix not in IMAGE_EXTENSIONS:
            raise ValueError(f"Mermaid image must be PNG, JPEG, or GIF: {path}")
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()[:16]
        asset_path = f"images/{digest}{suffix}"
        self.assets[asset_path] = (path.name, data, mimetypes.guess_type(path.name)[0] or "image/png")
        return asset_path

    def link(self, chapter: str, target: str) -> str | None:
        parsed = urlparse(target)
        if parsed.scheme in {"https", "http", "mailto"}:
            return target
        if parsed.scheme or target.startswith("/"):
            return None
        if not parsed.path:
            return f"#{parsed.fragment}" if parsed.fragment else None
        relative = posixpath.normpath(posixpath.join(posixpath.dirname(chapter), unquote(parsed.path)))
        mapped = self.chapter_names.get(relative)
        if mapped:
            return mapped + (f"#{parsed.fragment}" if parsed.fragment else "")
        return None


def inline(value: str, sources: Sources, chapter: str) -> str:
    """Render common Notion inline Markdown and its safe formatting tags."""
    escaped = html.escape(value, quote=False)
    escaped = re.sub(r"&lt;/?span(?:\s+.*?)?&gt;", "", escaped)
    escaped = NOTION_MENTION.sub(
        lambda match: f'<a href="{html.escape(html.unescape(match.group(1)), quote=True)}">↗</a>',
        escaped,
    )
    for old, new in (("b", "strong"), ("i", "em"), ("strong", "strong"),
                     ("em", "em"), ("code", "code"), ("u", "u")):
        escaped = escaped.replace(f"&lt;{old}&gt;", f"<{new}>")
        escaped = escaped.replace(f"&lt;/{old}&gt;", f"</{new}>")

    def image_link(match: re.Match[str]) -> str:
        target = html.unescape(match.group(2))
        asset = sources.image(chapter, target)
        alt = html.escape(html.unescape(match.group(1)), quote=True)
        return f'<img src="{asset}" alt="{alt}" />' if asset else alt

    escaped = INLINE_IMAGE.sub(image_link, escaped)

    def regular_link(match: re.Match[str]) -> str:
        label = match.group(1)
        target = sources.link(chapter, html.unescape(match.group(2)))
        if not target:
            return label
        return f'<a href="{html.escape(target, quote=True)}">{label}</a>'

    escaped = LINK.sub(regular_link, escaped)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    return escaped


def render(markdown: str, sources: Sources, chapter: str, *, compact: bool = False,
           labels: list[tuple[str, str]] | None = None,
           require_rendered_mermaid: bool = False) -> str:
    output: list[str] = []
    paragraph: list[str] = []
    list_kind: str | None = None
    code: list[str] | None = None
    code_language = ""
    image_source: str | None = None
    image_caption: list[str] = []
    linked_block: tuple[str, str] | None = None

    def append_code(lines: list[str], language: str) -> None:
        if language == "mermaid":
            sources.mermaid_index += 1
            diagram_number = sources.mermaid_index
            image_path = sources.mermaid_images.get(diagram_number)
            if image_path:
                asset = sources.local_image(image_path)
                caption = sources.mermaid_captions.get(diagram_number, f"Diagram {diagram_number}")
                output.append(f'<div class="figure"><img src="{asset}" '
                              f'alt="{html.escape(caption, quote=True)}" />'
                              f'<p class="caption">{html.escape(caption)}</p></div>')
                return
            if require_rendered_mermaid:
                raise ValueError(f"Missing rendered image for Mermaid diagram {diagram_number}")
            output.append('<p class="diagram-label"><strong>Diagram (Mermaid source)</strong></p>')
        output.append(f"<pre><code>{html.escape(chr(10).join(lines))}</code></pre>")

    def flush_paragraph() -> None:
        if paragraph:
            output.append(f"<p>{inline(' '.join(paragraph), sources, chapter)}</p>")
            paragraph.clear()

    def close_list() -> None:
        nonlocal list_kind
        if list_kind:
            output.append(f"</{list_kind}>")
            list_kind = None

    for raw in markdown.splitlines() + [""]:
        line = raw.rstrip()
        if code is not None:
            if line.startswith("```"):
                append_code(code, code_language)
                code = None
            else:
                code.append(raw)
            continue
        if linked_block is not None:
            kind, target = linked_block
            if line.strip() == f"</{kind}>":
                linked_block = None
            elif line.strip():
                output.append(f'<p><a href="{html.escape(target, quote=True)}">'
                              f'{inline(line.strip(), sources, chapter)}</a></p>')
            continue
        if image_source is not None:
            if line.strip() == "</image>":
                alt = " ".join(image_caption).strip()
                asset = sources.image(chapter, image_source)
                if asset:
                    output.append(f'<div class="figure"><img src="{asset}" alt="{html.escape(alt, quote=True)}" />'
                                  f"<p class=\"caption\">{inline(alt, sources, chapter)}</p></div>")
                else:
                    output.append(f"<p>[Image unavailable: {html.escape(alt)}]</p>")
                image_source = None
                image_caption.clear()
            else:
                image_caption.append(line.strip())
            continue
        if not line.strip() or line.strip() == "<p />":
            flush_paragraph()
            close_list()
            continue
        if line.strip() == "<quote>":
            flush_paragraph()
            close_list()
            output.append("<blockquote>")
            continue
        if line.strip() == "</quote>":
            flush_paragraph()
            close_list()
            output.append("</blockquote>")
            continue
        linked_match = NOTION_LINKED_BLOCK.match(line.strip())
        if linked_match:
            flush_paragraph()
            close_list()
            linked_block = (linked_match.group(1), html.unescape(linked_match.group(2)))
            continue
        if line.startswith("```"):
            flush_paragraph()
            close_list()
            code_language = line[3:].strip()
            code = []
            continue
        image_match = IMAGE_TAG.match(line.strip())
        if image_match:
            flush_paragraph()
            close_list()
            image_source = html.unescape(image_match.group(1))
            continue
        markdown_image = MARKDOWN_IMAGE.match(line.strip())
        if markdown_image:
            flush_paragraph()
            close_list()
            asset = sources.image(chapter, markdown_image.group(2))
            alt = markdown_image.group(1)
            if asset:
                output.append(f'<div class="figure"><img src="{asset}" alt="{html.escape(alt, quote=True)}" />'
                              f"<p class=\"caption\">{inline(alt, sources, chapter)}</p></div>")
            else:
                output.append(f"<p>[Image unavailable: {html.escape(alt)}]</p>")
            continue
        heading = HEADING.match(line)
        if heading:
            flush_paragraph()
            close_list()
            if compact:
                assert labels is not None
                section_id = f"section-{len(labels) + 1}"
                label = re.sub(r"<[^>]+>", "", heading.group(2))
                labels.append((section_id, html.unescape(label)))
                output.append(f'<p class="section-head" id="{section_id}"><strong>'
                              f'{inline(heading.group(2), sources, chapter)}</strong></p>')
            else:
                level = len(heading.group(1))
                output.append(f"<h{level}>{inline(heading.group(2), sources, chapter)}</h{level}>")
            continue
        item = LIST_ITEM.match(line)
        if item:
            flush_paragraph()
            kind = "ul" if item.group(1) else "ol"
            if kind != list_kind:
                close_list()
                output.append(f"<{kind}>")
                list_kind = kind
            output.append(f"<li>{inline(item.group(3), sources, chapter)}</li>")
            continue
        close_list()
        if line.startswith("> "):
            flush_paragraph()
            output.append(f"<blockquote><p>{inline(line[2:], sources, chapter)}</p></blockquote>")
            continue
        paragraph.append(line.strip())
    if code is not None:
        append_code(code, code_language)
    return "\n".join(output)


def document(title: str, body: str, *, compact: bool = False) -> str:
    safe_title = html.escape(title)
    if compact:
        heading = f'<p class="chapter-head"><strong>{safe_title}</strong></p>'
    else:
        heading = "" if body.lstrip().startswith("<h1>") else f"<h1>{safe_title}</h1>"
    return ("<?xml version=\"1.0\" encoding=\"utf-8\"?>\n"
            "<html xmlns=\"http://www.w3.org/1999/xhtml\"><head>"
            f"<title>{safe_title}</title><link rel=\"stylesheet\" type=\"text/css\" href=\"style.css\" />"
            f"</head><body>{heading}{body}</body></html>")


def validate_epub(path: Path) -> None:
    """Check the package and every local reference before handing it off."""
    with zipfile.ZipFile(path) as epub:
        entries = epub.infolist()
        if not entries or entries[0].filename != "mimetype":
            raise ValueError("EPUB mimetype is not the first ZIP entry")
        if entries[0].compress_type != zipfile.ZIP_STORED or epub.read("mimetype") != b"application/epub+zip":
            raise ValueError("EPUB mimetype is invalid")
        names = set(epub.namelist())
        container = ET.fromstring(epub.read("META-INF/container.xml"))
        rootfile = container.find(".//{urn:oasis:names:tc:opendocument:xmlns:container}rootfile")
        if rootfile is None or not rootfile.get("full-path"):
            raise ValueError("EPUB container has no package document")
        package_path = rootfile.get("full-path")
        if package_path not in names:
            raise ValueError("EPUB package document is missing")
        package = ET.fromstring(epub.read(package_path))
        base = posixpath.dirname(package_path)
        opf_ns = "{http://www.idpf.org/2007/opf}"
        manifest = {}
        for item in package.findall(f".//{opf_ns}manifest/{opf_ns}item"):
            item_id, href = item.get("id"), item.get("href")
            if not item_id or not href:
                raise ValueError("EPUB manifest item lacks an ID or path")
            member = posixpath.normpath(posixpath.join(base, href))
            if member not in names:
                raise ValueError(f"EPUB manifest reference is missing: {href}")
            manifest[item_id] = member
        for item in package.findall(f".//{opf_ns}spine/{opf_ns}itemref"):
            if item.get("idref") not in manifest:
                raise ValueError("EPUB spine references a missing manifest item")
        xhtml_ns = "{http://www.w3.org/1999/xhtml}"
        for member in manifest.values():
            if member.endswith(".xhtml"):
                root = ET.fromstring(epub.read(member))
                for element in root.findall(f".//{xhtml_ns}img") + root.findall(f".//{xhtml_ns}link"):
                    target = element.get("src") or element.get("href")
                    if target and posixpath.normpath(posixpath.join(base, target)) not in names:
                        raise ValueError(f"EPUB content reference is missing: {target}")
        ncx_member = next((member for member in manifest.values() if member.endswith(".ncx")), None)
        if not ncx_member:
            raise ValueError("EPUB has no navigation document")
        navigation = ET.fromstring(epub.read(ncx_member))
        for point in navigation.findall(".//{http://www.daisy.org/z3986/2005/ncx/}content"):
            target = point.get("src", "")
            member, _, fragment = target.partition("#")
            member = posixpath.normpath(posixpath.join(base, member))
            if member not in names:
                raise ValueError(f"EPUB navigation target is missing: {target}")
            if fragment:
                root = ET.fromstring(epub.read(member))
                if not any(element.get("id") == fragment for element in root.iter()):
                    raise ValueError(f"EPUB navigation anchor is missing: {target}")


def make_epub(source: Path, output: Path, title: str | None, image_overrides: dict[str, Path],
              *, compact: bool = False, mermaid_images: dict[int, Path] | None = None,
              mermaid_captions: dict[int, str] | None = None,
              require_rendered_mermaid: bool = False) -> tuple[int, int]:
    sources = Sources(source, image_overrides, mermaid_images, mermaid_captions)
    try:
        files = sources.markdown_files()
        for number, (name, _) in enumerate(files, 1):
            sources.chapter_names[name] = f"chapter-{number}.xhtml"
        chapters = []
        for number, (name, markdown) in enumerate(files, 1):
            chapter_title = re.sub(r"\s+[0-9a-f]{32}$", "", PurePosixPath(name).stem, flags=re.I)
            chapter_title = unquote(chapter_title)
            labels: list[tuple[str, str]] = []
            chapters.append(Chapter(name, chapter_title,
                                    render(markdown, sources, name, compact=compact, labels=labels,
                                           require_rendered_mermaid=require_rendered_mermaid), labels))
        unused = set(sources.mermaid_images) - set(range(1, sources.mermaid_index + 1))
        if unused:
            raise ValueError(f"No Mermaid diagram matches image number(s): {sorted(unused)}")
        book_title = title or chapters[0].title
        identifier = "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, str(source.resolve()) + book_title))
        manifest = [f'<item id="chapter-{i}" href="chapter-{i}.xhtml" media-type="application/xhtml+xml" />'
                    for i in range(1, len(chapters) + 1)]
        manifest += ['<item id="style" href="style.css" media-type="text/css" />',
                     '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml" />']
        for i, (asset, (_, _, mime)) in enumerate(sorted(sources.assets.items()), 1):
            manifest.append(f'<item id="image-{i}" href="{asset}" media-type="{mime}" />')
        spine = "".join(f'<itemref idref="chapter-{i}" />' for i in range(1, len(chapters) + 1))
        opf = ("<?xml version=\"1.0\" encoding=\"utf-8\"?>"
               '<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="book-id" version="2.0">'
               '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
               f'<dc:title>{html.escape(book_title)}</dc:title><dc:language>en</dc:language>'
               f'<dc:identifier id="book-id">{identifier}</dc:identifier></metadata>'
               f'<manifest>{"".join(manifest)}</manifest><spine toc="ncx">{spine}</spine></package>')
        navpoint_parts = []
        play_order = 0
        for i, chapter in enumerate(chapters, 1):
            play_order += 1
            navpoint_parts.append(
                f'<navPoint id="nav-{play_order}" playOrder="{play_order}">'
                f'<navLabel><text>{html.escape(chapter.title)}</text></navLabel>'
                f'<content src="chapter-{i}.xhtml" />')
            for section_id, label in chapter.labels:
                play_order += 1
                navpoint_parts.append(
                    f'<navPoint id="nav-{play_order}" playOrder="{play_order}">'
                    f'<navLabel><text>{html.escape(label)}</text></navLabel>'
                    f'<content src="chapter-{i}.xhtml#{section_id}" /></navPoint>')
            navpoint_parts.append("</navPoint>")
        navpoints = "".join(navpoint_parts)
        ncx = ('<?xml version="1.0" encoding="utf-8"?>'
               '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
               f'<head><meta name="dtb:uid" content="{identifier}" /></head>'
               f'<docTitle><text>{html.escape(book_title)}</text></docTitle><navMap>{navpoints}</navMap></ncx>')
        container = ('<?xml version="1.0" encoding="utf-8"?>'
                     '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                     '<rootfiles><rootfile full-path="OEBPS/content.opf" '
                     'media-type="application/oebps-package+xml" /></rootfiles></container>')
        if compact:
            css = ('body{font-family:serif;font-size:64%;line-height:1.18;margin:2%;}'
                   'p{margin:.25em 0;}li{margin:.12em 0;}'
                   'ul,ol{margin:.12em 0 .22em;padding-left:1.25em;}'
                   'p.chapter-head,p.section-head{font-family:sans-serif;font-size:1em;'
                   'line-height:1.08;margin:0;padding:0;}'
                   'p.chapter-head{font-size:1.08em;}'
                   'p.chapter-head+p,p.section-head+p,p.section-head+ul,p.section-head+ol{margin-top:0;}'
                   '.figure{text-align:center;margin:.45em 0;}.figure img{max-width:88%;height:auto;}'
                   '.caption{font-size:.85em;}pre{white-space:pre-wrap;font-size:.85em;}'
                   '.diagram-label{margin-top:.45em;}blockquote{margin:.3em .6em;}')
        else:
            css = ('body{font-family:serif;line-height:1.45;margin:1em;}'
                   'h1,h2,h3,h4{line-height:1.2;}h1{font-size:1.6em;}h2{font-size:1.3em;}'
                   'img{max-width:100%;height:auto;}.figure{margin:1em 0;}.caption{font-size:.85em;}'
                   'pre{white-space:pre-wrap;}li{margin:.2em 0;}blockquote{margin-left:1em;}')
        rendered_chapters = [document(chapter.title, chapter.content, compact=compact)
                             for chapter in chapters]
        for xml in (container, opf, ncx, *rendered_chapters):
            ET.fromstring(xml)
        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, "w") as epub:
            epub.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
            epub.writestr("META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED)
            epub.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
            epub.writestr("OEBPS/toc.ncx", ncx, compress_type=zipfile.ZIP_DEFLATED)
            epub.writestr("OEBPS/style.css", css, compress_type=zipfile.ZIP_DEFLATED)
            for i, rendered in enumerate(rendered_chapters, 1):
                epub.writestr(f"OEBPS/chapter-{i}.xhtml", rendered,
                              compress_type=zipfile.ZIP_DEFLATED)
            for asset, (_, data, _) in sources.assets.items():
                epub.writestr(f"OEBPS/{asset}", data, compress_type=zipfile.ZIP_DEFLATED)
        validate_epub(output)
        return len(chapters), len(sources.assets)
    finally:
        sources.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Notion Markdown file or Markdown & CSV ZIP export")
    parser.add_argument("output", type=Path, help="EPUB file to create")
    parser.add_argument("--title", help="Book title (defaults to first Markdown filename)")
    parser.add_argument("--compact", action="store_true", help="Use the reMarkable compact reading layout")
    parser.add_argument("--image", action="append", default=[], metavar="REFERENCE=PATH",
                        help="Local replacement for a Notion image reference; repeat for multiple images")
    parser.add_argument("--mermaid-image", action="append", default=[], metavar="NUMBER=PATH",
                        help="Rendered PNG/JPEG/GIF for the numbered Mermaid block; repeat per diagram")
    parser.add_argument("--mermaid-caption", action="append", default=[], metavar="NUMBER=TEXT",
                        help="Meaningful caption and alt text for a rendered Mermaid diagram")
    parser.add_argument("--require-rendered-mermaid", action="store_true",
                        help="Fail if any Mermaid block lacks a rendered image")
    args = parser.parse_args()
    overrides: dict[str, Path] = {}
    for entry in args.image:
        if "=" not in entry:
            parser.error("--image must be REFERENCE=PATH")
        reference, path = entry.rsplit("=", 1)
        overrides[reference] = Path(path)
    mermaid_images: dict[int, Path] = {}
    for entry in args.mermaid_image:
        if "=" not in entry:
            parser.error("--mermaid-image must be NUMBER=PATH")
        number, path = entry.split("=", 1)
        if not number.isdigit() or int(number) < 1:
            parser.error("--mermaid-image NUMBER must be a positive integer")
        mermaid_images[int(number)] = Path(path)
    mermaid_captions: dict[int, str] = {}
    for entry in args.mermaid_caption:
        if "=" not in entry:
            parser.error("--mermaid-caption must be NUMBER=TEXT")
        number, caption = entry.split("=", 1)
        if not number.isdigit() or int(number) < 1 or not caption.strip():
            parser.error("--mermaid-caption requires a positive NUMBER and nonempty TEXT")
        mermaid_captions[int(number)] = caption.strip()
    try:
        chapters, images = make_epub(args.input, args.output, args.title, overrides,
                                    compact=args.compact, mermaid_images=mermaid_images,
                                    mermaid_captions=mermaid_captions,
                                    require_rendered_mermaid=args.require_rendered_mermaid)
    except (OSError, UnicodeError, ValueError, zipfile.BadZipFile, ET.ParseError) as error:
        print(f"Could not create EPUB: {error}", file=sys.stderr)
        return 1
    print(f"Created {args.output} ({chapters} page(s), {images} image(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

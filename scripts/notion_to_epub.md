# Notion to EPUB

Use [`notion_to_epub.py`](notion_to_epub.py) to turn a Notion page export into an
offline EPUB for an e-reader. The converter runs locally, uses only Python's
standard library, and makes no network requests.

## Export and convert

1. In Notion, open the page and choose **••• → Export → Markdown & CSV**.
2. Download the ZIP file. Keep the ZIP intact so linked pages and images stay
   together.
3. Run:

   ```bash
   python3 scripts/notion_to_epub.py notion-export.zip review.epub --title "Review"
   ```

For a compact reMarkable layout, add `--compact`. This uses smaller type and
tighter spacing, with section links in the EPUB table of contents.

A single `.md` file also works. The tool includes Markdown pages and local PNG,
JPEG, or GIF images, and rewrites links between exported Markdown pages. It
supports common headings, paragraphs, lists, links, emphasis, images, quotes,
and code blocks. Notion databases, embeds, comments, and complex page layouts
are not reproduced. Use a PDF export if exact layout matters.

For content fetched through the connected Notion tool, save the page body as a
`.md` file. If the body contains a `notion-file-block://` image reference,
download that image separately and map it with `--image 'REFERENCE=PATH'`.

Render Mermaid blocks to PNG before building a reMarkable EPUB. Number blocks
from 1 in reading order, then pass one `--mermaid-image NUMBER=PATH` per block
and `--require-rendered-mermaid`. For example:

```bash
python3 scripts/notion_to_epub.py page.md review.epub --compact \
  --mermaid-image 1=diagram-1.png --mermaid-image 2=diagram-2.png \
  --mermaid-caption 1="Component architecture" \
  --mermaid-caption 2="Release sequence" \
  --require-rendered-mermaid
```

The converter embeds the chart images and fails if any Mermaid block is
unmapped. Keep the Mermaid source or editable SVGs beside the EPUB. Inkscape
can rasterize hand-authored SVGs without a browser when a local Mermaid
renderer is unavailable; inspect each result against the source diagram.

The EPUB is a separate copy. Updates and annotations do not sync back to
Notion. Check the applicable company data rules before transferring nonpublic
documents to an external e-reader account or cloud service.

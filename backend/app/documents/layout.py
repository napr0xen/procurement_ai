"""Every input format becomes a list of rows of cells, each cell keeping its source location."""

import csv
import io
import re
import statistics
import zipfile
from dataclasses import asdict, dataclass, field
from functools import cache

import numpy as np
import openpyxl
import pdfplumber
import pypdfium2
import xlrd
from openpyxl.utils import get_column_letter
from PIL import Image, ImageOps

from ..config import settings

Image.MAX_IMAGE_PIXELS = 40_000_000
MAX_SHEET_ROWS = 2000
MAX_SHEET_CELLS = 30_000  # per document
MAX_CELL_CHARS = 500  # bounds backtracking in the field patterns
MAX_ROW_CHARS = 4000
MAX_TEXT_CHARS = 300_000  # per document; bounds the work the parser can be made to do
RENDER_DPI = 200
MIN_TEXT_CHARS = 40  # fewer extractable characters than this means the page is a scan


class DocumentError(ValueError):
    """Message is safe to show to the uploader."""


@dataclass
class Cell:
    text: str
    x0: float  # page fraction, or column index for spreadsheets
    x1: float
    y0: float = 0.0
    y1: float = 0.0
    conf: float = 1.0
    ref: str | None = None  # spreadsheet cell reference


@dataclass
class Row:
    page: int
    cells: list[Cell] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "  ".join(c.text for c in self.cells)


def to_json(rows: list[Row]) -> list[dict]:
    return [asdict(r) for r in rows]


def sniff(data: bytes, filename: str) -> str:
    """Decide the type from content, never from the client's Content-Type."""
    ext = filename.lower().rsplit(".", 1)[-1]
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\xd0\xcf\x11\xe0") and ext == "xls":
        return "application/vnd.ms-excel"
    if data.startswith(b"PK\x03\x04") and ext == "xlsx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "xl/workbook.xml" not in z.namelist():
                    raise DocumentError("Not an Excel workbook")
                if sum(i.file_size for i in z.infolist()) > 100 * 1024 * 1024:
                    raise DocumentError("Workbook expands to more than 100 MB")
        except zipfile.BadZipFile as e:
            raise DocumentError("Corrupt Excel file") from e
        return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if ext == "csv" and b"\x00" not in data:
        return "text/csv"
    raise DocumentError("Unsupported file type. Use PDF, PNG, JPEG, XLSX, XLS or CSV.")


@cache
def _ocr_engine():
    from rapidocr import RapidOCR

    return RapidOCR()


def _group_rows(cells: list[Cell], page: int) -> list[Row]:
    """Cluster positioned cells into visual rows."""
    if not cells:
        return []
    height = statistics.median(c.y1 - c.y0 for c in cells)
    rows: list[list[Cell]] = []
    for c in sorted(cells, key=lambda c: c.y0 + c.y1):
        mid = (c.y0 + c.y1) / 2
        if rows and abs(mid - statistics.fmean((o.y0 + o.y1) / 2 for o in rows[-1])) < height * 0.6:
            rows[-1].append(c)
        else:
            rows.append([c])
    return [Row(page, sorted(r, key=lambda c: c.x0)) for r in rows]


def _ocr_cells(img: Image.Image) -> tuple[list[Cell], float]:
    out = _ocr_engine()(np.array(img))
    if out.boxes is None:
        return [], 0.0
    w, h = img.size
    cells, angles = [], []
    for box, text, score in zip(out.boxes, out.txts, out.scores, strict=True):
        xs, ys = box[:, 0], box[:, 1]
        if box[1][0] - box[0][0] > w * 0.1:
            angles.append(np.degrees(np.arctan2(box[1][1] - box[0][1], box[1][0] - box[0][0])))
        cells.append(Cell(text.strip(), xs.min() / w, xs.max() / w, ys.min() / h, ys.max() / h, float(score)))
    cells = [
        Cell(c.text, float(c.x0), float(c.x1), float(c.y0), float(c.y1), c.conf) for c in cells if c.text
    ]
    return cells, float(np.median(angles)) if angles else 0.0


def prepare_image(img: Image.Image) -> tuple[Image.Image, list[Cell]]:
    """OCR an image, straightening it first if the text is visibly skewed."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    if max(img.size) > 3000:
        img.thumbnail((3000, 3000))
    cells, angle = _ocr_cells(img)
    if 0.7 < abs(angle) < 20:
        img = img.rotate(angle, expand=True, fillcolor="white", resample=Image.Resampling.BICUBIC)
        cells, _ = _ocr_cells(img)
    return img, cells


def _pdf_page_cells(page) -> list[Cell]:
    words = page.extract_words(extra_attrs=["size"], use_text_flow=False)
    w, h = float(page.width), float(page.height)
    lines: list[list[dict]] = []
    for word in sorted(words, key=lambda x: (round(x["top"]), x["x0"])):
        if lines and abs(word["top"] - lines[-1][0]["top"]) < word["size"] * 0.5:
            lines[-1].append(word)
        else:
            lines.append([word])
    cells = []
    for line in lines:
        line.sort(key=lambda x: x["x0"])
        group = [line[0]]
        for word in line[1:] + [None]:
            if word is not None and word["x0"] - group[-1]["x1"] < word["size"] * 0.75:
                group.append(word)
                continue
            cells.append(
                Cell(
                    " ".join(g["text"] for g in group),
                    group[0]["x0"] / w,
                    group[-1]["x1"] / w,
                    min(g["top"] for g in group) / h,
                    max(g["bottom"] for g in group) / h,
                )
            )
            if word is not None:
                group = [word]
    return cells


def render_page(data: bytes, mime: str, page_no: int) -> Image.Image:
    """Page image (1-based) for the source viewer and for OCR of scans."""
    if mime == "application/pdf":
        pdf = pypdfium2.PdfDocument(data)
        try:
            if not 1 <= page_no <= len(pdf):
                raise DocumentError("Page not found")
            page = pdf[page_no - 1]
            width, height = page.get_size()
            scale = min(RENDER_DPI / 72, (Image.MAX_IMAGE_PIXELS / (width * height)) ** 0.5)
            return page.render(scale=scale).to_pil()
        finally:
            pdf.close()
    if page_no != 1:
        raise DocumentError("Page not found")
    return ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")


def viewer_page(data: bytes, mime: str, page_no: int) -> Image.Image:
    """The page exactly as it was read, so stored boxes line up: scanned pages are straightened."""
    img = render_page(data, mime, page_no)
    if mime == "application/pdf":
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if sum(len(c.text) for c in _pdf_page_cells(pdf.pages[page_no - 1])) >= MIN_TEXT_CHARS:
                return img
    return prepare_image(img)[0]


def _sheet_rows(grid, page: int, budget: list[int]) -> list[Row]:
    rows = []
    for r, values in enumerate(grid, start=1):
        if r > MAX_SHEET_ROWS:
            raise DocumentError(f"Sheet has more than {MAX_SHEET_ROWS} rows")
        cells = []
        for c, v in enumerate(values, start=1):
            if v is None or str(v).strip() == "":
                continue
            if hasattr(v, "strftime"):
                v = v.strftime("%Y-%m-%d")
            elif isinstance(v, float):
                v = int(v) if v.is_integer() else round(v, 6)
            budget[0] -= 1
            if budget[0] < 0:
                raise DocumentError(f"Spreadsheet has more than {MAX_SHEET_CELLS:,} filled cells")
            cells.append(Cell(str(v).strip()[:2000], c, c, r, r, ref=f"{get_column_letter(c)}{r}"))
        if cells:
            rows.append(Row(page, cells))
    return rows


def read(data: bytes, mime: str) -> tuple[list[Row], int, str]:
    """Returns (rows, page_count, engine)."""
    try:
        rows, pages, engine = _read(data, mime)
        if sum(len(r.text) for r in rows) > MAX_TEXT_CHARS:
            raise DocumentError("The document has too much text to process")
        for row in rows:
            for cell in row.cells:
                # Long space runs make the field patterns backtrack; two spaces still mark a column gap.
                cell.text = re.sub(r"\s{3,}", "  ", cell.text[:MAX_CELL_CHARS])
            if len(row.text) > MAX_ROW_CHARS:
                raise DocumentError("A line of the document is too long to process")
        return rows, pages, engine
    except DocumentError:
        raise
    except Exception as e:  # untrusted input: any parser failure is a document problem
        raise DocumentError(f"Could not read the file ({type(e).__name__})") from e


def _read(data: bytes, mime: str) -> tuple[list[Row], int, str]:
    budget = [MAX_SHEET_CELLS]
    if mime == "application/pdf":
        rows: list[Row] = []
        engines = set()
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > settings.max_pages:
                raise DocumentError(f"More than {settings.max_pages} pages")
            for n, page in enumerate(pdf.pages, start=1):
                cells = _pdf_page_cells(page)
                if sum(len(c.text) for c in cells) >= MIN_TEXT_CHARS:
                    engines.add("pdfplumber")
                else:  # scanned page
                    _, cells = prepare_image(render_page(data, mime, n))
                    engines.add("rapidocr")
                rows += _group_rows(cells, n)
            return rows, len(pdf.pages), "+".join(sorted(engines))
    if mime.startswith("image/"):
        _, cells = prepare_image(Image.open(io.BytesIO(data)))
        return _group_rows(cells, 1), 1, "rapidocr"
    if mime.endswith("sheet"):
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheets = wb.worksheets[: settings.max_pages]
        rows = [
            r
            for i, ws in enumerate(sheets, 1)
            for r in _sheet_rows(ws.iter_rows(values_only=True), i, budget)
        ]
        return rows, len(sheets), "openpyxl"
    if mime == "application/vnd.ms-excel":
        book = xlrd.open_workbook(file_contents=data)
        rows = []
        for i, sh in enumerate(book.sheets()[: settings.max_pages], 1):
            grid = (
                [
                    xlrd.xldate_as_datetime(c.value, book.datemode)
                    if c.ctype == xlrd.XL_CELL_DATE
                    else c.value
                    for c in sh.row(r)
                ]
                for r in range(sh.nrows)
            )
            rows += _sheet_rows(grid, i, budget)
        return rows, book.nsheets, "xlrd"
    text = data.decode("utf-8-sig", errors="replace")
    return _sheet_rows(csv.reader(io.StringIO(text)), 1, budget), 1, "csv"

"""Write a PNG report card without requiring extra Python packages.

Conversion order:
1. A local SVG rasterizer already on the machine (rsvg-convert, ImageMagick, Inkscape).
2. librsvg + cairo via ctypes, when those system libraries are present.
3. ffmpeg, when it was built with SVG support.
4. A stdlib rasterizer that draws the same card with a built-in bitmap font.
"""

from __future__ import annotations

import shutil
import struct
import subprocess
import zlib
from ctypes import CDLL, POINTER, Structure, byref, c_char_p, c_double, c_int, c_void_p
from ctypes.util import find_library
from pathlib import Path

from hege.categories import grouped_findings, worst_severity
from hege.models import CheckReport


def write_png(report: CheckReport, svg_path: Path, png_path: Path) -> bool:
    png_path.parent.mkdir(parents=True, exist_ok=True)
    if _convert_svg(svg_path, png_path):
        return True
    _render_fallback(report, png_path)
    return png_path.is_file()


def _convert_svg(svg_path: Path, png_path: Path) -> bool:
    converters = (
        _rsvg_convert,
        _imagemagick,
        _inkscape,
        _ctypes_rsvg,
        _ffmpeg,
    )
    conversion_errors: list[str] = []
    for converter in converters:
        try:
            if converter(svg_path, png_path) and _is_png(png_path):
                return True
        except (OSError, subprocess.SubprocessError, ValueError, AttributeError) as exc:
            conversion_errors.append(f"{converter.__name__}: {exc}")
            continue
        if png_path.exists() and not _is_png(png_path):
            png_path.unlink()
    return False


def _is_png(path: Path) -> bool:
    try:
        return path.is_file() and path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    except OSError:
        return False


def _run(command: list[str]) -> bool:
    proc = subprocess.run(command, check=False, capture_output=True, timeout=20)
    return proc.returncode == 0


def _rsvg_convert(svg_path: Path, png_path: Path) -> bool:
    binary = shutil.which("rsvg-convert")
    if not binary:
        return False
    return _run([binary, "-o", str(png_path), str(svg_path)])


def _imagemagick(svg_path: Path, png_path: Path) -> bool:
    magick = shutil.which("magick")
    if magick and _run([magick, str(svg_path), str(png_path)]):
        return True
    convert = shutil.which("convert")
    if not convert:
        return False
    try:
        version = subprocess.run(
            [convert, "-version"], check=False, capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.SubprocessError):
        return False
    text = (version.stdout or "") + (version.stderr or "")
    if "ImageMagick" not in text:
        return False
    return _run([convert, str(svg_path), str(png_path)])


def _inkscape(svg_path: Path, png_path: Path) -> bool:
    binary = shutil.which("inkscape")
    if not binary:
        return False
    return _run([binary, str(svg_path), "--export-type=png", f"--export-filename={png_path}"])


def _ffmpeg(svg_path: Path, png_path: Path) -> bool:
    binary = shutil.which("ffmpeg")
    if not binary:
        return False
    return _run(
        [binary, "-y", "-hide_banner", "-loglevel", "error", "-i", str(svg_path), str(png_path)]
    )


class _RsvgDimensionData(Structure):
    _fields_ = [("width", c_int), ("height", c_int), ("em", c_double), ("ex", c_double)]


def _ctypes_rsvg(svg_path: Path, png_path: Path) -> bool:
    cairo_name = find_library("cairo") or "cairo"
    rsvg_name = find_library("rsvg-2") or "rsvg-2"
    gobject_name = find_library("gobject-2.0") or "gobject-2.0"
    cairo = CDLL(cairo_name)
    rsvg = CDLL(rsvg_name)
    gobject = CDLL(gobject_name)

    rsvg.rsvg_handle_new_from_file.argtypes = [c_char_p, POINTER(c_void_p)]
    rsvg.rsvg_handle_new_from_file.restype = c_void_p
    rsvg.rsvg_handle_get_dimensions.argtypes = [c_void_p, POINTER(_RsvgDimensionData)]
    rsvg.rsvg_handle_render_cairo.argtypes = [c_void_p, c_void_p]
    rsvg.rsvg_handle_render_cairo.restype = c_int
    cairo.cairo_image_surface_create.argtypes = [c_int, c_int, c_int]
    cairo.cairo_image_surface_create.restype = c_void_p
    cairo.cairo_create.argtypes = [c_void_p]
    cairo.cairo_create.restype = c_void_p
    cairo.cairo_surface_write_to_png.argtypes = [c_void_p, c_char_p]
    cairo.cairo_surface_write_to_png.restype = c_int
    cairo.cairo_destroy.argtypes = [c_void_p]
    cairo.cairo_surface_destroy.argtypes = [c_void_p]
    gobject.g_object_unref.argtypes = [c_void_p]

    error = c_void_p()
    handle = rsvg.rsvg_handle_new_from_file(str(svg_path).encode("utf-8"), byref(error))
    if not handle:
        return False
    try:
        dim = _RsvgDimensionData()
        rsvg.rsvg_handle_get_dimensions(handle, byref(dim))
        width = max(1, dim.width)
        height = max(1, dim.height)
        surface = cairo.cairo_image_surface_create(0, width, height)  # ARGB32
        context = cairo.cairo_create(surface)
        try:
            rendered = rsvg.rsvg_handle_render_cairo(handle, context)
            if not rendered:
                return False
            status = cairo.cairo_surface_write_to_png(surface, str(png_path).encode("utf-8"))
            return status == 0
        finally:
            cairo.cairo_destroy(context)
            cairo.cairo_surface_destroy(surface)
    finally:
        gobject.g_object_unref(handle)


# 5x7 glyphs for the stdlib fallback. Each row is 5 bits, MSB left.
_FONT: dict[str, tuple[int, ...]] = {
    " ": (0, 0, 0, 0, 0, 0, 0),
    "-": (0, 0, 0, 0b11111, 0, 0, 0),
    ".": (0, 0, 0, 0, 0, 0b00100, 0b00100),
    "/": (0b00001, 0b00010, 0b00100, 0b01000, 0b10000, 0, 0),
    ":": (0, 0b00100, 0, 0, 0b00100, 0, 0),
    "+": (0, 0b00100, 0b00100, 0b11111, 0b00100, 0b00100, 0),
    "0": (0b01110, 0b10001, 0b10011, 0b10101, 0b11001, 0b10001, 0b01110),
    "1": (0b00100, 0b01100, 0b00100, 0b00100, 0b00100, 0b00100, 0b01110),
    "2": (0b01110, 0b10001, 0b00001, 0b00010, 0b00100, 0b01000, 0b11111),
    "3": (0b11110, 0b00001, 0b00001, 0b01110, 0b00001, 0b00001, 0b11110),
    "4": (0b00010, 0b00110, 0b01010, 0b10010, 0b11111, 0b00010, 0b00010),
    "5": (0b11111, 0b10000, 0b11110, 0b00001, 0b00001, 0b10001, 0b01110),
    "6": (0b01110, 0b10000, 0b10000, 0b11110, 0b10001, 0b10001, 0b01110),
    "7": (0b11111, 0b00001, 0b00010, 0b00100, 0b01000, 0b01000, 0b01000),
    "8": (0b01110, 0b10001, 0b10001, 0b01110, 0b10001, 0b10001, 0b01110),
    "9": (0b01110, 0b10001, 0b10001, 0b01111, 0b00001, 0b00001, 0b01110),
    "A": (0b01110, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001, 0b10001),
    "B": (0b11110, 0b10001, 0b10001, 0b11110, 0b10001, 0b10001, 0b11110),
    "C": (0b01110, 0b10001, 0b10000, 0b10000, 0b10000, 0b10001, 0b01110),
    "D": (0b11110, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b11110),
    "E": (0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b11111),
    "F": (0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b10000),
    "G": (0b01110, 0b10001, 0b10000, 0b10111, 0b10001, 0b10001, 0b01110),
    "H": (0b10001, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001, 0b10001),
    "I": (0b01110, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0b01110),
    "J": (0b00111, 0b00010, 0b00010, 0b00010, 0b00010, 0b10010, 0b01100),
    "K": (0b10001, 0b10010, 0b10100, 0b11000, 0b10100, 0b10010, 0b10001),
    "L": (0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b11111),
    "M": (0b10001, 0b11011, 0b10101, 0b10101, 0b10001, 0b10001, 0b10001),
    "N": (0b10001, 0b11001, 0b10101, 0b10011, 0b10001, 0b10001, 0b10001),
    "O": (0b01110, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01110),
    "P": (0b11110, 0b10001, 0b10001, 0b11110, 0b10000, 0b10000, 0b10000),
    "Q": (0b01110, 0b10001, 0b10001, 0b10001, 0b10101, 0b10010, 0b01101),
    "R": (0b11110, 0b10001, 0b10001, 0b11110, 0b10100, 0b10010, 0b10001),
    "S": (0b01111, 0b10000, 0b10000, 0b01110, 0b00001, 0b00001, 0b11110),
    "T": (0b11111, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100),
    "U": (0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01110),
    "V": (0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01010, 0b00100),
    "W": (0b10001, 0b10001, 0b10001, 0b10101, 0b10101, 0b10101, 0b01010),
    "X": (0b10001, 0b10001, 0b01010, 0b00100, 0b01010, 0b10001, 0b10001),
    "Y": (0b10001, 0b10001, 0b01010, 0b00100, 0b00100, 0b00100, 0b00100),
    "Z": (0b11111, 0b00001, 0b00010, 0b00100, 0b01000, 0b10000, 0b11111),
}

# 16x16 stamps for the fallback verdict. '#' is ink.
_GLYPH_HE = [
    "................",
    "......####......",
    ".....#....#.....",
    "....#......#....",
    "...##########...",
    "......#..#......",
    "......#..#......",
    "...##########...",
    "......#..#......",
    "......#..#......",
    "......#..#......",
    "......#..#......",
    ".....######.....",
    "................",
    "................",
    "................",
]
_GLYPH_GE = [
    "................",
    "...#......#.....",
    "...#......#.....",
    "...########.....",
    "...#......#.....",
    "...#......#.....",
    "...########.....",
    "................",
    "..##########....",
    "..#........#....",
    "..#........#....",
    "..#........#....",
    "..##########....",
    "................",
    "................",
    "................",
]
_GLYPH_BU = [
    "................",
    ".......#........",
    ".......#........",
    ".......#........",
    "..#############.",
    ".......#........",
    ".......#........",
    "......#.#.......",
    ".....#...#......",
    "....#.....#.....",
    "...#.......#....",
    "..#.........#...",
    "................",
    "................",
    "................",
    "................",
]


class _Canvas:
    def __init__(self, width: int, height: int, color: tuple[int, int, int]) -> None:
        self.width = width
        self.height = height
        self.pixels = bytearray(color * (width * height))

    def fill_rect(self, x: int, y: int, w: int, h: int, color: tuple[int, int, int]) -> None:
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.width, x + w)
        y1 = min(self.height, y + h)
        if x0 >= x1 or y0 >= y1:
            return
        row = bytes(color) * (x1 - x0)
        for yy in range(y0, y1):
            start = (yy * self.width + x0) * 3
            self.pixels[start : start + len(row)] = row

    def fill_circle(self, cx: int, cy: int, radius: int, color: tuple[int, int, int]) -> None:
        r2 = radius * radius
        for y in range(cy - radius, cy + radius + 1):
            for x in range(cx - radius, cx + radius + 1):
                if (x - cx) * (x - cx) + (y - cy) * (y - cy) <= r2:
                    self._plot(x, y, color)

    def stroke_circle(self, cx: int, cy: int, radius: int, color: tuple[int, int, int], width: int = 2) -> None:
        outer = radius * radius
        inner = max(0, radius - width) ** 2
        for y in range(cy - radius, cy + radius + 1):
            for x in range(cx - radius, cx + radius + 1):
                d = (x - cx) * (x - cx) + (y - cy) * (y - cy)
                if inner <= d <= outer:
                    self._plot(x, y, color)

    def text(self, x: int, y: int, value: str, color: tuple[int, int, int], scale: int = 2) -> None:
        cursor = x
        for char in value.upper():
            glyph = _FONT.get(char, _FONT[" "])
            for row, bits in enumerate(glyph):
                for col in range(5):
                    if bits & (1 << (4 - col)):
                        self.fill_rect(cursor + col * scale, y + row * scale, scale, scale, color)
            cursor += 6 * scale

    def stamp(self, x: int, y: int, rows: list[str], color: tuple[int, int, int], scale: int = 3) -> None:
        for row_index, row in enumerate(rows):
            for col_index, cell in enumerate(row):
                if cell == "#":
                    self.fill_rect(x + col_index * scale, y + row_index * scale, scale, scale, color)

    def _plot(self, x: int, y: int, color: tuple[int, int, int]) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            start = (y * self.width + x) * 3
            self.pixels[start : start + 3] = bytes(color)

    def to_png(self) -> bytes:
        raw = bytearray()
        stride = self.width * 3
        for y in range(self.height):
            raw.append(0)
            raw.extend(self.pixels[y * stride : (y + 1) * stride])

        def chunk(tag: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        ihdr = struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b"")
        )


def _render_fallback(report: CheckReport, png_path: Path) -> None:
    width, height = 880, 1180
    paper = (247, 241, 227)
    ink = (28, 25, 21)
    muted = (92, 84, 72)
    card = (255, 252, 245)
    pass_color = (31, 122, 77)
    fail_color = (180, 35, 24)
    accent = pass_color if report.passed else fail_color
    canvas = _Canvas(width, height, paper)
    canvas.fill_rect(24, 24, width - 48, height - 48, card)
    canvas.fill_rect(24, 24, width - 48, 10, accent)
    canvas.text(48, 52, "HEGE QUALITY GATE", ink, scale=3)
    canvas.text(48, 86, "LOCAL CHECK  PARSE ONLY", muted, scale=2)

    seal_x, seal_y, radius = 150, 210, 78
    canvas.stroke_circle(seal_x, seal_y, radius, accent, width=5)
    canvas.stroke_circle(seal_x, seal_y, radius - 10, accent, width=2)
    if report.passed:
        canvas.stamp(seal_x - 52, seal_y - 28, _GLYPH_HE, accent, scale=3)
        canvas.stamp(seal_x + 4, seal_y - 28, _GLYPH_GE, accent, scale=3)
        canvas.text(seal_x - 36, seal_y + 32, "PASS", accent, scale=2)
    else:
        canvas.stamp(seal_x - 70, seal_y - 28, _GLYPH_BU, accent, scale=3)
        canvas.stamp(seal_x - 18, seal_y - 28, _GLYPH_HE, accent, scale=3)
        canvas.stamp(seal_x + 34, seal_y - 28, _GLYPH_GE, accent, scale=3)
        canvas.text(seal_x - 36, seal_y + 32, "FAIL", accent, scale=2)

    canvas.text(280, 150, "SCORE", muted, scale=2)
    canvas.text(280, 176, f"{report.score}/100", ink, scale=5)
    canvas.text(280, 230, f"MINIMUM {report.min_score}", muted, scale=2)
    bar_w = 520
    filled = int(bar_w * max(0, min(100, report.score)) / 100)
    canvas.fill_rect(280, 258, bar_w, 16, (226, 216, 196))
    canvas.fill_rect(280, 258, filled, 16, accent)
    canvas.text(280, 286, f"FILES {report.files_checked}", muted, scale=2)

    y = 330
    canvas.text(48, y, "FINDINGS BY CATEGORY", ink, scale=2)
    y += 28
    for _key, english, _chinese, items in grouped_findings(report.findings):
        severity = worst_severity(items)
        color = fail_color if severity in {"critical", "error"} else (ink if items else muted)
        canvas.text(56, y, english.upper()[:28], color, scale=2)
        canvas.text(760, y, str(len(items)), color, scale=2)
        y += 24

    y += 12
    canvas.text(48, y, "FILES", ink, scale=2)
    y += 26
    shown = report.files[:8]
    for path in shown:
        canvas.text(56, y, path[-48:], muted, scale=2)
        y += 22
    leftover = len(report.files) - len(shown)
    if leftover > 0:
        canvas.text(56, y, f"+{leftover} MORE", muted, scale=2)

    canvas.text(48, height - 64, "HEGE  MIT  DOES NOT EXECUTE CHECKED CODE", muted, scale=2)
    png_path.write_bytes(canvas.to_png())

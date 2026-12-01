"""启动诊断界面并自动截取实验报告所需的四张窗口截图。"""

from __future__ import annotations

import argparse
import ctypes
import struct
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import DiagnosisApp, DEFAULT_MODEL


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32),
        ("biWidth", ctypes.c_int32),
        ("biHeight", ctypes.c_int32),
        ("biPlanes", ctypes.c_uint16),
        ("biBitCount", ctypes.c_uint16),
        ("biCompression", ctypes.c_uint32),
        ("biSizeImage", ctypes.c_uint32),
        ("biXPelsPerMeter", ctypes.c_int32),
        ("biYPelsPerMeter", ctypes.c_int32),
        ("biClrUsed", ctypes.c_uint32),
        ("biClrImportant", ctypes.c_uint32),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 3)]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


def png_chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def write_png(path: Path, width: int, height: int, pixels: bytes):
    scanlines = bytearray()
    stride = width * 4
    for row in range(height):
        start = row * stride
        scanlines.append(0)
        for offset in range(start, start + stride, 4):
            blue, green, red = pixels[offset : offset + 3]
            scanlines.extend((red, green, blue))
    data = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(
            b"IHDR",
            struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0),
        )
        + png_chunk(b"IDAT", zlib.compress(bytes(scanlines), 9))
        + png_chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def capture_window(root, path: Path):
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    root.lift()
    root.attributes("-topmost", True)
    root.update()
    time.sleep(0.25)

    hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
    rect = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise RuntimeError("无法读取窗口位置")
    width = rect.right - rect.left
    height = rect.bottom - rect.top

    screen_dc = user32.GetDC(0)
    memory_dc = gdi32.CreateCompatibleDC(screen_dc)
    bitmap = gdi32.CreateCompatibleBitmap(screen_dc, width, height)
    old_bitmap = gdi32.SelectObject(memory_dc, bitmap)
    try:
        if not gdi32.BitBlt(
            memory_dc,
            0,
            0,
            width,
            height,
            screen_dc,
            rect.left,
            rect.top,
            0x00CC0020,
        ):
            raise RuntimeError("窗口截图失败")
        header = BITMAPINFOHEADER(
            ctypes.sizeof(BITMAPINFOHEADER),
            width,
            -height,
            1,
            32,
            0,
            width * height * 4,
            0,
            0,
            0,
            0,
        )
        info = BITMAPINFO(header)
        pixels = ctypes.create_string_buffer(width * height * 4)
        lines = gdi32.GetDIBits(
            screen_dc,
            bitmap,
            0,
            height,
            pixels,
            ctypes.byref(info),
            0,
        )
        if lines != height:
            raise RuntimeError("无法读取截图像素")
        write_png(path, width, height, pixels.raw)
    finally:
        gdi32.SelectObject(memory_dc, old_bitmap)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory_dc)
        user32.ReleaseDC(0, screen_dc)
        root.attributes("-topmost", False)
    print(f"{path.name}: {width}x{height}")


def set_patient(app: DiagnosisApp):
    values = {
        "E_181": "否",
        "E_97": "是",
        "E_201": "是",
        "E_77": "否",
        "E_66": "是",
        "E_94": "是",
        "E_50": "不知道",
        "E_144": "不知道",
        "E_161": "是",
        "E_88": "是",
        "E_219": "是",
        "E_214": "是",
        "E_79": "否",
        "E_123": "否",
        "E_222": "不知道",
        "E_41": "不知道",
    }
    for key, value in values.items():
        app.feature_vars[key].set(value)
    app.age_var.set("25")
    app.sex_var.set("女")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="report_assets")
    parser.add_argument("--model", default=str(DEFAULT_MODEL))
    args = parser.parse_args()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        pass

    app = DiagnosisApp(Path(args.model))
    app.geometry("1200x750+0+0")
    app.update()
    capture_window(app, output / "01_启动界面.png")

    set_patient(app)
    app.diagnose()
    app.notebook.select(0)
    app.update()
    capture_window(app, output / "02_贝叶斯后验.png")

    app.notebook.select(1)
    app.update()
    capture_window(app, output / "03_决策树路径.png")

    app.notebook.select(2)
    app.update()
    capture_window(app, output / "04_结果对照.png")
    app.destroy()


if __name__ == "__main__":
    main()

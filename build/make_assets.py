# -*- coding: utf-8 -*-
"""Generate the application icon and the Windows version resource."""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from bh.version import APP_NAME, COPYRIGHT, DESCRIPTION, VENDOR, __version__


def make_icon(path: str) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QBuffer, QByteArray, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = []
    for s in sizes:
        img = QImage(s, s, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        grad = QLinearGradient(0, 0, s, s)
        grad.setColorAt(0.0, QColor("#1786d4"))
        grad.setColorAt(1.0, QColor("#0d5c96"))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        r = s * 0.16
        p.drawRoundedRect(QRectF(0, 0, s, s), r, r)
        p.setPen(QColor("#ffffff"))
        f = QFont("Segoe UI")
        f.setPixelSize(max(6, int(s * 0.46)))
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(0, 0, s, s), Qt.AlignCenter, "BH")
        p.end()
        images.append(img)

    # Write a multi-resolution .ico by hand: Qt cannot save ICO with several
    # sizes in one file.
    import struct

    pngs = []
    for img in images:
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QBuffer.WriteOnly)
        img.save(buf, "PNG")
        buf.close()
        pngs.append(bytes(ba))

    n = len(pngs)
    header = struct.pack("<HHH", 0, 1, n)
    offset = 6 + 16 * n
    entries, blobs = b"", b""
    for size, blob in zip(sizes, pngs):
        w = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", w, w, 0, 0, 1, 32, len(blob), offset)
        blobs += blob
        offset += len(blob)
    with open(path, "wb") as fh:
        fh.write(header + entries + blobs)


def make_version_info(path: str) -> None:
    major, minor, patch = (list(int(x) for x in __version__.split(".")) + [0, 0, 0])[:3]
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({major}, {minor}, {patch}, 0),
    prodvers=({major}, {minor}, {patch}, 0),
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040904B0',
        [StringStruct('CompanyName', '{VENDOR}'),
         StringStruct('FileDescription', '{APP_NAME} - {DESCRIPTION}'),
         StringStruct('FileVersion', '{__version__}'),
         StringStruct('InternalName', 'BechardHumaniser'),
         StringStruct('LegalCopyright', '{COPYRIGHT}'),
         StringStruct('OriginalFilename', 'Bechard Humaniser.exe'),
         StringStruct('ProductName', '{APP_NAME}'),
         StringStruct('ProductVersion', '{__version__}')])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


if __name__ == "__main__":
    ico = os.path.join(HERE, "bh.ico")
    ver = os.path.join(HERE, "version_info.txt")
    make_icon(ico)
    make_version_info(ver)
    print("icon:", ico, os.path.getsize(ico), "bytes")
    print("version:", ver)

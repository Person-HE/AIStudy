# -*- coding: utf-8 -*-
"""生成一份 pypdf 可读的合法单页 PDF（E2E 上传用），并 pypdf 抽验文本。"""
from pathlib import Path

OUT = Path(r"D:\project\OpenAPP\AIStudy\.dd\_work\e2e\valid.pdf")
TEXT = "Loop invariant guide. Initialize the invariant before the loop. Maintain it every iteration. Use it to conclude at termination."

objs = []
objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
objs.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
stream = f"BT /F1 11 Tf 36 700 Td ({TEXT}) Tj ET".encode()
objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>")
objs.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

buf = bytearray(b"%PDF-1.4\n")
offsets = []
for i, o in enumerate(objs, start=1):
    offsets.append(len(buf))
    buf += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
xref_at = len(buf)
buf += f"xref\n0 {len(objs)+1}\n".encode()
buf += b"0000000000 65535 f \n"
for off in offsets:
    buf += f"{off:010d} 00000 n \n".encode()
buf += f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode()
OUT.write_bytes(bytes(buf))

import pypdf
r = pypdf.PdfReader(str(OUT))
t = r.pages[0].extract_text()
print("READBACK:", t[:80])
assert "Loop invariant" in t
print("VALID OK")

import sys, fitz, numpy as np
from rapidocr_onnxruntime import RapidOCR
pdf, out = sys.argv[1], sys.argv[2]
ocr = RapidOCR(); doc = fitz.open(pdf); o = open(out, 'w')
for i, p in enumerate(doc):
    w = p.rect.width
    zoom = max(1.0, 1600 / w) if w < 300 else 2.0
    pix = p.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csGRAY)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w)
    img = np.stack([img]*3, -1)
    res, _ = ocr(img)
    lines = []
    if res:
        # sort by y then x, group rows
        items = sorted(res, key=lambda r: (round(r[0][0][1]/12), r[0][0][0]))
        lines = [r[1] for r in items]
    o.write(f"\n\n=== PAGE {i+1} ===\n" + "\n".join(lines)); o.flush()
    if i % 10 == 0: print(i, flush=True)

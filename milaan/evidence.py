"""Render the source line of a finding as an image strip cut from the PDF page, with the line highlighted."""
import base64, re, os
import pymupdf

def _open(path):
    return pymupdf.open(path)   # fresh handle each time: the highlight is drawn on an in-memory page

def snippet(path, page_no, text, zoom=1.6):
    try:
        doc = _open(path); page = doc[page_no - 1]
    except Exception:
        return None
    target = [t for t in re.split(r"\s+", text) if t]
    if not target: return None
    words = page.get_text("words")
    lines = {}
    for x0, y0, x1, y1, w, *_ in words:
        key = round((y0 + y1) / 2 / 3)
        lines.setdefault(key, []).append((x0, y0, x1, y1, w))
    best, score = None, 0
    tset = set(target)
    for key, ws in lines.items():
        toks = {w for *_, w in ws}
        sc = len(tset & toks) / len(tset)
        if sc > score: best, score = ws, sc
    if not best or score < 0.5: return None
    x0 = min(w[0] for w in best); y0 = min(w[1] for w in best); x1 = max(w[2] for w in best); y1 = max(w[3] for w in best)
    r = page.rect
    hl = pymupdf.Rect(max(r.x0 + 20, x0 - 6), y0 - 2, min(r.x1 - 20, x1 + 6), y1 + 2)
    shape = page.new_shape(); shape.draw_rect(hl); shape.finish(color=(0.80, 0.25, 0.05), fill=(1, 0.85, 0.2), fill_opacity=0.28, width=0.8); shape.commit()
    clip = pymupdf.Rect(r.x0 + 25, max(r.y0, y0 - 62), r.x1 - 25, min(r.y1, y1 + 40))
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip)
    return "data:image/jpeg;base64," + base64.b64encode(pix.tobytes("jpg", jpg_quality=62)).decode()

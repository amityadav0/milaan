"""Core model. Every extracted value keeps its source: document, page (or sheet/slide), line (or row), raw text."""
import re, subprocess, os
from dataclasses import dataclass, field, asdict

CH = r"(\d{2,3})\s*\+\s*(\d{3})"
SPAN1 = r"(\d+)\s*[xX×]\s*(\d+(?:\.\d+)?)"
SPANCHAIN = re.compile(r"\d+\s*[xX×]\s*\d+(?:\.\d+)?(?:\s*\+\s*\d+\s*[xX×]\s*\d+(?:\.\d+)?)*")
SPAN = re.compile(SPAN1)

def ch_m(s):
    m = re.search(CH, str(s))
    return int(m.group(1)) * 1000 + int(m.group(2)) if m else None

def ch_s(m):
    return f"{int(m) // 1000}+{int(m) % 1000:03d}"

def parse_spans(text):
    """'4x30 + 4x35 + 4x30' -> [(4,30.0),(4,35.0),(4,30.0)]; only the first span chain in the text is read."""
    m = SPANCHAIN.search(str(text))
    if not m: return None
    return [(int(a), float(b)) for a, b in SPAN.findall(m.group(0))]

def span_sig(spans):
    """Order-free signature: sorted list of individual span lengths."""
    out = []
    for n, l in spans: out += [round(l, 2)] * n
    return tuple(sorted(out))

def span_total(spans):
    return round(sum(n * l for n, l in spans), 2)

def span_str(spans):
    return " + ".join(f"{n} x {l:g}" for n, l in spans)

def inr(x):
    """Indian digit grouping."""
    x = int(round(x)); s = str(abs(x))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2: parts.insert(0, head[-2:]); head = head[:-2]
        if head: parts.insert(0, head)
        s = ",".join(parts + [tail])
    return ("-" if x < 0 else "") + "Rs " + s

@dataclass
class Src:
    doc: str            # document key, e.g. "Schedule B"
    page: int = 0       # PDF page / slide number; 0 for workbooks
    line: int = 0       # text line on page / sheet row
    text: str = ""      # raw row text
    where: str = ""     # table / sheet name
    def ref(self):
        if self.doc.startswith("Cost"): return f"{self.doc}, sheet '{re.sub(r' [(](major|box|pipe)[)]$', '', self.where)}'" + (f", row {self.line}" if self.line else "")
        if self.doc.startswith("PATSC"): return f"{self.doc}, slide {self.page}"
        return f"{self.doc}, page {self.page}" + (f", {self.where}" if self.where else "")

@dataclass
class Fact:
    kind: str
    ch: int | None
    src: Src
    ch_to: int | None = None
    attrs: dict = field(default_factory=dict)

@dataclass
class Finding:
    check: str
    severity: str        # Critical / Major / Minor / Advisory
    title: str
    detail: str
    evidence: list
    values: dict = field(default_factory=dict)
    action: str = ""
    basis: str = ""      # requirement / rule relied on
    impact: float | None = None
    impact_note: str = ""
    key: str = ""        # stable id of the thing the finding is about
    ch: int | None = None
    def to_dict(self):
        return asdict(self)

def pdf_pages(path, cache):
    os.makedirs(cache, exist_ok=True)
    out = os.path.join(cache, os.path.basename(path)[:-4] + ".txt")
    if not os.path.exists(out):
        subprocess.run(["pdftotext", "-layout", path, out], check=True)
    with open(out, encoding="utf-8", errors="replace") as f:
        return [p.split("\n") for p in f.read().split("\f")]

def lines(pages):
    for pi, pg in enumerate(pages, 1):
        for li, ln in enumerate(pg, 1):
            yield pi, li, ln

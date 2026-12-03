"""HWPX 본문 추출. 표는 한 행을 한 줄(칸은 ' | '로 구분)로 만든다."""
import re
import zipfile
import xml.etree.ElementTree as ET

PHONE = re.compile(r"\(?\b0\d{1,2}-\d{3,4}-\d{4}\)?")
STAFF_TABLE_MARKS = ("담당자", "책임자")


def _tag(el):
    return el.tag.rsplit("}", 1)[-1]


def _clean(text):
    return re.sub(r"\s+", " ", PHONE.sub("", text)).strip()


def _walk(el, lines, buf):
    tag = _tag(el)
    if tag == "t":
        buf.append("".join(el.itertext()))
        return
    if tag == "tbl":
        _flush(lines, buf)
        lines.extend(_table(el))
        return
    for child in el:
        _walk(child, lines, buf)
    if tag == "p":
        _flush(lines, buf)


def _flush(lines, buf):
    text = _clean("".join(buf))
    buf.clear()
    if text:
        lines.append(text)


def _table(tbl):
    rows = []
    for tr in (c for c in tbl if _tag(c) == "tr"):
        cells = []
        for tc in (c for c in tr if _tag(c) == "tc"):
            inner, buf = [], []
            _walk(tc, inner, buf)
            _flush(inner, buf)
            cells.append(" ".join(inner))
        if any(cells):
            rows.append(" | ".join(cells))
    # 담당자 이름·연락처 표는 개인정보이므로 통째로 뺀다
    joined = "".join(rows).replace(" ", "")
    if all(mark in joined for mark in STAFF_TABLE_MARKS) and len(rows) <= 10:
        return []
    return rows


def extract_lines(path):
    lines = []
    with zipfile.ZipFile(path) as z:
        sections = sorted(
            (n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)),
            key=lambda n: int(re.search(r"\d+", n).group()),
        )
        for name in sections:
            buf = []
            _walk(ET.fromstring(z.read(name)), lines, buf)
            _flush(lines, buf)
    return lines

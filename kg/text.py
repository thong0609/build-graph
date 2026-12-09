"""Chuẩn hóa văn bản tiếng Việt để so khớp tên (khóa), tách năm, số kỳ."""
import re
import unicodedata

# kiểu bỏ dấu cũ (hoà, thuý) -> kiểu mới (hòa, thúy) để hai cách viết cho cùng khóa
_TONE = {"oà": "òa", "oá": "óa", "oả": "ỏa", "oã": "õa", "oạ": "ọa",
         "oè": "òe", "oé": "óe", "oẻ": "ỏe", "oẽ": "õe", "oẹ": "ọe",
         "uỳ": "ùy", "uý": "úy", "uỷ": "ủy", "uỹ": "ũy", "uỵ": "ụy"}
_TONE_RE = re.compile("|".join(_TONE))
_TOKEN = re.compile(r"\w+", re.UNICODE)
_PAREN = re.compile(r"\([^()]*\)|\[[^\[\]]*\]")
YEAR = re.compile(r"(?<!\d)(1[0-9]{3}|20[0-9]{2})(?!\d)")
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def norm(s):
    """NFC, chữ thường, thống nhất vị trí dấu thanh, gộp khoảng trắng."""
    s = unicodedata.normalize("NFC", s or "").lower()
    s = _TONE_RE.sub(lambda m: _TONE[m.group(0)], s)
    return re.sub(r"\s+", " ", s).strip()


def fold(s):
    """Khóa tìm kiếm không dấu: chữ thường, bỏ dấu tiếng Việt, đ -> d, gộp khoảng trắng, bỏ dấu câu.
    "Tỉnh Hải Dương" -> "tinh hai duong"; "TP.HCM" -> "tp hcm"."""
    s = unicodedata.normalize("NFD", (s or "").lower().replace("đ", "d").replace("Đ", "d"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(_TOKEN.findall(s))


def tokens(s):
    return _TOKEN.findall(norm(s))


def apply_replacements(s, replacements):
    for pat, rep in replacements or ():
        s = re.sub(pat, rep, s)
    return s


def parentheticals(name):
    return [m.group(0)[1:-1] for m in _PAREN.finditer(name or "")]


def strip_paren(name):
    return re.sub(r"\s+", " ", _PAREN.sub(" ", name or "")).strip(" -–—,")


_HIST_YEAR = re.compile(r"(?:\bnăm\s+|\()(\d{3})(?!\d)", re.I)


def hist_years(s):
    """Năm 4 chữ số + năm 3 chữ số khi ghi rõ ("năm 938", "(981)") — dùng cho sự kiện lịch sử."""
    return set(YEAR.findall(s or "")) | set(_HIST_YEAR.findall(s or ""))


def years(s):
    return [int(y) for y in YEAR.findall(s or "")]


def single_year(s):
    ys = sorted(set(years(s)))
    return ys[0] if len(ys) == 1 else None


def roman_to_int(s):
    s = s.upper()
    if not s or any(c not in _ROMAN for c in s):
        return None
    total, prev = 0, 0
    for c in reversed(s):
        v = _ROMAN[c]
        total += -v if v < prev else v
        prev = max(prev, v)
    return total


def to_int(s):
    return int(s) if s.isdigit() else roman_to_int(s)


def is_roman(tok):
    return bool(tok) and all(c in "IVXLC" for c in tok.upper())


def is_acronym(tok):
    """Từ viết tắt IN HOA (không tính số La Mã)."""
    return len(tok) >= 2 and tok.isupper() and tok.isalpha() and not is_roman(tok)

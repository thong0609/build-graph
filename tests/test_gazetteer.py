"""Hồi quy nhận diện địa danh (gazetteer) — dùng danh mục hành chính thật trong config/admin_units."""
from pathlib import Path

import pytest

from kg.common import load_yaml
from kg.gazetteer import Gazetteer

BASE = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def gaz():
    return Gazetteer(load_yaml(BASE / "config/relation_rules.yaml")["admin"], BASE)


def deepest_names(gaz, text):
    return [gaz.units[u]["name"] for u in gaz.resolve(text)[1]]


@pytest.mark.parametrize("text, expect", [
    # không khớp vắt qua dấu ngoặc ("xã An Ninh (Tây Ninh)" không phải "xã An Ninh Tây")
    ("HĐND xã An Ninh (Tây Ninh)", ["Xã An Ninh"]),
    ("UBND xã An Ninh Tây (Long An)", ["Xã An Ninh Tây"]),
    # tiền tố "huyện" nhưng tỉnh nêu trong tên có đơn vị cùng tên khác loại -> lấy đơn vị của tỉnh đó
    ("Tòa án nhân dân huyện Tân Uyên (Bình Dương)", ["Thành phố Tân Uyên"]),
    ("Tòa án nhân dân huyện Tân Uyên (Lai Châu)", ["Huyện Tân Uyên"]),
    # tiền tố đúng loại đơn vị
    ("thị xã Sơn Tây (Hà Nội)", ["Thị xã Sơn Tây"]),
    ("huyện Sơn Tây (Quảng Ngãi)", ["Huyện Sơn Tây"]),
    # gạch ngang trong tên tỉnh không tách đoạn
    ("Công an tỉnh Bà Rịa - Vũng Tàu", ["Tỉnh Bà Rịa - Vũng Tàu"]),
])
def test_resolve(gaz, text, expect):
    assert deepest_names(gaz, text) == expect


def test_different_provinces_resolve_differently(gaz):
    a = gaz.resolve("HĐND xã An Ninh (Cần Thơ)")[1]
    b = gaz.resolve("HĐND xã An Ninh (Tây Ninh)")[1]
    assert a and b and set(a).isdisjoint(b)

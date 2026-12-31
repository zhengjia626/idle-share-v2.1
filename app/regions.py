"""标准行政区划校验与静态数据加载。

静态数据由 ``scripts/generate_admin_divisions.py`` 生成到
``static/admin-divisions/``：``index.json`` 列出省级条目，每个省一个
``<code>.json``（市 → 区县 → 街道）。这里按需读取并缓存，避免把全量
数据内联进页面。

校验规则（对应 ADR-30 D4 / D5）：

* 四级均可为空——全部留空表示「不限」，对应数据库 NULL；
* 下级不得脱离上级：填了市就必须填省，填了区县就必须填市，街道同理；
* 每一级必须是上一级的真实下级（省 → 市 → 区县 → 街道逐级匹配）。
"""

import json
import os

from flask import current_app

from .errors import APIError

REGION_FIELDS = ("province", "city", "district", "street")
DIVISIONS_DIRNAME = "admin-divisions"

_INDEX_CACHE = {}
_PROVINCE_CACHE = {}


def _divisions_dir():
    return os.path.join(current_app.static_folder, DIVISIONS_DIRNAME)


def _read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def load_index():
    """Return the province index (``{"provinces": [...]}``)."""
    dirpath = _divisions_dir()
    if dirpath not in _INDEX_CACHE:
        path = os.path.join(dirpath, "index.json")
        if not os.path.exists(path):
            raise APIError(
                500, "Admin division data is missing; "
                "run scripts/generate_admin_divisions.py"
            )
        _INDEX_CACHE[dirpath] = _read_json(path)
    return _INDEX_CACHE[dirpath]


def load_province(name):
    """Return one province tree (``{code, name, cities}``) or None."""
    dirpath = _divisions_dir()
    cache = _PROVINCE_CACHE.setdefault(dirpath, {})
    if name in cache:
        return cache[name]
    filename = None
    for entry in load_index().get("provinces", []):
        if entry.get("name") == name:
            filename = entry.get("file")
            break
    if filename is None:
        cache[name] = None
        return None
    path = os.path.join(dirpath, filename)
    if not os.path.exists(path):
        raise APIError(
            500, "Admin division file %s is missing" % filename
        )
    cache[name] = _read_json(path)
    return cache[name]


def clear_cache():
    """Drop cached division data (used by tests)."""
    _INDEX_CACHE.clear()
    _PROVINCE_CACHE.clear()


def clean_region_value(value, field):
    """Normalise one region field: blank becomes None, non-str rejected."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise APIError(400, "%s must be a string or null" % field)
    return value.strip() or None


def validate_region(province, city, district, street):
    """Validate a four-level region and return the cleaned values.

    All four may be None (「不限」).  A child level requires its parent,
    and every level must be a real child of the level above it.
    """
    province = clean_region_value(province, "province")
    city = clean_region_value(city, "city")
    district = clean_region_value(district, "district")
    street = clean_region_value(street, "street")

    if city and not province:
        raise APIError(400, "city requires province")
    if district and not city:
        raise APIError(400, "district requires city")
    if street and not district:
        raise APIError(400, "street requires district")
    if not province:
        return {
            "province": None, "city": None,
            "district": None, "street": None,
        }

    tree = load_province(province)
    if tree is None:
        raise APIError(400, "Unknown province '%s'" % province)
    if not city:
        return {
            "province": province, "city": None,
            "district": None, "street": None,
        }

    cities = tree.get("cities") or {}
    if city not in cities:
        raise APIError(
            400, "Unknown city '%s' in province '%s'" % (city, province)
        )
    districts = cities[city]
    if not district:
        return {
            "province": province, "city": city,
            "district": None, "street": None,
        }

    if district not in districts:
        raise APIError(
            400, "Unknown district '%s' in city '%s'" % (district, city)
        )
    if not street:
        return {
            "province": province, "city": city,
            "district": district, "street": None,
        }

    if street not in districts[district]:
        raise APIError(
            400, "Unknown street '%s' in district '%s'"
            % (street, district)
        )
    return {
        "province": province, "city": city,
        "district": district, "street": street,
    }


def region_fields_from(data, existing=None):
    """Extract and validate region fields from a payload.

    ``existing`` supplies the current row values so partial updates keep
    the untouched levels and stay consistent.
    """
    existing = existing or {}
    values = {
        field: (data[field] if field in data else existing.get(field))
        for field in REGION_FIELDS
    }
    return validate_region(
        values["province"], values["city"],
        values["district"], values["street"],
    )

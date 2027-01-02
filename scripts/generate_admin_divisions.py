#!/usr/bin/env python3
"""生成标准行政区划静态数据（省 → 市 → 区县 → 街道），按省拆分为按需加载的文件。

输入：外部全量区划树 JSON（``--source``），结构为::

    [{"code": "11", "name": "北京市",
      "children": [{"code": "1101", "name": "市辖区",
                    "children": [{"code": "110101", "name": "东城区",
                                  "children": [{"code": "110101001",
                                                "name": "东华门街道"}]}]}]}]

输出（写入 ``static/admin-divisions/``）::

    index.json   {"provinces": [
                    {"code": "11", "name": "北京市", "file": "11.json"}]}
    11.json      {"code": "11", "name": "北京市",
                  "cities": {"市辖区": {"东城区": ["东华门街道", ...]}}}
    SOURCE.md    数据来源与许可说明

按省拆分后，前端只需先取 ``index.json``（几十 KB 以内），选中某省再取该省文件，
避免把全量（约 4 万条街道）内联进每个页面。

数据来源：modood/Administrative-divisions-of-China 的 ``dist/pcas-code.json``
（民政部 / 国家统计局区划代码整理，WTFPL 许可）。下载命令见 SOURCE.md。
"""

import argparse
import json
import os
import sys

OUT_DIRNAME = "admin-divisions"
SOURCE_URL = (
    "https://raw.githubusercontent.com/modood/"
    "Administrative-divisions-of-China/master/dist/pcas-code.json"
)
SOURCE_REPO = "https://github.com/modood/Administrative-divisions-of-China"
SOURCE_LICENSE = "WTFPL (Do What The Fuck You Want To Public License)"

SOURCE_MD = """# 行政区划静态数据

本目录由 `scripts/generate_admin_divisions.py` 生成，**请勿手工编辑**。

- 结构：`index.json`（省级索引）+ `<省级代码>.json`（该省的市 / 区县 / 街道）
- 四级：省 → 市 → 区县 → 街道（乡镇）
- 来源：{repo} 的 `dist/pcas-code.json`
- 许可：{license}
- 下载：`curl -o pcas-code.json {url}`

重新生成：

```bash
python scripts/generate_admin_divisions.py --source pcas-code.json
```

说明：直辖市的市级名称沿用数据源的「市辖区」，未做改写。
"""


class SourceError(Exception):
    """The source tree does not match the expected four-level shape."""


def load_tree(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def build_province(node):
    """Convert one province node into ``{code, name, cities}``.

    ``cities`` maps city name → district name → list of street names.
    """
    code = node.get("code")
    name = node.get("name")
    if not code or not name:
        raise SourceError("province node missing code or name")
    cities = {}
    for city in node.get("children") or []:
        city_name = city.get("name")
        if not city_name:
            raise SourceError("city node missing name in %s" % name)
        districts = {}
        for district in city.get("children") or []:
            district_name = district.get("name")
            if not district_name:
                raise SourceError(
                    "district node missing name in %s/%s" % (name, city_name)
                )
            streets = [
                street.get("name")
                for street in district.get("children") or []
                if street.get("name")
            ]
            districts[district_name] = streets
        cities[city_name] = districts
    return {"code": code, "name": name, "cities": cities}


def validate(entries):
    """Reject trees that would break the four-level cascade."""
    for entry in entries:
        if not entry["cities"]:
            raise SourceError("province %s has no city" % entry["name"])
        for city_name, districts in entry["cities"].items():
            if not districts:
                raise SourceError(
                    "city %s/%s has no district" % (entry["name"], city_name)
                )
            for district_name, streets in districts.items():
                if not streets:
                    raise SourceError(
                        "district %s/%s/%s has no street"
                        % (entry["name"], city_name, district_name)
                    )


def write_outputs(entries, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for stale in os.listdir(out_dir):
        if stale.endswith(".json"):
            os.remove(os.path.join(out_dir, stale))
    index = {"provinces": []}
    for entry in entries:
        filename = "%s.json" % entry["code"]
        index["provinces"].append({
            "code": entry["code"],
            "name": entry["name"],
            "file": filename,
        })
        with open(os.path.join(out_dir, filename), "w",
                  encoding="utf-8") as handle:
            json.dump(entry, handle, ensure_ascii=False,
                      separators=(",", ":"))
    with open(os.path.join(out_dir, "index.json"), "w",
              encoding="utf-8") as handle:
        json.dump(index, handle, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(out_dir, "SOURCE.md"), "w",
              encoding="utf-8") as handle:
        handle.write(SOURCE_MD.format(
            repo=SOURCE_REPO, license=SOURCE_LICENSE, url=SOURCE_URL,
        ))


def stats(entries):
    city = sum(len(e["cities"]) for e in entries)
    district = sum(
        len(districts)
        for e in entries
        for districts in e["cities"].values()
    )
    street = sum(
        len(streets)
        for e in entries
        for districts in e["cities"].values()
        for streets in districts.values()
    )
    return len(entries), city, district, street


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", required=True,
        help="path to the full four-level division tree JSON",
    )
    parser.add_argument(
        "--out", default=None,
        help="output directory (default: static/admin-divisions)",
    )
    args = parser.parse_args(argv)

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = args.out or os.path.join(root, "static", OUT_DIRNAME)

    try:
        tree = load_tree(args.source)
        entries = [build_province(node) for node in tree]
        validate(entries)
    except (SourceError, ValueError, KeyError, TypeError) as exc:
        print("数据源校验失败：%s" % exc, file=sys.stderr)
        return 1

    write_outputs(entries, out_dir)
    province, city, district, street = stats(entries)
    print("已生成 %s" % out_dir)
    print("省 %d / 市 %d / 区县 %d / 街道 %d"
          % (province, city, district, street))
    return 0


if __name__ == "__main__":
    sys.exit(main())

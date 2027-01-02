# 行政区划静态数据

本目录由 `scripts/generate_admin_divisions.py` 生成，**请勿手工编辑**。

- 结构：`index.json`（省级索引）+ `<省级代码>.json`（该省的市 / 区县 / 街道）
- 四级：省 → 市 → 区县 → 街道（乡镇）
- 来源：https://github.com/modood/Administrative-divisions-of-China 的 `dist/pcas-code.json`
- 许可：WTFPL (Do What The Fuck You Want To Public License)
- 下载：`curl -o pcas-code.json https://raw.githubusercontent.com/modood/Administrative-divisions-of-China/master/dist/pcas-code.json`

重新生成：

```bash
python scripts/generate_admin_divisions.py --source pcas-code.json
```

说明：直辖市的市级名称沿用数据源的「市辖区」，未做改写。

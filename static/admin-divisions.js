/* 行政区划按需加载与四级联动（省 → 市 → 区县 → 街道）。
 *
 * 数据由 scripts/generate_admin_divisions.py 生成到 static/admin-divisions/：
 * index.json 列出省级条目，选中某省后再取该省文件，避免把全量数据内联进页面。
 *
 * 四级均可留空（「不限」）；下级随上级变化重置，填了上级才会出现下级选项。
 */
(function (global) {
  "use strict";

  var BASE = "/static/admin-divisions/";
  var PLACEHOLDER = "不限";
  var indexPromise = null;
  var provinceCache = {};

  function fetchJson(url) {
    return fetch(url).then(function (response) {
      if (!response.ok) {
        throw new Error("加载行政区划失败（HTTP " + response.status + "）");
      }
      return response.json();
    });
  }

  function loadIndex() {
    if (!indexPromise) {
      indexPromise = fetchJson(BASE + "index.json");
    }
    return indexPromise;
  }

  function loadProvince(name) {
    if (provinceCache[name]) {
      return provinceCache[name];
    }
    provinceCache[name] = loadIndex().then(function (index) {
      var entries = index.provinces || [];
      for (var i = 0; i < entries.length; i += 1) {
        if (entries[i].name === name) {
          return fetchJson(BASE + entries[i].file);
        }
      }
      throw new Error("未知省份：" + name);
    });
    return provinceCache[name];
  }

  function setOptions(select, items, selected) {
    if (!select) {
      return;
    }
    select.innerHTML = "";
    var blank = document.createElement("option");
    blank.value = "";
    blank.textContent = PLACEHOLDER;
    select.appendChild(blank);
    (items || []).forEach(function (value) {
      var option = document.createElement("option");
      option.value = value;
      option.textContent = value;
      if (value === selected) {
        option.selected = true;
      }
      select.appendChild(option);
    });
  }

  function initRegionCascade(config) {
    var province = config.province;
    var city = config.city;
    var district = config.district;
    var street = config.street;
    var values = config.values || {};
    var onChange = config.onChange || function () {};
    var tree = null;

    function notify() {
      onChange({
        province: province ? province.value : "",
        city: city ? city.value : "",
        district: district ? district.value : "",
        street: street ? street.value : ""
      });
    }

    function fillDistricts(selected) {
      var districts = [];
      if (tree && city && city.value && tree.cities[city.value]) {
        districts = Object.keys(tree.cities[city.value]);
      }
      setOptions(district, districts, selected);
    }

    function fillStreets(selected) {
      var streets = [];
      if (tree && city && city.value && district && district.value) {
        var bucket = tree.cities[city.value] || {};
        streets = bucket[district.value] || [];
      }
      setOptions(street, streets, selected);
    }

    function fillCities(selected) {
      var cities = tree ? Object.keys(tree.cities || {}) : [];
      setOptions(city, cities, selected);
    }

    function onProvinceChange() {
      var name = province.value;
      setOptions(city, [], "");
      setOptions(district, [], "");
      setOptions(street, [], "");
      tree = null;
      notify();
      if (!name) {
        return;
      }
      loadProvince(name).then(function (loaded) {
        if (province.value !== name) {
          return;
        }
        tree = loaded;
        fillCities("");
        notify();
      }).catch(function (error) {
        onChange(null, error);
      });
    }

    function onCityChange() {
      fillDistricts("");
      fillStreets("");
      notify();
    }

    function onDistrictChange() {
      fillStreets("");
      notify();
    }

    if (province) {
      province.addEventListener("change", onProvinceChange);
    }
    if (city) {
      city.addEventListener("change", onCityChange);
    }
    if (district) {
      district.addEventListener("change", onDistrictChange);
    }
    if (street) {
      street.addEventListener("change", notify);
    }

    // serverRendered 为真时，省级选项已由服务端写入 HTML，跳过
    // loadIndex，直接监听并按需加载下级；否则由 JS 全量渲染首屏。
    if (!config.serverRendered) {
      setOptions(province, [], values.province);
      setOptions(city, [], values.city);
      setOptions(district, [], values.district);
      setOptions(street, [], values.street);
    }

    return (config.serverRendered
      ? Promise.resolve(null)
      : loadIndex().then(function (index) {
          var names = (index.provinces || []).map(function (entry) {
            return entry.name;
          });
          setOptions(province, names, values.province);
          return null;
        })
    ).then(function () {
      if (!values.province) {
        notify();
        return null;
      }
      return loadProvince(values.province).then(function (loaded) {
        tree = loaded;
        fillCities(values.city);
        fillDistricts(values.district);
        fillStreets(values.street);
        notify();
        return null;
      });
    }).catch(function (error) {
      onChange(null, error);
      return null;
    });
  }

  global.AdminDivisions = {
    loadIndex: loadIndex,
    loadProvince: loadProvince,
    initRegionCascade: initRegionCascade
  };
}(window));

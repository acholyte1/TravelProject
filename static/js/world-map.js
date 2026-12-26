/* The GeoJSON feature names are the checked-in ADM0_A3 identifiers. */
(function (global) {
    "use strict";
    const COLORS = Object.freeze({LIFE: "#805ad5", WORK: "#2563eb", TRIP: "#19865c", PICK: "#d97706"});
    const LABELS = Object.freeze({LIFE: "일상·무기한", WORK: "출장", TRIP: "여행", PICK: "방문 희망"});
    const EMPTY = "#dbe3eb";
    const MAP_NAME = "travel-natural-earth-5.1.2-50m";
    let loaded;
    const load = (assetBase) => {
        if (!loaded) {
            const get = (path) => fetch(`${assetBase}/${path}`).then(r => {
                if (!r.ok) throw new Error(`Map resource ${r.status}: ${path}`);
                return r.json();
            });
            loaded = Promise.all([get("world-50m.geojson"), get("world-50m-keys.json")])
                .then(([geo, keys]) => {
                    const catalogue = new Map(keys.items.map(item => [item.code, item]));
                    if (catalogue.size !== keys.key_count || geo.features.length !== catalogue.size ||
                        new Set(geo.features.map(f => f.properties.name)).size !== catalogue.size ||
                        geo.features.some(f => !catalogue.has(f.properties.name))) {
                        throw new Error("Map and key catalogue differ");
                    }
                    global.echarts.registerMap(MAP_NAME, geo);
                    return catalogue;
                }).catch(error => { loaded = undefined; throw error; });
        }
        return loaded;
    };
    function resolve(catalogue, rows) {
        const records = new Map();
        const unplotted = [];
        const duplicates = new Set();
        for (const row of rows) {
            // No matching by labels, alternate names, or parent sovereignty.
            if (!catalogue.has(row.map_code) || !Object.hasOwn(COLORS, row.status)) {
                unplotted.push(row);
            } else if (records.has(row.map_code)) {
                duplicates.add(row.map_code);
                unplotted.push(row);
            } else {
                records.set(row.map_code, row);
            }
        }
        for (const code of duplicates) {
            unplotted.push(records.get(code));
            records.delete(code);
        }
        return {records, unplotted};
    }
    async function create(container, rows, options = {}) {
        const catalogue = await load(options.assetBase || "/static/maps");
        const chart = global.echarts.init(container, null, {renderer: "canvas"});
        let rendered = new Map();
        let resizeObserver;
        function setRows(next) {
            const result = resolve(catalogue, next);
            rendered = result.records;
            const regions = [...rendered].map(([name, row]) => ({
                name, itemStyle: {areaColor: COLORS[row.status]},
                emphasis: {itemStyle: {areaColor: COLORS[row.status], borderColor: "#202b39", borderWidth: 1.5}},
            }));
            const markers = [...rendered].filter(([code]) => catalogue.get(code).marker).map(([name, row]) => {
                const {longitude, latitude} = catalogue.get(name);
                // Keep both hit targets accessible at world scale without changing their coordinates.
                const adjacent = rendered.has("HKG") && rendered.has("MAC");
                const symbolOffset = adjacent && name === "HKG" ? [3, -7]
                    : adjacent && name === "MAC" ? [-3, 7] : [0, 0];
                return {name, value: [longitude, latitude, row.count ?? 0], symbolOffset,
                    itemStyle: {color: COLORS[row.status]}};
            });
            chart.setOption({
                animation: false,
                tooltip: {trigger: "item", renderMode: "richText", formatter(params) {
                    const rec = rendered.get(params.name);
                    return rec ? `${rec.name} · ${LABELS[rec.status]}` : (catalogue.get(params.name)?.name_ko || "");
                }},
                geo: {
                    map: MAP_NAME, roam: true, zoom: 1, scaleLimit: {min: 0.8, max: 12},
                    top: 12, bottom: 12, left: 10, right: 10,
                    itemStyle: {areaColor: EMPTY, borderColor: "#acbac7", borderWidth: 0.65},
                    emphasis: {label: {show: false}, itemStyle: {areaColor: "#c1cedb"}},
                    select: {disabled: true}, regions,
                },
                series: [{name: "소국 및 작은 지역", type: "scatter", coordinateSystem: "geo", data: markers,
                    symbolSize: 10, itemStyle: {opacity: 1, borderColor: "#fff", borderWidth: 1.5},
                    emphasis: {scale: 1.4, label: {show: false}}, z: 3}],
            }, {notMerge: true});
            return result;
        }
        const onClick = params => {
            const record = rendered.get(params.name);
            if (record && typeof options.onSelect === "function") options.onSelect(record);
        };
        chart.on("click", onClick);
        const initial = setRows(rows);
        if (typeof ResizeObserver !== "undefined") {
            resizeObserver = new ResizeObserver(() => chart.resize());
            resizeObserver.observe(container);
        }
        return {chart, catalogue, ...initial, setRows, dispose() {
            resizeObserver?.disconnect();
            chart.off("click", onClick);
            chart.dispose();
        }};
    }
    global.TravelWorldMap = Object.freeze({create, resolve, COLORS, LABELS});
})(window);

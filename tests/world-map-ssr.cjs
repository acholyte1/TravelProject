// Exercise real ECharts rendering without a browser or remote network.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const echarts = require(path.join(root, 'static/vendor/echarts-5.6.0/echarts.min.js'));
const originalInit = echarts.init;
const win = {echarts: {...echarts, init: () => originalInit(null, null, {renderer:'svg', ssr:true, width:900, height:500})}};
const sandbox = {window:win, fetch:async url => ({ok:true, json: async () => JSON.parse(fs.readFileSync(path.join(root,url),'utf8'))}), console};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(root,'static/js/world-map.js'),'utf8'), sandbox);
(async () => {
    const rows = [
        {id:1,map_code:'KOR',name:'대한민국',status:'LIFE',count:1},
        {id:2,map_code:'HKG',name:'홍콩',status:'TRIP',count:3},
        {id:3,map_code:'MAC',name:'마카오',status:'WORK',count:1},
        {id:4,map_code:'VAT',name:'바티칸',status:'PICK',count:0},
        {id:5,map_code:'TWN',name:'대만',status:'TRIP',count:2},
        {id:6,map_code:null,name:'영국',status:'PICK',count:0},
        {id:7,map_code:'ZZZ',name:'일본',status:'TRIP',count:1},
        {id:8,map_code:'USA',name:'중복 입력 1',status:'TRIP',count:1},
        {id:9,map_code:'USA',name:'중복 입력 2',status:'WORK',count:1},
    ];
    let selected;
    const map = await win.TravelWorldMap.create({},rows,{assetBase:'static/maps',onSelect:r=>selected=r.id});
    assert.equal(echarts.version,'5.6.0');
    assert.equal(map.catalogue.size,242);
    assert.equal(map.records.size,5);
    assert.equal(map.unplotted.length,4);
    assert(!map.records.has('GBR')); // Never match by the label.
    assert(!map.records.has('JPN'));
    assert(!map.records.has('USA')); // Avoid ambiguous mapping.
    const opt = map.chart.getOption();
    const polygonColors = new Map(opt.geo[0].regions.filter(x=>x.itemStyle).map(x=>[x.name,x.itemStyle.areaColor]));
    const markerColors = new Map(opt.series[0].data.map(x=>[x.name,x.itemStyle.color]));
    const offsets = new Map(opt.series[0].data.map(x=>[x.name,x.symbolOffset]));
    assert(Math.abs(offsets.get('HKG')[1] - offsets.get('MAC')[1]) > opt.series[0].symbolSize);
    for(const code of ['HKG','MAC','VAT']) assert.equal(polygonColors.get(code),markerColors.get(code));
    const svg = map.chart.renderToSVGString();
    assert(svg.includes('<svg') && svg.includes('#19865c') && svg.includes('#805ad5'));
    assert(svg.length>50000);
    map.chart.trigger('click',{name:'HKG'});
    assert.equal(selected,2);
    map.chart.trigger('click',{name:'MAC'});
    assert.equal(selected,3);
    map.setRows(rows.filter(x=>x.status==='PICK'));
    assert.equal(map.chart.getOption().geo[0].regions.filter(x=>x.itemStyle).length,1);
    map.dispose();
    console.log('242 keys; real ECharts SVG render OK');
})().catch(error=>{ console.error(error); process.exitCode=1; });

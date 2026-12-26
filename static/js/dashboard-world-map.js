(function () {
    let instance, generation=0;
    window.destroyDashboardMap = function () { generation++; instance?.dispose(); instance=null; };
    window.mountDashboardMap = async function () {
        window.destroyDashboardMap();
        const token=generation;
        const container=document.getElementById('dashboard-world-map');
        if (!container || !window.TravelWorldMap) return;
        const rows=JSON.parse(container.dataset.rows);
        const onSelect = row => document.querySelector(`[data-map-country-id="${row.id}"]`)?.click();
        try {
            const map=await TravelWorldMap.create(container,rows,{onSelect});
            if (token!==generation || !container.isConnected) { map.dispose(); return; }
            instance=map;
            const message=document.getElementById('dashboard-map-unplotted');
            if(message) message.textContent=`지도 미표시 ${map.unplotted.length}개 · 목록에서 선택 가능`;
        } catch (err) {
            if(token!==generation || !container.isConnected) return;
            container.textContent='지도를 불러오지 못했습니다. 아래 목록은 계속 이용할 수 있습니다.';
        }
    };
})();

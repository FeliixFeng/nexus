/* feed.js — 已读标记（localStorage，不依赖登录） */
(function () {
    var KEY = 'nexus_read_v1';
    var MAX = 400;

    function load() {
        try {
            return JSON.parse(localStorage.getItem(KEY) || '{}') || {};
        } catch (e) {
            return {};
        }
    }

    function save(map) {
        try {
            localStorage.setItem(KEY, JSON.stringify(map));
        } catch (e) {}
    }

    function prune(map) {
        var keys = Object.keys(map);
        if (keys.length <= MAX) return map;
        keys.sort(function (a, b) { return map[a] - map[b]; });
        keys.slice(0, keys.length - MAX).forEach(function (k) { delete map[k]; });
        return map;
    }

    var map = load();

    // 列表：已读条目弱化
    var items = document.querySelectorAll('.fd-item[data-id]');
    for (var i = 0; i < items.length; i++) {
        if (map[items[i].getAttribute('data-id')]) {
            items[i].classList.add('is-read');
        }
    }

    // 阅读页：记一条已读
    var reader = document.getElementById('fd-reader');
    var id = reader && reader.getAttribute('data-id');
    if (id) {
        map[id] = Date.now();
        save(prune(map));
    }
})();

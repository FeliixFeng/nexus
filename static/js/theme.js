/* Nexus theme.js — 全站深浅色切换（纸面 / 夜间），状态存 localStorage */
(function () {
    'use strict';

    var KEY = 'nexus_reading_theme';
    var root = document.documentElement;

    function current() {
        return root.getAttribute('data-reading-theme') === 'dark' ? 'dark' : 'paper';
    }

    function sync() {
        var dark = current() === 'dark';
        document.querySelectorAll('[data-theme-toggle]').forEach(function (btn) {
            btn.setAttribute('aria-pressed', dark ? 'true' : 'false');
            btn.setAttribute('aria-label', dark ? '切换到纸面（浅色）' : '切换到夜间（深色）');
            btn.setAttribute('title', btn.getAttribute('aria-label'));
            var label = btn.querySelector('.theme-label');
            if (label) label.textContent = dark ? '日间' : '夜间';
        });
        var meta = document.getElementById('theme-color-meta');
        if (meta) meta.setAttribute('content', dark ? '#0a0a0f' : '#f4f1e9');
    }

    function apply(theme, persist) {
        var value = theme === 'dark' ? 'dark' : 'paper';
        root.setAttribute('data-reading-theme', value);
        if (persist) {
            try {
                localStorage.setItem(KEY, value);
            } catch (e) {}
        }
        sync();
    }

    document.querySelectorAll('[data-theme-toggle]').forEach(function (btn) {
        btn.addEventListener('click', function () {
            apply(current() === 'dark' ? 'paper' : 'dark', true);
        });
    });

    /* 另一个标签页切换后同步 */
    window.addEventListener('storage', function (event) {
        if (event.key === KEY && (event.newValue === 'paper' || event.newValue === 'dark')) {
            apply(event.newValue, false);
        }
    });

    sync();
})();

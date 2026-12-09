/* Nexus reading.js — 阅读页渐进增强：主题、目录、导读卡片、徽标、表格卡片化、来源脚注 */
(function () {
    'use strict';

    var body = document.getElementById('rd-body');
    if (!body) return;

    var article = document.querySelector('.rd-article');
    var THEME_KEY = 'nexus_reading_theme';

    /* ---------------- 主题切换 ---------------- */
    function currentTheme() {
        return document.documentElement.getAttribute('data-reading-theme') === 'dark' ? 'dark' : 'paper';
    }

    function syncThemeButton() {
        var btn = document.getElementById('rd-theme-toggle');
        if (!btn) return;
        var dark = currentTheme() === 'dark';
        btn.textContent = dark ? '纸面' : '夜间';
        btn.setAttribute('aria-pressed', dark ? 'true' : 'false');
        btn.title = dark ? '切换到纸面' : '切换到夜间';
    }

    var themeBtn = document.getElementById('rd-theme-toggle');
    if (themeBtn) {
        themeBtn.addEventListener('click', function () {
            var next = currentTheme() === 'dark' ? 'paper' : 'dark';
            document.documentElement.setAttribute('data-reading-theme', next);
            try {
                localStorage.setItem(THEME_KEY, next);
            } catch (e) {}
            syncThemeButton();
        });
    }
    syncThemeButton();

    /* ---------------- 工具 ---------------- */
    function textOf(node) {
        return (node && node.textContent ? node.textContent : '').replace(/\s+/g, ' ').trim();
    }

    function isEl(node, tag) {
        return node && node.nodeType === 1 && node.nodeName === tag;
    }

    function collectSections() {
        var sections = [];
        var current = null;
        Array.prototype.forEach.call(body.children, function (node) {
            if (isEl(node, 'H2')) {
                current = { heading: node, nodes: [] };
                sections.push(current);
            } else if (current) {
                current.nodes.push(node);
            }
        });
        return sections;
    }

    /* ---------------- 头部元信息收进 details ---------------- */
    function moveMetaToDetails() {
        var slot = document.getElementById('rd-meta-slot');
        if (!slot) return;

        var picked = [];
        var preamble = [];
        for (var n = body.firstElementChild; n; n = n.nextElementSibling) {
            if (isEl(n, 'H2')) break;
            preamble.push(n);
        }

        preamble.forEach(function (node) {
            var text = textOf(node);
            var isPeriod = isEl(node, 'P') && /^第\s*\d+\s*期/.test(text);
            var isWindow = isEl(node, 'P') && /^(信息观察窗口|观察窗口)/.test(text);
            var isPurpose = isEl(node, 'BLOCKQUOTE') && /^(本简讯的目的|本简报的目的)/.test(text);
            var isLegend = isEl(node, 'P') && /^相关性标注/.test(text);
            var isRule = isEl(node, 'HR');
            if (isPeriod || isWindow || isPurpose || isLegend) picked.push(node);
            else if (isRule) node.remove();
        });

        if (!picked.length) return;

        var details = document.createElement('details');
        details.className = 'rd-meta-box';
        var summary = document.createElement('summary');
        summary.textContent = '本期说明与观察窗口';
        var box = document.createElement('div');
        box.className = 'rd-meta-body';
        var keep = picked.slice(0, 3);
        keep.forEach(function (node) {
            box.appendChild(node);
        });
        picked.slice(3).forEach(function (node) {
            box.appendChild(node);
        });
        details.appendChild(summary);
        details.appendChild(box);
        slot.appendChild(details);
    }

    /* ---------------- 去掉手写目录（改由侧栏目录替代） ---------------- */
    function dropManualToc(sections) {
        sections.forEach(function (sec) {
            if (textOf(sec.heading).replace(/\s/g, '') !== '目录') return;
            sec.heading.remove();
            sec.nodes.forEach(function (node) {
                node.remove();
            });
            sec.removed = true;
        });
    }

    /* ---------------- 今日导读 → 卡片 ---------------- */
    var NUMBER_RE = /([+\-]?\d+(?:[.,]\d+)?\s*(?:万亿美元|亿美元|万元|亿元|万卡|万颗|个百分点|万|亿|%|倍|颗|卡|bp|MW|GW|美元|元))/g;

    function extractNumbers(text) {
        var out = [];
        var seen = {};
        var m;
        NUMBER_RE.lastIndex = 0;
        while ((m = NUMBER_RE.exec(text))) {
            var value = m[1].replace(/\s+/g, ' ').trim();
            if (value.length > 14 || seen[value]) continue;
            seen[value] = true;
            out.push(value);
            if (out.length >= 3) break;
        }
        return out;
    }

    function buildDigest(sections) {
        var target = sections.filter(function (sec) {
            return !sec.removed && textOf(sec.heading).indexOf('今日导读') >= 0;
        })[0];
        if (!target) return;

        var numbered = target.nodes.filter(function (node) {
            if (!isEl(node, 'P')) return false;
            var strong = node.firstElementChild;
            return isEl(strong, 'STRONG') && /^\d+\s*[.．、]/.test(textOf(strong));
        });
        if (!numbered.length) return;

        // 头部导读与正文首段重复时，隐藏正文那段，避免同一句话出现两次
        var lead = document.querySelector('.rd-lead');
        if (lead) {
            var leadText = textOf(lead);
            var prevIndex = target.nodes.indexOf(numbered[0]) - 1;
            var prev = prevIndex >= 0 ? target.nodes[prevIndex] : null;
            if (prev && isEl(prev, 'P')) {
                var prevText = textOf(prev);
                if (prevText && leadText.indexOf(prevText) === 0) prev.remove();
            }
        }

        var wrap = document.createElement('div');
        wrap.className = 'rd-digest-cards';
        numbered[0].parentNode.insertBefore(wrap, numbered[0]);

        numbered.forEach(function (node) {
            var strong = node.firstElementChild;
            var head = textOf(strong);
            var m = head.match(/^(\d+)\s*[.．、]\s*(.+)$/);
            var idx = m ? parseInt(m[1], 10) : 0;
            var title = m ? m[2] : head;

            var rest = '';
            var seenStrong = false;
            Array.prototype.forEach.call(node.childNodes, function (child) {
                if (child === strong) {
                    seenStrong = true;
                    return;
                }
                if (seenStrong) rest += child.textContent;
            });
            rest = rest.replace(/\s+/g, ' ').trim();

            var card = document.createElement('div');
            card.className = 'rd-card';

            var headRow = document.createElement('div');
            headRow.className = 'rd-card-head';
            var num = document.createElement('span');
            num.className = 'rd-card-num';
            num.textContent = ('0' + idx).slice(-2);
            var titleEl = document.createElement('span');
            titleEl.className = 'rd-card-title';
            titleEl.textContent = title;
            headRow.appendChild(num);
            headRow.appendChild(titleEl);
            card.appendChild(headRow);

            if (rest) {
                var p = document.createElement('p');
                p.className = 'rd-card-text';
                p.textContent = rest;
                card.appendChild(p);
            }

            var nums = extractNumbers(rest + ' ' + title);
            if (nums.length) {
                var chips = document.createElement('div');
                chips.className = 'rd-nums';
                nums.forEach(function (value) {
                    var chip = document.createElement('span');
                    chip.className = 'rd-num';
                    chip.textContent = value;
                    chips.appendChild(chip);
                });
                card.appendChild(chips);
            }

            wrap.appendChild(card);
            node.remove();
        });
    }

    /* ---------------- 值得看 / 可以了解 / 不用管 徽标 ---------------- */
    var BADGE_KIND = { '值得看': 'must', '可以了解': 'maybe', '不用管': 'skip' };

    function wrapBadges() {
        var walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT, null);
        var nodes = [];
        while (walker.nextNode()) {
            var node = walker.currentNode;
            if (!node.nodeValue || !/值得看|可以了解|不用管/.test(node.nodeValue)) continue;
            var parent = node.parentNode;
            if (!parent) continue;
            if (/^(A|PRE|CODE|SCRIPT|STYLE|SUMMARY)$/.test(parent.nodeName)) continue;
            if (parent.closest && parent.closest('.rd-badge')) continue;
            nodes.push(node);
        }

        nodes.forEach(function (node) {
            var value = node.nodeValue;
            var frag = document.createDocumentFragment();
            var re = /(值得看|可以了解|不用管)/g;
            var last = 0;
            var m;
            while ((m = re.exec(value))) {
                if (m.index > last) frag.appendChild(document.createTextNode(value.slice(last, m.index)));
                var span = document.createElement('span');
                span.className = 'rd-badge rd-badge-' + BADGE_KIND[m[1]];
                span.textContent = m[1];
                frag.appendChild(span);
                last = m.index + m[1].length;
            }
            if (last < value.length) frag.appendChild(document.createTextNode(value.slice(last)));
            node.parentNode.replaceChild(frag, node);
        });
    }

    /* ---------------- 本期判断 / 最终判断 → 引用块 ---------------- */
    function markVerdicts() {
        Array.prototype.forEach.call(body.querySelectorAll('p'), function (p) {
            var strong = p.firstElementChild;
            if (!isEl(strong, 'STRONG')) return;
            if (/^(本期判断|本期最终判断|最终判断)/.test(textOf(strong))) {
                p.classList.add('rd-verdict');
            }
        });
    }

    /* ---------------- 表格：补 data-label 供手机卡片化 ---------------- */
    function labelTables() {
        Array.prototype.forEach.call(body.querySelectorAll('table'), function (table) {
            var heads = Array.prototype.map.call(table.querySelectorAll('thead th'), function (th) {
                return textOf(th);
            });
            if (!heads.length) return;
            Array.prototype.forEach.call(table.querySelectorAll('tbody tr'), function (tr) {
                Array.prototype.forEach.call(tr.children, function (cell, i) {
                    if (heads[i]) cell.setAttribute('data-label', heads[i]);
                });
            });
        });
    }

    /* ---------------- 附录来源 → 脚注 ---------------- */
    function enhanceSources(sections) {
        var target = sections.filter(function (sec) {
            return !sec.removed && textOf(sec.heading).indexOf('附录') >= 0;
        })[0];
        if (!target) return;

        target.nodes.forEach(function (node) {
            if (!isEl(node, 'UL')) return;
            node.classList.add('rd-sources');
            Array.prototype.forEach.call(node.children, function (li) {
                var text = textOf(li);
                var parts = text.split(/[，,]/);
                var url = parts[parts.length - 1].trim();
                if (!/^https?:\/\//.test(url)) return;

                var idx = parts.length - 1;
                var dateText = '';
                if (idx - 1 >= 0 && /^\s*\d{4}[-/]\d{1,2}(?:[-/]\d{1,2})?\s*(前后)?\s*$/.test(parts[idx - 1])) {
                    dateText = parts[idx - 1].trim();
                    idx -= 1;
                }

                var head = parts.slice(0, idx).join('，').trim();
                var event = '';
                var name = head;
                var colon = head.lastIndexOf('：');
                if (colon >= 0) {
                    event = head.slice(0, colon + 1);
                    name = head.slice(colon + 1).trim();
                }
                if (!name) {
                    try {
                        name = new URL(url).hostname.replace(/^www\./, '');
                    } catch (e) {
                        name = url;
                    }
                }

                li.textContent = '';
                if (event) li.appendChild(document.createTextNode(event + ' '));
                var a = document.createElement('a');
                a.href = url;
                a.target = '_blank';
                a.rel = 'noopener noreferrer';
                a.textContent = name;
                li.appendChild(a);
                if (dateText) {
                    var d = document.createElement('span');
                    d.className = 'rd-src-date';
                    d.textContent = dateText;
                    li.appendChild(d);
                }
            });
        });
    }

    /* ---------------- 侧栏 / 顶部目录 + 高亮 ---------------- */
    var linksById = {};
    var headingNodes = [];

    function shortTitle(title) {
        return title
            .replace(/^第([一二三四五六七八九十]+)部分\s*/, '$1 · ')
            .replace(/^附录\s*/, '附录 · ')
            .replace(/^今日导读\s*/, '今日导读');
    }

    function buildToc(sections) {
        var toc = document.getElementById('rd-toc');
        if (!toc) return;
        toc.textContent = '';

        sections.forEach(function (sec, i) {
            if (sec.removed) return;
            var heading = sec.heading;
            var title = textOf(heading);
            if (!title) return;
            if (!heading.id) heading.id = 'rd-sec-' + (i + 1);
            headingNodes.push(heading);

            var a = document.createElement('a');
            a.href = '#' + heading.id;
            a.textContent = shortTitle(title);
            a.addEventListener('click', function (e) {
                e.preventDefault();
                heading.scrollIntoView({ behavior: 'smooth', block: 'start' });
                history.replaceState(null, '', '#' + heading.id);
                setActive(heading.id);
            });
            toc.appendChild(a);
            linksById[heading.id] = a;
        });

        if (!headingNodes.length) {
            var rail = document.querySelector('.rd-rail');
            if (rail) rail.style.display = 'none';
        }
    }

    var activeId = '';

    function setActive(id) {
        if (!id || id === activeId) return;
        activeId = id;
        Object.keys(linksById).forEach(function (key) {
            linksById[key].classList.toggle('is-active', key === id);
        });
        var active = linksById[id];
        if (active && active.parentNode && active.parentNode.parentNode) {
            active.parentNode.parentNode.scrollLeft = 0;
            var rail = active.parentNode;
            if (rail.scrollWidth > rail.clientWidth) {
                var target = active.offsetLeft - rail.clientWidth / 2 + active.offsetWidth / 2;
                rail.scrollTo({ left: Math.max(0, target), behavior: 'smooth' });
            }
        }
    }

    /* ---------------- 长章节折叠 ---------------- */
    function addFolds(sections) {
        sections.forEach(function (sec) {
            if (sec.removed || !sec.nodes.length) return;
            var length = sec.nodes.reduce(function (sum, node) {
                return sum + textOf(node).length;
            }, 0);
            var title = textOf(sec.heading);
            var appendix = title.indexOf('附录') >= 0;
            if (length < 1200 && !appendix) return;

            var fold = document.createElement('div');
            fold.className = 'rd-fold';
            sec.nodes[0].parentNode.insertBefore(fold, sec.nodes[0]);
            sec.nodes.forEach(function (node) {
                fold.appendChild(node);
            });

            if (appendix) fold.classList.add('is-collapsed');

            var btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'rd-fold-btn';

            function label() {
                btn.textContent = fold.classList.contains('is-collapsed')
                    ? '展开本章（约 ' + length + ' 字）'
                    : '收起本章';
            }

            label();
            btn.addEventListener('click', function () {
                fold.classList.toggle('is-collapsed');
                label();
            });
            fold.parentNode.insertBefore(btn, fold.nextSibling);
        });
    }

    /* ---------------- 滚动：进度 + 当前章节 ---------------- */
    function onScroll() {
        var doc = document.documentElement;
        var max = doc.scrollHeight - doc.clientHeight;
        var pct = max > 0 ? Math.min(100, Math.max(0, (window.scrollY / max) * 100)) : 0;
        var bar = document.getElementById('rd-progress-bar');
        if (bar) bar.style.width = pct.toFixed(1) + '%';

        var current = '';
        headingNodes.forEach(function (h) {
            if (h.getBoundingClientRect().top <= 140) current = h.id;
        });
        if (!current && headingNodes.length) current = headingNodes[0].id;
        setActive(current);
    }

    var ticking = false;
    window.addEventListener('scroll', function () {
        if (ticking) return;
        ticking = true;
        window.requestAnimationFrame(function () {
            onScroll();
            ticking = false;
        });
    }, { passive: true });
    window.addEventListener('resize', onScroll, { passive: true });

    /* ---------------- 执行 ---------------- */
    var sections = collectSections();
    moveMetaToDetails();
    dropManualToc(sections);
    buildDigest(sections);
    wrapBadges();
    markVerdicts();
    labelTables();
    enhanceSources(sections);
    buildToc(sections);
    addFolds(sections);
    onScroll();
})();

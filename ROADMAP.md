# Nexus 路线图（活文档）

> **这份文件是当前计划的唯一入口。** 接手前先读这里，再读 `AGENTS.md` 和 `specs/`。
> 计划随时可改：直接改本文，并在文末「变更记录」加一行；不要只改代码不改计划。
> 最后更新：2026-12-14 · 维护：用户 / CodeBuddy  
> 状态：**功能冻结（2026-12-14 用户确认）**——只做文档与 bug 修复；新需求另起计划，替换本文件即可。

## 定位

AI 往里发，人打开看。**不是日报专用站**：简讯只是最常打开的一类内容，站内还有页面、小工具、链接，以及以后的数据面板与个人工具。

判断一个改动该不该做：**能不能让"打开这个站"更有用、更快、更少维护？** 不能就不做。

## 当前方向：B · 工具 / 仪表盘感

紧凑、数据化、深色为默认；强调"今天有什么、能操作什么"，不追求杂志式大留白。

设计准则：

- 密度优先：一屏内给出今日内容 + 常用入口，不靠留白撑气质
- 数据可见：数字用等宽字体 + 小卡片；状态用点和徽标，不用段落说明
- 动效克制：进场/切换 ≤ 200ms，只做有信息含义的动效，必须尊重 `nexus_reduced_motion`
- 深色默认，纸面可选；两套主题共用一套 token
- 不做：装饰性 3D、大面积渐变、视差滚动

> 若以后换成 A 杂志感：只替换本节「设计准则」，P0–P3 阶段不变。

## 阶段

### P0 · 结构（进行中）

- [x] 删除 `rss/` 残留目录
- [x] 删除 `monitor_views.py` / `monitor.html`（保留 `monitor/monitor_agent.py` 脚本）
- [x] `screenshots-redesign/` 移出仓库 + `.gitignore`
- [x] `PLAN.md` / `nexus.service` / `start_nexus.sh` / 旧 `Dockerfile` 归档到 `docs/legacy/`
- [x] tokens 抽成 `tokens.css`（base.css 里的 :root 已迁出）
- [ ] components 层拆分（base.css 卡片/列表混排，颜色规则与 theme.css 仍有重复）
- [x] Tailwind 本地构建（`static/css/tw.css` 23.5KB，移除 CDN 与内联配置）
- [x] 资源版本号自动生成（`settings.ASSET_VERSION` = static 文件 mtime）
- [ ] Playwright 截图回归（390/834/1280 × 深色/纸面）进 CI
- [x] `AGENTS.md` 部署拓扑对齐（生产在 ali1 `/data/app/nexus`，push 即部署）

### P1 · 视觉（下一步）

- [x] 首页改「仪表盘」：日期/统计/搜索 + 今日大卡（封面/导读/时长）+ 最近发布 + 链接两栏
- [x] 列表加封面缩略图（Post.cover 取正文首图，简讯/发布列表左侧显示）
- [ ] 数据卡组件（数字 + 单位 + 变化），供导读与统计复用
- [x] 阅读页头部压缩（标题/导读/元信息收紧，正文首屏更早出现）
- [x] 字号/行高阶梯进 tokens（--text-2xs … --text-3xl，--leading-*）

### P2 · 动效

- [x] 页面切换用 View Transitions（CSS `@view-transition`，不支持则不动画）
- [x] 列表 stagger（`.nx-stagger`）；卡片 hover 已有；图片用底色占位
- [x] 骨架屏组件 `.nx-skeleton`（备好，暂未使用）

### P3 · 功能

- [x] 分页（简讯 10/页、全部发布 12/页）
- [x] `/feed.xml`（RSS 2.0，最近 20 条）
- [x] 搜索高亮 + 片段（中文无分词，FTS5 收益低，暂不做 FTS5）
- [x] 草稿（status=draft，需 key 预览）与软删除（deleted=1，可从 feed/列表/详情移除）
- [ ] `/ops/` 面板（暂缓：现有备份日志 + IngestLog 数据够用）
- [x] 孤儿图片清理命令（manage.py clean_media，默认 dry-run，--delete 才删）
- [x] ali1 每日数据库备份（03:15，保留 14 份）

## 不做 / 待定

- `blog` / `research` 休眠 app：保留但不再投入
- 评论、站内编辑器、SPA 重写：不做
- 设备状态卡：待定（需要探活脚本 + 隐私边界）

## 变更记录

- 2026-12-14 建立；确定方向 B；P0 开工（删 rss/monitor 死代码，归档旧文件与旧截图）
- 2026-12-14 P0 第二批：Tailwind 本地构建、资源版本自动化、tokens 分层
- 2026-12-14 P1 第一批：首页仪表盘 + 列表缩略图（P1 剩余：数据卡组件、阅读页顶栏压缩、字号阶梯）
- 2026-12-14 备份上线（ali1 cron 03:15）+ 组件层（view transitions/stagger/skeleton/pager）+ 分页 + RSS
- 2026-12-14 草稿/软删、搜索高亮、按月筛选、孤儿图片清理、阅读页压缩、字号阶梯；首页回归纯文字 + 名字
- 2026-12-14 **功能冻结**；文档对齐现状（README/AGENTS/spec）

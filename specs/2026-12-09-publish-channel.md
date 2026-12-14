# AI 发布通道 + 「今天」首页（权威规格）

日期：2026-12-09
状态：✅ 已批准（用户 2026-12-09 拍板），实现中
依据：`nexus-requirements-2026-12-09.md`、`nexus-project-review-2026-12-09.md`、`nexus-development-plan-2026-12-09.md` + 用户当日拍板
取代：RSS 日报线（2026-09 至 2026-11 的三份 RSS 规格，已于 2026-12-09 清理时删除，内容见 git 历史）

## 1. 定位

Nexus 从「手动维护的聚合门户」变成 **AI 往上发布、人只负责看的个人站**。

- 公开读：全站阅读免登录。
- 受控写：所有写入接口校验 `X-Nexus-Key`（或已验证的 PIN session），不新造账号体系。
- 维护成本全部转给 AI：不能由 AI/定时脚本自动喂数据、又要人定期手改的功能，不做。

## 2. 信息架构

一级导航三项：**首页 · 简讯 · 链接**（桌面顶栏 + 移动底栏同序）。

| 页面 | 路由 | 模板 |
|------|------|------|
| 首页仪表盘 | `/` | `nexus_core/home.html` |
| 简讯列表 | `/briefings/` | `pages/briefing_list.html` |
| 全部发布 | `/pages/` | `pages/page_list.html` |
| 搜索 | `/search/?q=` | `pages/search.html` |
| 阅读页 | `/p/<slug>/` | `pages/detail.html`（artifact 用 `pages/artifact.html`） |
| 链接 | `/links/` | `links/list.html` |
| 发布接口 | `POST /api/publish/` | `pages/api_views.publish` |
| 媒体文件 | `/media/<path>` | `pages.views.media_file` |

全部发布列表从首页「最新发布」和简讯页进入，不占一级导航。

### 本次删除

| 删除项 | 说明 |
|--------|------|
| RSS 日报整条线 | `rss` app、`/rss/*` 路由、`templates/rss/`、`static/css/rss.css`、`static/css/feed.css`、`static/js/feed.js`、导航入口、ivory 06:00 拉取 cron（部署时移除，本次不动线上）；数据不保留 |
| `NowItem` / `Activity` | 模型与数据一并删除（首页不再有手动维护的进行中/里程碑） |
| `/status/`、`/other/`、`/now/` | 页面、模板、路由删除，不放页脚 |
| `now_*` / `activity_*` 写入接口 | 随模型删除 |
| `settings` 中 `RSS_*` / `LLM_*` | 随 rss app 删除；`blog` / `research` 保持休眠不动 |

保留：`links`（数据与页面）、PIN 兜底、`monitor` 脚本、`icon` 代理。

## 3. 数据模型（新建 `pages` app，不复用 `blog.Post`）

```text
pages.Tag
  name        唯一，≤50

pages.Post
  slug          URL 唯一标识（briefing 固定为 briefing-YYYY-MM-DD）
  kind          briefing 简讯 / page 页面 / artifact 小工具 / file 文件
  title         标题
  summary       一句话导读（列表卡片用）
  body_md       Markdown 正文（briefing / page）
  body_html     单文件 HTML（artifact）
  attachment    附件（FileField → media/pages/YYYY/MM/）
  tags          M2M → pages.Tag
  source        xiaoyue 小月 / xiaoyu 小雨 / manual 手动
  pinned        是否置顶
  date          简讯日期（briefing 必填，其余为空）
  published_at  首次发布时间（列表排序用）
  created_at / updated_at
```

正文（Markdown / HTML）存数据库；PDF、图片等附件存 `media/`。

## 4. 发布接口

```text
POST /api/publish/
Header: X-Nexus-Key: <key>          # 或已验证的 PIN session
Body: multipart/form-data 或 JSON

  kind        briefing | page | artifact | file        （必填）
  title       标题                                （必填）
  date        YYYY-MM-DD                          （briefing 必填）
  slug        URL 标识                              （page / artifact / file 必填）
  summary     导读
  body_md     Markdown 正文
  body_html   单文件 HTML
  tags        逗号分隔或 JSON 数组
  source      xiaoyue | xiaoyu | manual（默认 manual）
  pinned      true/false
  attachment  附件文件
  body_file   正文文件（.md/.txt → body_md；.html → body_html）
  status      published（默认）| draft；draft 只有带 key 才能预览，列表/feed 不出现
  deleted     1 表示软删除：立即从列表、详情、feed 移除（可用同 slug 重新发布恢复）
  images      正文图片，可重复传多个（兼容字段名 image，等价合并）
              仅 png/jpg/jpeg/webp/gif，单文件 ≤ 20MB，最多 10 张

返回 200: {"ok": true, "slug": "...", "url": "/p/<slug>/", "created": true|false,
          "replaced": true|false, "render_ok": true,
          "warnings": ["正文引用了未上传的图片：missing.jpg"],
          "images": [{"name": "chip.jpg", "url": "/media/pages/2026/12/<slug>/chip.jpg"}],
          "request_id": "3f2a9c1b7d4e"}
```

规则：

- **覆盖语义**：briefing 按 `date` upsert（slug 由日期派生）；其余按 `slug` upsert。重复发布覆盖更新，不产生重复卡片；`created_at` 保留，`updated_at` 刷新。
- **校验**：kind 白名单；title 非空；slug 必须是合法 slug；kind 与正文形态匹配（briefing/page 要 `body_md`，artifact 要 `body_html`，file 要 `attachment`）。
- **上传限制**：单文件 ≤ 20MB；扩展名白名单 `pdf png jpg webp gif svg html md txt json`。正文图片 `images` 另有约束：只允许 `png jpg jpeg webp gif`、最多 10 张；超限 400、超 20MB 413，且**先全部校验再落盘**，被拒时不建记录、不写文件。
- **图片存储与替换**：图片存到 `pages/YYYY/MM/<slug>/<basename>`（basename 取原文件名并清洗为安全字符）；同 slug 同文件名重复发布会先删除旧文件再保存，URL 稳定、不产生 `_1` 后缀。保存后把正文里指向这些图片的引用替换为 `/media/<保存路径>`：
  - `{{image:chip.jpg}}` 占位符；
  - Markdown 图片语法 `![...](chip.jpg)` 的 URL 部分（按 basename 匹配）；
  - 带目录的相对路径（`images/chip.jpg`、`images-2026-12-10/chip.jpg`、`./chip.jpg`）全局替换。
  未匹配的引用保持原样；正文里普通提及文件名（非图片语法/非带目录路径）不替换。
- **鉴权**：只认 `X-Nexus-Key`（常量时间比较）；`GET /api/publish/` 契约同样要求 key；网页 PIN 只用于解锁编辑 UI，不能发布。
- **标签**：`kind=briefing` 时服务端规范化——去掉「简讯」，自动补「全球趋势」「每日简讯」。
- **正文 H1**：可带可不带；首个 H1 与标题相同/近似时渲染前剥掉，不改数据库原文。
- **展示日期**：`display_date` = briefing 的 `date`，其余取 `published_at` 的日期；首页最近发布与 `/pages/` 按它排序展示，RSS 仍用 `published_at`。
- **鉴权失败**返回 403；校验失败 400；超限 413。
- key 只存在 AI 侧配置，不进 git、不进公开页面。
### 4.1 契约自描述（GET 同路径）

`GET /api/publish/` 返回契约 JSON（`version` / `required` / `optional` / `limits` / `image_types` / `image_ref_styles` / `markdown_contract` / `example_curl`），调用方不需要额外文档即可接入。字段不合规时 POST 返回 400，带 `missing` 列表与 `contract: "GET /api/publish/"`，`request_id` 同时写进服务端日志，便于按号排查。

### 4.2 成功判定

- `ok: true`：落库、落文件都成功；
- `render_ok: true`：发布后自检通过（正文能渲染、已上传图片文件都在）；
- `warnings`：不影响发布的问题（未匹配图片、缺 `summary`、briefing 缺「## 今日导读」）；
- `created` / `replaced`：新建还是覆盖同 `date`/`slug` 的旧版本。同一天多次上传只保留最新一份，不留历史版本。

### 4.3 Markdown 最小骨架（UI 依赖，违反只降级不报错）

- 徽标词表固定：`值得看` / `可以了解` / `不用管`；
- 判断段以 `本期判断：` / `本期最终判断：` 开头（可加粗）；
- 导读章节写 `## 今日导读`，三条 `**1. 标题。** 正文`；
- 来源章节写 `## 附录 …`，每行 `- 事件：来源，日期，URL`；
- 图片引用写 `images/a.jpg`、`./a.jpg`、`![](a.jpg)` 或 `{{image:a.jpg}}`；
- 单次请求总量 ≤ 24MB（nginx 上限 25MB），单图 ≤ 20MB、最多 10 张。


## 5. 渲染与安全

- **Markdown**：`markdown` 渲染后用 `bleach` 白名单清洗（AI 生成内容可能带原始 HTML），不允许 `iframe`/`script`。
- **artifact**：不套主站样式，窄标题栏（标题 + 返回）+`<iframe sandbox="allow-scripts" srcdoc="...">` 全屏渲染，与主站同源隔离。
- **媒体文件**：`/media/<path>` 由 `pages.views.media_file` 提供（生产 `DEBUG=False` 也能访问，不再依赖 DEBUG 静态路由）：
  - `pdf/png/jpg/webp/gif` 内联预览；
  - 其余（`svg/html/md/txt/json`）强制 `Content-Disposition: attachment`，避免上传的 SVG/HTML 在主站同源执行脚本；
  - 一律带 `X-Content-Type-Options: nosniff`，路径做越界校验。
- **全站主题（2026-12-09 改版）**：深色为默认、可切纸面（浅色），导航栏（桌面）/顶部栏（手机）右侧的圆形图标按钮（月亮/太阳）切换，状态存 `localStorage: nexus_reading_theme` 并在首屏绘制前应用；全站页面统一跟随（`static/css/theme.css` + `static/js/theme.js`）。
- **阅读排版**：正文 16.5–17px、行高 1.8、桌面正文宽 740px（`static/css/reading.css`）。
- **阅读页渐进增强**（`static/js/reading.js`，不改数据库正文）：头部只留「类型 · 日期 · 来源」一行，观察窗口/目的/相关性标注收进可展开 details；今日导读转三张卡片并从原句提取数字标签；目录转可点击侧栏（手机为顶部横条）+ 阅读进度 + 当前章节高亮；`值得看/可以了解/不用管` 彩色徽标；`本期判断/本期最终判断` 引用块；表格在手机降级为卡片列表；附录来源重排为脚注（显示来源名，不裸露 URL）；长章节可折叠，附录默认折叠。
- **正文图片（多图上传，2026-12-10 起）**：发布时用 `images`（可重复）上传正文图片，接口保存到 `pages/YYYY/MM/<slug>/` 并把正文引用替换为 `/media/...`；支持 `{{image:name}}`、Markdown 图片语法里的裸文件名、以及 `images/xxx.jpg`、`./xxx.jpg` 这类相对路径。外链仍可用绝对 URL（http/https）。未匹配的引用保持原样，阅读页对加载失败的图片降级为文字占位。
- **搜索**：`/search/?q=关键词`，公开可读，匹配标题 / 导读 / `body_md` / `body_html`（`icontains`），不做全文索引。

## 6. 首页（仪表盘）

- 顶部：名字 `FelixFeng` + 大日期 + 统计（简讯数 / 内容数 / 最近更新）+ 搜索框。
- 今日卡：当天简讯（没有则显示最近一期并标注日期）+ 导读 + 阅读时长；**不显示配图**。
- 两栏：最近发布（纯文字行 + 分隔线）| 链接（图标 + 名称）。
- 首页与列表页一律不显示资讯配图；图片只在阅读页正文出现。
- 不再有星空/极光/每日一句等装饰层（`home.js` 已移除）。

## 7. 本轮不做（后续再接）

小月 cron 自动推送（她生成后自行调用，不做定时）、历史简讯回填、设备状态卡、论文页约定、Now/Uses、构建日志、年度回顾、深浅色跟随系统（当前手动切换）。RSS 输出与 Tailwind 本地化已于 2026-12-14 完成。

## 8. 部署注意

- ivory 上的 root cron `docker exec nexus python manage.py pull_and_process --llm`（每天 06:00）必须在部署时移除，否则会调用已删除的 `rss` 命令。
- `rss_*` 残留表由迁移 `pages/0002_drop_rss_tables` 清理（连同 rss 的 `django_migrations` / `django_content_type` / `auth_permission` 记录），**不可回滚**；部署时会在生产库执行同一迁移。
- 媒体路由已由 `/media/<path>` 提供，容器需保留 `./data/media` 挂载。

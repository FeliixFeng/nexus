# AGENTS.md — Nexus 项目指南

> 本文件供 AI 阅读。本项目 AI 全权管理；**只用主工作区** `~/code/project/nexus`，不使用 git worktree。  
> **当前计划见 `ROADMAP.md`（活文档，随时可改）**；本文件只管规则与流程。  
> 当前权威规格见 `specs/2026-12-09-publish-channel.md`（AI 发布通道 + 「今天」首页）。

## 项目简介

Nexus 是 **AI 往上发布、人只负责看的个人站**：简讯、报告页面、小工具由 AI 通过发布接口放上来，他只打开看。  
**不是博客站、不是笔记仓库**；笔记写作以 Obsidian 为准，日记/任务归小雨，站上只做展示和渲染层。  
判断功能该不该留：**能不能由 AI 自动喂数据？** 不能且要人定期手改的，不做。

## 技术栈

- Django 5 + Python 3.11 + **SQLite**
- HTMX + Tailwind CDN + 项目 CSS token
- 生产：Docker @ ivory（飞牛）` :18000`；ali1 仅 nginx + frps + frp 入口
- 包管理：uv（本地）；生产镜像见 `Dockerfile.ivory`

## 机器访问（怎么连）

均配置为 SSH 免密（密钥见本机 `~/.ssh/config`）；**具体硬件/系统配置不写入本文档，需要时上机自查**。

| 别名 | 角色 | 连接方式 | 备注 |
|------|------|----------|------|
| `ali1` | 公网入口（nginx/frps/证书） | `ssh ali1`（root@47.121.181.198） | 域名 `*.felixfeng.online` 终点 |
| `ivory` | 生产应用（Nexus/Docker） | `ssh ivory`（admin@Tailscale `100.116.123.86`） | Mac 需在 Tailscale 网内 |
| `lunar` | 海外抓取端（RSS 相关） | `ssh lunar`（feng@104.208.64.31，密钥 `~/.ssh/lunar.pem`） | 注意别名是 **lunar** 不是 luna |

lunar 上 RSS 服务（**Nexus 侧已于 2026-12-09 删除 RSS 日报线，不再消费 hub；lunar 上的 rss-hub 服务本身保留**）：

- 代码仓库：`https://github.com/FeliixFeng/rss-hub`（**public**；`.env`/`data/` 不入库）
- 路径 `/home/feng/app/rss-hub`（systemd `rss-hub`，端口 **8080**）
- 契约/信源/轮询约定：**以仓库 `README.md` 为准**（含 Poller contract、6 源 + `domain`、全文 ≥500、30 天缓冲）
- 接口：`/health`、`/api/v1/{items,sources,status,refresh,sources/reload}`，统一 `{ok, server_time, ...}` 壳
- 认证：请求头 `X-API-Key`，key 在远端 `/home/feng/app/rss-hub/.env`（`RSS_API_KEY`，不入库）
- 已启用 6 源（量子位/HN/InfoQ/少数派/阮一峰/GitHub Blog）；其余 6 源 `enabled=false` 保留在 `feeds.toml`
- 下游约定（冻结）：每日 1～2 次 `since` 增量、按 `id` 幂等入库、**禁止再抓文章 url**、hub 只留 30 天
- 实际轮询：hub 自轮询 `POLL_INTERVAL=3600s`（约每小时）
- **待清理**：ivory 上 root cron **每天 06:00** `docker exec nexus python manage.py pull_and_process --llm >> /vol1/apps/nexus/data/pull.log 2>&1`（2026-09-30 装）调用已删除的 `rss` 命令，**下次部署时必须移除**（2026-12-09 本轮未动线上）
- 日增量尚未用真实多日数据钉死（存量快照约 67）；以消费者 `since` 返回的 `count` 为准
- 调试：`ssh lunar` 后 `systemctl status rss-hub`；改 `feeds.toml` 后 `POST /api/v1/sources/reload` 或 restart

补充：

- 上机查看配置用常规命令即可（`uname -a`、`free -h`、`docker ps`、`systemctl`、`nginx -T` 等），**不把机器规格抄进仓库文档**
- 遇到其他机器，同样只记录 SSH 别名/用途，规格上机自查
- frp/nginx 中的 token、密码等**禁止**写入任何仓库文档

## 生产拓扑

```text
用户 → https://felixfeng.online (ali1 nginx)
         ↓ proxy_pass http://127.0.0.1:18000
       frp → ivory Docker nexus 容器 :8000（宿主机 18000）
```

| 主机 | 角色 |
|------|------|
| Mac `~/code/project/nexus` | 开发 + 本地测试 SQLite |
| ivory `/vol1/apps/nexus` | 生产代码 + `data/db.sqlite3` + `data/nexus.env` |
| ali1 | 域名/证书/nginx/frps；**不跑 gunicorn nexus** |

- frpc：ivory `nexus-frpc.service`，代理 `ivory-nexus` 18000→18000
- 旧 ali1 服务已 stop+disable；数据在 `/data/app/nexus/` 备份

## 信息架构（2026-12-09 起）

一级导航仅：**首页 · 简讯 · 链接**（桌面顶栏 + 移动底栏同序）

| 页面 | 路由 | 模板 |
|------|------|------|
| 首页「今天」 | `/` | `nexus_core/home.html` |
| 简讯列表 | `/briefings/` | `pages/briefing_list.html` |
| 全部发布 | `/pages/` | `pages/page_list.html` |
| 搜索 | `/search/?q=` | `pages/search.html` |
| 阅读页 | `/p/<slug>/` | `pages/detail.html`（artifact 用 `pages/artifact.html`） |
| 链接 | `/links/` | `links/list.html` |
| 发布接口 | `POST /api/publish/` | `pages/api_views.publish` |
| 媒体文件 | `/media/<path>` | `pages.views.media_file` |

- 全部发布列表从首页「最新发布」和简讯页进入，不占一级导航。
- 简讯只有小月推的深度简讯一种；RSS 快资讯日报已于 2026-12-09 整条删除（app、路由、模板、导航、cron、数据）。
- 首页不再有手动维护的进行中/里程碑：`NowItem`/`Activity` 模型与数据已删，`/status/`、`/other/`、`/now/` 页面已删。
- **产品面不暴露：** 笔记/阅读（blog）、科研（research）、监控（monitor）。相关 app 休眠。

## 项目结构

```text
nexus/
├── specs/                     # 需求/设计（权威规格）
├── config/                    # settings / urls
├── nexus_core/                # 壳 + 首页「今天」+ PIN + 图标代理
├── pages/                     # AI 发布：Post/Tag、发布接口、简讯/发布/阅读页、媒体服务
├── links/                     # 入口链接
├── blog/                      # 休眠，不进导航
├── research/                  # 休眠
├── monitor/                   # agent 脚本，无产品 UI
├── templates/
│   ├── base.html
│   ├── components/navbar.html
│   ├── nexus_core/            # home
│   ├── pages/                 # briefing_list, page_list, detail, artifact
│   └── links/
├── static/css/base.css        # 设计 token + 全局
├── static/css/pages.css       # 阅读页排版
└── specs/2026-12-09-publish-channel.md
```

## 数据

- 生产 SQLite：`ivory:/vol1/apps/nexus/data/db.sqlite3`
- 本地：`~/code/project/nexus/db.sqlite3`（测试，可弃）
- **禁止** Mac ↔ ivory 同步 `db.sqlite3` / `nexus.env` / `.env`
- 配置：本地 `.env`；生产 `data/nexus.env`（挂载为容器 `/app/.env`）
- 可选后续：ali1 MySQL 新建库；基线不做
- 核心表：`Link`、`pages.Post`、`pages.Tag`；表结构可改
- 发布正文（Markdown / 单文件 HTML）存数据库；附件存 `media/pages/YYYY/MM/`，由 `/media/<path>` 提供（生产 `DEBUG=False` 也能访问）
- 正文图片必须用绝对 URL 或 `/media/...` 附件地址；**相对路径（如 `images/x.jpg`）站内无法解析**，发布前去掉或改写
- `rss_*` 残留表已由迁移 `pages/0002_drop_rss_tables` 清理（不可回滚）
- **链接图标**：`Link.icon_file` 存 `static/icons/links/` 下文件名（如 `github.svg`）；优先本地图标，空则用 `icon` 字符 emoji。新增服务：把图标放进该目录并写 `icon_file`，**不要**运行时外网拉取

## 权限

- 浏览免登录；编辑用 6 位 PIN（cookie/session）
- API：PIN 或 `X-Nexus-Key`；发布接口 `POST /api/publish/` 同此认证，key 只存 AI 侧，不进 git、不进页面
- 媒体服务：`pdf/png/jpg/webp/gif` 内联，其余强制下载 + `nosniff`；artifact 用 `sandbox` iframe 隔离

## 样式基线

- Token 见 `static/css/base.css` `:root`
- 强调色靛蓝系；卡片/导航/间距统一用 token 与 `.page-shell` 等全局类
- 禁止每页另起一套设计语言
- 全站主题：`static/css/theme.css` + `static/js/theme.js`，深色为默认、可切纸面（浅色）；导航栏/移动顶栏的圆形图标按钮切换，`localStorage: nexus_reading_theme`，`base.html` 首屏前应用避免闪烁。新增页面只需用既有 token/组件，纸面样式会自动覆盖
- 阅读页（`/p/<slug>/`）：`static/css/reading.css` + `reading.js`；正文宽 740px；目录/导读卡片/徽标/表格卡片化/来源脚注为渐进增强，**不写数据库正文**，不动发布接口
- 个性化：`localStorage` 键 `nexus_quote_off`、`nexus_reduced_motion`、`nexus_reading_theme`
- 资源版本自动生成：`settings.ASSET_VERSION` 取 `static/css`、`static/js` 的最新 mtime，模板统一写 `?v={{ ASSET_VERSION }}`，**不要手写版本号**
- 改 CSS/JS 后如需强制刷新 Service Worker，把 `static/sw.js` 的 `CACHE_NAME` 加一
- 样式加载顺序：`tokens.css → tw.css（Tailwind 产物）→ custom.css → base.css → theme.css → 页面 css`
- Tailwind 本地构建（产物提交进仓库，部署无需 node）：

`~bash
npx -y tailwindcss@3.4.17 -c tailwind.config.js -i static/css/tw-input.css -o static/css/tw.css --minify
`~

## 开发范式

1. 先读本文件 + `specs/` 中相关基线  
2. 改功能前短 spec（或更新基线 spec）；用户要求验收的批次 **验收前不 commit**  
3. 主工作区直接改；提交信息写清原因  
4. **文档-only** → push 可选，不部署  
5. **运行代码** → 用户验收后 commit+push，**先备份再部署**：

```bash
# 1) 备份（数据库 + 代码 + 镜像打标签，位置：ivory:/vol1/apps/nexus/backups/predeploy-<时间戳>/）
ssh ivory 'TS=$(date +%Y%m%d-%H%M); BK=/vol1/apps/nexus/backups/predeploy-$TS; mkdir -p $BK
  cp -p /vol1/apps/nexus/data/db.sqlite3 $BK/db.sqlite3
  tar czf $BK/code.tar.gz -C /vol1/apps/nexus --exclude=./backups .
  sudo -n docker tag nexus-nexus:latest nexus-nexus:predeploy-$TS
  ls -la $BK'

# 2) 同步代码（不 --delete，backups/ 与 data/ 保留）
rsync -avz \
  --exclude 'data/' --exclude '.env' --exclude 'db.sqlite3' \
  --exclude '.venv/' --exclude '__pycache__/' --exclude '.git/' \
  --exclude 'staticfiles/' --exclude 'import/' \
  ~/code/project/nexus/ ivory:/vol1/apps/nexus/

# 3) 构建启动（compose 的 command 会先 migrate 再起 gunicorn）
ssh ivory 'cd /vol1/apps/nexus && sudo docker compose up -d --build'
ssh ivory 'cd /vol1/apps/nexus && sudo docker compose logs --tail=40 nexus'
```

6. 验收：`https://felixfeng.online/` 与 `/briefings/` `/pages/` `/search/` `/links/`；确认旧路由 `/rss/` `/status/` 为 404

## 本地开发

```bash
cd ~/code/project/nexus
uv sync
uv run python manage.py migrate
uv run python manage.py runserver
```

## 回滚

- 镜像：`sudo docker tag nexus-nexus:predeploy-<时间戳> nexus-nexus:latest && sudo docker compose up -d`（回到旧镜像）
- 代码：`tar xzf /vol1/apps/nexus/backups/predeploy-<时间戳>/code.tar.gz -C /vol1/apps/nexus`
- 数据库：`cp /vol1/apps/nexus/backups/predeploy-<时间戳>/db.sqlite3 /vol1/apps/nexus/data/db.sqlite3`（先停容器）
- 注意：`pages/0002_drop_rss_tables` 不可逆；回滚数据库要用备份副本
- ali1 旧入口回滚：nginx 改回 `127.0.0.1:8000` 并 `systemctl start nexus.service`（旧目录仍在）

## 约定摘要

| 事项 | 规则 |
|------|------|
| 工作区 | 仅主工作区 |
| 导航 | 三项（首页·简讯·链接），改 IA 必须改本文件 + spec |
| 数据库 | SQLite；正文存库，附件存 `media/` |
| 笔记 | 无产品入口（Obsidian 为准） |
| 发布 | `POST /api/publish/`，`X-Nexus-Key` 或 PIN；briefing 按日期 upsert，其余按 slug upsert；单文件 ≤20MB，扩展名白名单 pdf/png/jpg/webp/gif/svg/html/md/txt/json |
| 搜索 | `/search/?q=`，公开可读，`icontains` 匹配标题/导读/正文 |
| 静态资源 | 改 CSS/JS 必须 bump `?v=` 与 `sw.js` 的 `CACHE_NAME` |
| 资讯 | RSS 日报线已于 2026-12-09 删除，不再恢复 |
| 监控/科研 | 无 UI |
| push | 用户明确要求或验收通过后的代码批次 |

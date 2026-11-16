# Open Source Radar

发现值得研究的 GitHub 开源工具，结合实际历史快照、维护活跃度和可解释评分，而不是只按 Star 排序。

支持两种部署方式：本地 **React + FastAPI + SQLite**，或云端 **Cloudflare Workers + Supabase**。项目仍处于 MVP 阶段，适合个人自托管；云端默认只允许配置的项目所有者登录。开源代码不代表公开你的数据库或在线实例。

## 功能与架构

- 六个一级分类：开发者工具、自动化工具、AI 效率工具、生产力工具、自托管与基础设施、数据采集与处理。
- 冷门宝藏、新星项目、隐藏精品三种发现模式，支持语言、Topics、时间和 Star 筛选。
- GitHub 官方 REST / GraphQL 数据采集、历史快照、7 / 30 / 90 天趋势、评分依据。
- 收藏、研究笔记、人工分类、项目对比与任务日志。

```text
frontend/     React + TypeScript + Tailwind + ECharts
backend/      FastAPI、SQLite、SQLAlchemy、独立采集进程
cloud/        Workers API、定时采集、Supabase SQL 与测试
config/       本地发现查询配置
scripts/      启停、备份、迁移与云端部署
docs/         实施和验证记录
```

本地需要 Python 3.12、Node.js 22 和 npm；以下启动脚本面向 Windows PowerShell。运行数据保存在项目目录内并由 Git 忽略。云端部署参见 [cloud/README.md](cloud/README.md)。

## 启动

已安装依赖时，在项目根目录运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

访问 http://127.0.0.1:8000 ，API 文档 http://127.0.0.1:8000/docs 。停止使用 `scripts/stop.ps1`。启动脚本运行隐藏的后端与独立 Worker，不注册系统自动启动任务。

新环境安装：

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r backend\requirements.lock.txt
Set-Location frontend
npm.cmd ci
npm.cmd run build
Set-Location ..\backend
..\.venv\Scripts\python -m alembic upgrade head
Set-Location ..
```

开发前端可在 frontend 运行 `npm.cmd run dev`，API 代理到 8000。生产构建由 FastAPI 托管。

## GitHub 配置

复制 `.env.example` 为 `.env`，在本地编辑器填入 `GITHUB_TOKEN`，无需把 Token 发到聊天。使用仅访问公开仓库所需的只读 Token；不要授予写权限。修改后重启。Token 不发送前端，不存入数据库，不记录到日志。

无 Token 可小规模采集 REST 数据，但 GraphQL Issue/PR 统计为空。应用启动不会自动批量搜索；有 Token 时，每日计划刷新已有项目并按 `config/discovery_queries.json` 搜索六个分类，每个查询默认最多 10 个候选。无 Token 时计划只刷新已有项目。任务中断会标为 interrupted，可手动重试，已写入的数据保持幂等。

采集任务支持 GitHub 搜索语法，也支持 `@repo:owner/name` 和 `@refresh`。搜索只是有限候选发现，不声称覆盖 GitHub 全量数据。电脑关机期间不采集，不补造缺失日期。

点击页面顶部“立即发现新项目”会排入六类搜索，每类默认最多 10 项；重复点击会跳过仍在队列或执行中的相同查询。“更新已跟踪项目”仅刷新现有记录，不增加搜索候选。首次启用 Token 后，Worker 启动即排入发现任务，不再等待旧刷新计划的 24 小时窗口。发现和已有项目刷新分别记录调度时间。

## 已实现

- React / TypeScript / Tailwind 深色界面，7 个导航页面，项目详情和 ECharts 趋势。
- FastAPI、SQLAlchemy、SQLite WAL、初始 Alembic 迁移。
- REST 采集、可选 GraphQL 聚合、ETag 缓存、网络/5xx 有限重试、限流立即停止和错误日志。
- GitHub ID 去重，同日快照唯一，持久化任务与调度时间。
- 六类与 Topics 子标签，关键词、语言、时间、Star、发现模式筛选。
- 可解释的规则评分、权重修改、历史评分结果、覆盖率。
- 收藏、笔记、人工分类、研究状态、最多四项目对比、Topics 关联。
- 单独 Worker、进程锁、状态查询、在线备份。

## 数据口径与边界

- 评分是代理指标；不是对项目安全性、质量或创新性的保证。创新维度未知，不计入暂定分；缺失维度按已覆盖权重归一化。
- Star/Fork/Watch 使用 GitHub 原字段，Watch 使用 subscribers_count。Issue/PR 分开由 GraphQL 获取，无 Token 则未知。
- Commit 活跃度是最近 30 天最多 100 条的样本，达到 100 条标记截断，不能当成完整计数。Release 保存最近 5 个。
- 趋势需要真实历史端点，允许最多 2 天采集偏差。新星仅在具备 7 天快照且净增长为正时入选。展示最近最多 100 个匹配项目，可通过过滤缩小范围。
- MVP 使用 JSON 保存 GitHub 资料，尚未拆分 Owner、活动明细、依赖关系等规范化表；未提供完整事件增量游标、搜索分片穷尽、依赖图或多数据源。
- AI 分析仅提供 `backend/app/analysis.py` 接口；未连接模型服务。README 禁用原始 HTML 和远程图片，不渲染 GitHub 相对链接。
- 数据库保存日志，进程输出在 logs。历史数据和缓存暂不自动清理。
- 本地 FastAPI 版本没有公网登录保护，只应监听本机地址。公网部署使用带身份验证的云端版本，仍需按用途配置限流等防护，详见 [SECURITY.md](SECURITY.md)。

## 测试与备份

```powershell
Set-Location backend
..\.venv\Scripts\python -m pytest tests -q
Set-Location ..
.\.venv\Scripts\python scripts\backup.py
```

备份使用 SQLite 在线备份 API，输出到 backups。恢复前停止服务，将当前 data 目录完整另存，再用选定备份替换 radar.db，并移走旧 WAL/SHM 文件；不要在服务运行时替换数据库。

## 后续路线

优先补齐完整活动增量同步、搜索日期分片、数据库端分页及配额预算，再拓展依赖关联、人工创新评分和 AI 分析。云端已支持 Supabase PostgreSQL 和有限重试。详见 docs/implementation.md。

## 许可证

本项目使用 **GNU General Public License v3.0 only（GPL-3.0-only）**，详见 [LICENSE](LICENSE)。第三方依赖保留各自许可证；采集的 GitHub 项目及 README 不因本项目开源而改变其原有许可证。

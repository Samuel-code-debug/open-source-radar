# 云端部署：Cloudflare Workers + Supabase

云端版本使用 React 静态页面、Worker 后端与定时任务，以及 Supabase Auth / PostgreSQL。默认只允许指定的项目所有者登录，不支持公开多人协作。使用自己的账户和凭据部署，不要上传现有数据库或个人笔记到 GitHub。

## 从空项目部署

1. 创建 Supabase 项目。在 SQL Editor 按顺序运行 `supabase/001_schema.sql`、`002_health_rpc.sql` 和 `005_cloud_api.sql`。新部署不需要 003 / 004；它们仅用于可选的数据迁移。
2. 在 Supabase Authentication 创建自己的邮箱密码用户，完成邮箱确认，保存用户 UID。可关闭公开注册；即使其他账号存在，应用也只授权指定 UID。
3. 将本目录 `.env.example` 复制为 `.dev.vars`，填入自己的项目 URL、Publishable Key、Secret Key、OWNER_USER_ID 和只读 GitHub Token。这个文件被 Git 忽略，禁止上传。
4. 在 `frontend` 执行 `npm ci` 和 `npm run build:cloud`；在 `cloud` 执行 `npm ci` 和 `npm test`。需要 Node.js 22。
5. 检查 `cloud/wrangler.jsonc` 中的 Worker 名称，确保不会覆盖账户下已有的同名项目。下面 PowerShell 命令从项目根目录运行：

```powershell
./scripts/cloud.ps1 check
./scripts/cloud.ps1 login
./scripts/cloud.ps1 secrets
./scripts/cloud.ps1 deploy
```

`secrets` 会将 `.dev.vars` 上传到 Worker 加密秘密存储；如果 Worker 尚不存在，会提示创建。确认目标后继续。部署成功后使用命令输出的实际网址，不需要修改前端 API 地址。服务密钥不进入前端构建。

新 Cron 可能需要一段时间传播，发布完成不等于首次采集已完成。打开网站登录，验证列表、项目详情和采集日志。新数据库为空时，等待首次发现任务完成，或点击“立即发现新项目”。

本地云端模拟：`./scripts/cloud.ps1 dev`，访问 `http://localhost:8787`。线上必须 HTTPS，开发时 Secure Cookie 依赖浏览器对 localhost 的支持。开发模式不会自动运行 Cron。

## 采集规则与边界

- 每日 UTC 日界后首次调度安排六个分类搜索（每个最多 10 个候选），以及最早采集的最多 200 个已有项目更新。
- Cron 每分钟处理一个任务，每天最多完成 300 个任务。任务租约 3 分钟，失败最多尝试 3 次，限流时全局冷却。
- 列表 RPC 当前读取上限 500 个项目，页面显示最多 100 个匹配项目；扩大规模前应实现数据库端过滤和分页。
- Commit 活跃度是最近 30 天最多 100 条的样本，README 超过 150KB 会明确记录失败。趋势只能依靠实际快照积累。
- 保留历史快照和评分；当前没有自动保留期清理策略。应关注数据库空间和平台配额。
- 免费方案存在 CPU 和请求配额。构建与本地测试通过不等于线上无限容量；遇到资源超限需要减小处理量或拆分任务。

## 可选：迁移本地数据

先备份 SQLite。`scripts/export_cloud.py` 只导出项目、快照和评分，不导出 Token、配置或缓存；导出仍可能包含私人笔记，不可提交仓库。

按顺序安装 `003_import_rpc.sql`，使用 `scripts/import_cloud.py` 先 dry-run 再 `--apply`，核对行数后执行 `004_remove_import_rpc.sql` 撤销临时导入入口。不要提前撤销导入接口，也不要盲目重新导入其他来源覆盖数据。

## 验证与回退

`cloud` 内执行 `npm test`：认证隔离、服务密钥使用、同源校验、规则评分、采集限流、PostgreSQL 迁移、任务租约、快照去重和人工记录保留。`scripts/cloud.ps1 check` 仅验证部署包，不发布。

已有部署曾完成真实邮箱登录、定时发现、详情采集和快照写入验证；每个新部署仍需自行验证凭据、权限和平台资源限制。

云端故障不影响本地 SQLite 备份。不要通过清库解决连接或授权问题。更多安全边界见根目录 `SECURITY.md`。

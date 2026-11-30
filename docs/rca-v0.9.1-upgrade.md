# RCA 私有分支升级到 v0.9.1

上游固定为 `v0.9.1`（`71c32af9273482e0dad013d0e3bea2f4d719516c`）。
应用合并后继续提供 Steel 使用的知识库分类、诊断终态、结构化追问和附件接口。

## 迁移记录

应用先执行上游迁移，再执行 RCA 迁移。上游目录是 `migrations/versioned` 和 `migrations/sqlite`，继续使用 `schema_migrations`。RCA SQL 位于 `migrations/rca/postgres` 和 `migrations/rca/sqlite`，从 `1` 编号，使用 `rca_schema_migrations`。RCA SQL 随应用二进制打包。

新库由应用正常初始化。手工迁移 PostgreSQL 时，用现有迁移工具先执行上游目录，再把 RCA 目录与 `x-migrations-table=rca_schema_migrations` 一起传给迁移工具。

## 从已部署的私有 v0.8.3 PostgreSQL 升级

运行镜像 `weknora-app:rca-fork-9189e087c` 的 `119` 表示 RCA 字段及索引已建立。此时上游只执行到 `118`。在数据库副本验证以下步骤，正式切换前停止应用写入并备份数据库、存储和配置，记录旧镜像 tag。

1. 用 `psql` 在目标库执行 `scripts/adopt-rca-v083-postgres.sql`。脚本先验证旧迁移号、RCA 字段和索引，再在同一事务中把迁移记录分成上游 `118` 和 RCA `1`。
2. 用新版迁移入口执行上游 `119–137`。核对 `schema_migrations` 为 `137`、`rca_schema_migrations` 为 `1`，两者 `dirty=false`。
3. 核对现有知识库分类和已保存的消息执行结果。启动新应用后经现有 mcp-app 和 Steel 检查知识库、旧会话、附件、追问和报告。

部署及回退按 Steel 的当前环境说明执行。需要回退时，停止新版本写入，恢复升级前备份及旧镜像。

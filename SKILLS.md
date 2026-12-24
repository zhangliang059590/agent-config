# 个人工作环境的技能索引

## 仓库内提供的技能

[Agent 项目管理 · agent-project-manager](skills/agent-project-manager/SKILL.md) 提供任务状态、超时巡检、独立复核交接和汇报前漏项检查。详见[运行与恢复说明](skills/agent-project-manager/REFERENCE.md)。项目数据库放在仓库外。

[通用工作约定 · xuanxin-workflow](skills/xuanxin-workflow/SKILL.md) 用于多阶段任务。每轮按最终目标判断下一步，继续验证、调整路径或完成善后。安装时保留整个 `skills/xuanxin-workflow/` 目录结构。调用示例为「请用 $xuanxin-workflow 推进这项任务，直至验收和善后完成。」

## 原有环境的 18 项技能索引

2026-12-21 按本机已有的 `SKILL.md` 清点。通用工作要求见 [AGENTS.md](AGENTS.md)。具体任务按需读取对应技能的说明和适用条件。

| 用途 | 技能名 | 所在目录 |
| --- | --- | --- |
| 文档和项目协作 | `hi-docs` | `.agents/skills` |
| 文档和项目协作 | `redoc-universal` | `.agents/skills` |
| 文档和项目协作 | `ones-assistant` | `.agents/skills` |
| 文档和项目协作 | `pingcode-assistant-pro` | `.agents/skills` |
| 数据和评估 | `table-discovery` | `.agents/skills` |
| 数据和评估 | `sql-development` | `.agents/skills` |
| 数据和评估 | `search-query-eval` | `.agents/skills` |
| 数据和评估 | `nav-filter-eval` | `.agents/skills` |
| 数据和评估 | `postsearch-recommendation-eval` | `.codex/skills` |
| 任务调度与资源 | `aischeduler-cli` | `.codex/skills` |
| 任务调度与资源 | `qs` | `.agents/skills`、`.codex/skills` |
| 任务调度与资源 | `lobi-cost-monitor` | `.agents/skills` |
| 任务调度与资源 | `lve-index-size-estimation` | `.agents/skills` |
| 研发核验 | `verify-extraction` | `.agents/skills` |
| 研发核验 | `verify-execution` | `.agents/skills` |
| 研发核验 | `verify-reporting` | `.agents/skills` |
| 研发核验 | `yunxiao-smartcr` | `.agents/skills` |
| 技能查找 | `find-skills` | `.agents/skills` |

目录相对于用户主目录。若同名技能有多个来源，使用当前环境实际启用的版本。此索引未包含企业或第三方技能源码、平台配置和凭据。

# 仓库初始化与 GitHub 协作

本文件记录本知识库的代码仓库配置与首次上传状态。远端是否已有提交、首次推送是否成功，须以实际核对结果为准，不以本地配置或网络可达推断。

## 仓库信息

| 项目 | 值 |
|---|---|
| 代码仓库 | `https://github.com/chenqiang0000001/CY_Agent.git` |
| 本地远端名 | `origin` |
| 默认分支 | `main` |
| 仓库可见性 | 建议 Private（内部资料默认不公开） |
| 提交签名 | 未要求强制签名 |

## 初始化命令

在知识库根目录：

```bash
git init
git config user.name "chenqiang0000001"
git config user.email "146328537+chenqiang0000001@users.noreply.github.com"
git remote add origin https://github.com/chenqiang0000001/CY_Agent.git
git add -A
git commit -m "初始化产研智能体知识库骨架"
git branch -M main
git push -u origin main
```

若远端已有独立提交，先 `git fetch origin` 并检查远端历史，采用合并或变基保留双方提交，不用强制推送覆盖远端内容。

## 首次上传核对记录（2026-12-15）

| 核对项 | 结果 |
|---|---|
| `git remote -v` | `origin` 指向 `CY_Agent.git`（fetch/push 均正确） |
| 远端初始状态 | `git ls-remote origin` 返回空，远端为空仓库，无既有提交需要保留 |
| 首次推送 | `git push -u origin main` 成功，上游跟踪已建立 |
| 本地 HEAD | `ae75ec6...`（初始化骨架提交） |
| 远端 `refs/heads/main` | `git ls-remote origin refs/heads/main` 与本地 HEAD 哈希一致 |
| 远端文件树 | `git ls-tree origin/main` 可见 README、规范、模板、登记表、脚本等预期文件 |
| 校验 | `node scripts/validate-kb.mjs` 通过（47 个 Markdown）；`python scripts/audit-kb.py` 通过（73 项检查，2 条记录） |

结论：首次上传已实际核对远端提交与文件，记为**已上传**。本地校验为骨架自检，不代表任何智能体能力已实现或评测已通过。

## 首次上传核对清单（后续沿用）

推送命令返回成功只表示本地 Git 认为对象已传输。以下核对完成后才能写"已上传"：

1. `git remote -v` 显示 `origin` 指向 `CY_Agent.git`。
2. `git ls-remote origin refs/heads/main` 返回的提交哈希与本地 `git rev-parse HEAD` 一致。
3. `git ls-tree origin/main` 确认远端文件树含预期文件。
4. 认证失败、代理阻断、远端不可达或仅本地提交成功时，记录为阻断，不写"已上传"。

## 日常同步

每批提交后运行 `git push`。推送前后遵循[长期维护与 GitHub 协作](长期维护与GitHub协作.md)的检查与备份要求。GitHub Actions 配置只运行链接检查；严格 YAML/元数据审计需本地运行 `python scripts/audit-kb.py`。

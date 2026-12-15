# 本地 Git 操作

Git 仓库已在知识库根目录初始化。提交身份仅保存在本仓库，可单独设置：

```bash
git config user.name "你的姓名"
git config user.email "你的邮箱"
```

整理完一批文档后，在知识库根目录执行：

```bash
git status
git diff
node scripts/validate-kb.mjs
python scripts/audit-kb.py
git diff --check
git add -A
git diff --cached
git commit -m "整理产研智能体知识库骨架"
```

提交前查看 `git status` 和 `git diff --cached`，确认没有临时文件或不应纳入的资料。`原始资料/` 与 `.local/` 默认被忽略，说明文件除外。Git 只保留已提交文本的历史，需另行备份整个知识库和被忽略的原始证据。

当前远端与推送流程见[仓库初始化与 GitHub 协作](仓库初始化与GitHub协作.md)。长期维护原则见[长期维护与 GitHub 协作](长期维护与GitHub协作.md)。

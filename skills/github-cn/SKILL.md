---
name: github-cn
description: 在国内网络无法直连 GitHub 时，用可用通道（api.github.com + codeload）下载 GitHub 文件、目录、整仓库，查询仓库信息（star、默认分支、大小），下载 Release 附件，或按 manifest 批量下载；支持固定到指定分支/tag/commit SHA。凡是遇到 raw.githubusercontent.com 打不开、git clone 被重置或超时、GitHub 链接超时、需要下载某个 GitHub 仓库的文件/目录/整包、要下载 GitHub Release 里的二进制附件、要从 GitHub 装 skill 却卡住、或打开 GitHub 网页查信息失败时，务必使用本 skill 自带的 gh-get 脚本，不要反复用 curl 直连 raw 或 git clone 撞墙。触发词：GitHub 下载、raw 打不开、git clone 失败、GitHub 慢/连不上、装 skill 失败、下载仓库、拉取 GitHub 文件、下载 release 附件、批量下载 GitHub、固定 commit/tag、查 GitHub 仓库 star。注意仅限 github.com 域名；Gitee、npm、PyPI、普通 http 下载、本地文件读写不触发本 skill。
---

# GitHub 国内下载（github-cn）

## Overview

在国内网络下 GitHub 直连通道经常不可用。本 skill 把下载请求路由到实测可用的官方 API 通道，内置重试 + 校验，让"下载 GitHub 内容"这件事不需要用户反复试错。

## The Iron Law

```
NO DIRECT RAW / GIT CLONE IN MAINLAND CHINA — ALWAYS ROUTE THROUGH gh-get
```

`raw.githubusercontent.com` 和 `git clone` 在这个环境实测不通。如果你正在写 `curl https://raw.githubusercontent.com/...` 或 `git clone https://github.com/...`，**停下来**，改用 gh-get。

## Prerequisites（开始前先检查）

```bash
# 1. 脚本可用？（软链或 bundled 脚本）
gh-get --help >/dev/null 2>&1 || python3 <skill目录>/scripts/gh-get.py --help

# 2. API 通道通？（不耗配额）
curl -sL --max-time 15 https://api.github.com/rate_limit | grep -o '"remaining":[0-9]*'

# 3. 配额够吗？未认证 60 次/h，批量下载前务必看
```

- `remaining` 为 0 → 等重置（脚本会报 rate limit），或设 `GITHUB_TOKEN` 提到 5000 次/h。
- 任一检查失败 → **先告诉用户问题在哪，修好再继续**，不要硬着头皮下载。

## Channel Reality（实测通道状态，2026-12-19）

| 通道 | 状态 | 结论 |
|---|---|---|
| `raw.githubusercontent.com` | ❌ SNI 阻断，强制 IPv4 也无效 | 不要用 |
| `git clone https://github.com/...` | ❌ 连接被重置 | 不要用 |
| `github.com` 网页 | ⚠️ 5 次通 1 次 | 不可靠 |
| 镜像站（ghproxy/gitmirror/jsdelivr/fastgit 等 7 个） | ❌ 全不通 | 别浪费时间 |
| **`api.github.com`** | ✅ 稳定 | `file`/`dir`/`info`/`release` 用这个 |
| **`codeload.github.com`** | ✅ 稳定（大文件偶截断，需校验） | `repo` 用这个 |

## When to Use / Decision Table

**该用**：从 GitHub 下载文件/目录/整仓库、查仓库信息、下 Release 附件、批量下载、从 GitHub 装 skill 卡住、GitHub 链接打不开。

**不该用**：Gitee / npm / PyPI / 普通 http 下载 / 本地文件读写 / git commit 等本地操作。

按需求选子命令：

| 用户想做什么 | 命令 | 通道 |
|---|---|---|
| 下载一个文件 | `gh-get file OWNER/REPO/PATH` | API |
| 下载一个目录（递归） | `gh-get dir OWNER/REPO/PATH` | API |
| 下载整个仓库 | `gh-get repo OWNER/REPO` | codeload |
| 查 star/分支/大小 | `gh-get info OWNER/REPO` | API |
| 列出 release 和附件 | `gh-get releases OWNER/REPO` | API |
| 下载 release 附件 | `gh-get release OWNER/REPO/TAG --asset 'glob'` | API→CDN |
| 批量下载多个 | `gh-get batch MANIFEST` | 混合 |

## Workflow（按顺序执行，每步展示命令和输出）

1. **Prerequisites**：跑上面的检查，确认脚本和 API 通道可用、配额够。
2. **解析需求**：从用户给的信息里提取 owner/repo/path/ref。是文件/目录/仓库/附件？要不要固定版本？
3. **选子命令**：查上面的 Decision Table。
4. **执行**：运行 gh-get，把命令和输出展示给用户。
5. **验证**：确认文件存在、大小合理（`file` 会打印字节数，`repo` 会打印解压完成）。
6. **汇报**：告诉用户下载到了哪里，附上大小/文件数。

除非用户明确要求，不要在中间停下来问确认——直接做完再汇报。

## 用法

脚本位于本 skill 目录的 `scripts/gh-get.py`，已软链到 `gh-get`（若软链不在，用 `python3 <skill目录>/scripts/gh-get.py`）。

```bash
gh-get file OWNER/REPO/PATH_TO_FILE [-o OUT] [--ref REF]
gh-get dir  OWNER/REPO/PATH_TO_DIR [-o DIR] [--ref REF]
gh-get repo OWNER/REPO [-o DIR] [--ref REF]
gh-get info OWNER/REPO
gh-get releases OWNER/REPO
gh-get release OWNER/REPO/TAG [-o DIR] [--asset '*.tar.gz']
gh-get batch MANIFEST [-o DIR] [--fail-fast]
```

**`--ref` 固定版本**：分支名、tag、commit SHA 都支持（`file`/`dir`/`repo` 通用）。默认 main，repo 会自动回退 master。SHA 走 codeload 直连，分支/tag 先试 heads 再试 tags。

**全局选项**（放子命令前后均可）：`-r` 重试次数（默认 6）、`-t` 单次超时秒（默认 60）、`-q` 静默、`-v` 详细错误、`--token`（或环境变量 `GITHUB_TOKEN`）。

### 实战示例

```bash
# 拉一个 skill 的 SKILL.md
gh-get file anthropics/skills/skills/skill-creator/SKILL.md -o /tmp/skill-creator.md

# 固定到某个 tag 或 commit（reproducible 下载）
gh-get file anthropics/skills/skills/pdf/SKILL.md --ref v1.0.0
gh-get repo obra/superpowers --ref a1b2c3d -o /tmp/spowers

# 递归拉一个 skill 目录
gh-get dir obra/superpowers/skills/systematic-debugging -o /tmp/sysdebug

# 下载 GitHub Release 的附件（如 CLI 二进制）
gh-get releases cli/cli
gh-get release cli/cli/v2.108.0 -o /tmp/cli --asset 'gh_*_linux_amd64.tar.gz'

# 批量下载：manifest 每行 '<kind> <target> [out]'
cat > /tmp/m.txt <<'EOF'
# 类型只能是 file/dir/repo
file anthropics/skills/skills/skill-creator/SKILL.md
file LukasNiessen/kubernetes-skill/SKILL.md k8s.md
dir obra/superpowers/skills/brainstorming brainstorm
EOF
gh-get batch /tmp/m.txt -o /tmp/batch-out
```

## 从 GitHub 安装 skill 的正确姿势

`find-skills` 等 skill 会给出 `raw.githubusercontent.com` 的 URL，国内直连必失败。正确做法：

```bash
# 1. 用 gh-get 把 skill 目录拉到本地临时目录
gh-get dir OWNER/REPO/skills/SKILL_NAME -o /tmp/SKILL_NAME

# 2. 从本地目录安装（qwenpaw skills install 支持本地目录）
qwenpaw skills install /tmp/SKILL_NAME --agent-id <agent> --enable
```

## Red Flags — STOP and Follow Workflow

如果发现自己在想这些，**停下来回到 Workflow**：

- "让我先用 curl 试试 raw 能不能通" — 实测不通，别浪费时间
- "git clone 加个 --depth 1 应该就行" — 是被 SNI 阻断，不是深度问题
- "换个镜像站试试" — 7 个镜像全测过，都不通
- "API 限流了，直接 curl raw 绕过" — raw 根本不通，限流的解法是 token 或等重置
- "这个仓库很大，dir 逐文件下载会慢" — 用 `repo` 走 codeload
- "下载失败就算了" — 先看 `-v` 输出定位原因
- "不用验证，下载完直接用" — 大文件会截断，必须确认大小/校验通过

## Common Rationalizations

| 借口 | 现实 |
|---|---|
| "raw 这次说不定能通" | 实测 5/5 全挂，SNI 阻断是稳定的 |
| "git clone 慢一点而已" | 不是慢，是直接 connection reset |
| "镜像站总有一个能用" | 7 个全测过，无一可用 |
| "手动 curl 更灵活" | 手动没有重试和校验，坏包会污染文件 |
| "先下载再说，配额不够以后处理" | 配额 0 时所有 API 调用都失败，白跑 |

## 故障处理

- **`✗ 下载失败` / 反复重试**：先看 `-v` 输出。API rate limit → 设 `GITHUB_TOKEN` 或等重置；codeload 大文件截断 → 加大 `-t 120` 重试（gzip 校验保证坏包不落盘）。
- **`dir` 下载仓库根目录（`OWNER/REPO` 两段）很慢**：API 逐文件下载，文件多会超时。改用 `gh-get repo OWNER/REPO -o DIR` 一次拉全包。
- **整仓库总是失败**：先用 `gh-get info OWNER/REPO` 确认默认分支，再用 `--ref` 显式指定。
- **只要单个文件却返回 JSON 错误**：路径写错，用 `gh-get info` 或浏览器确认。
- **release 附件下载失败**：附件走 API 302 到 `objects.githubusercontent.com`，国内该节点可能受限。脚本已按 size 校验；若节点不通，需换镜像或代理。
- **batch 部分失败**：默认继续处理，末尾汇总；`--fail-fast` 首个失败即停。

## 实现细节

- `file`/`dir`/`info`/`releases`/`release` 走 `api.github.com` contents/releases API（`Accept: application/vnd.github.raw` / `application/octet-stream`）。
- `repo` 走 `codeload.github.com` 的 tarball，下载后 `gzip -t` 校验，通过才解压；自动尝试 main→master、`--ref` 支持 SHA/分支/tag。
- 所有下载带 6 次重试 + 递增退避、`.part` 临时文件、校验通过才落盘。
- 不依赖第三方镜像或代理，纯用 GitHub 官方 API 通道。

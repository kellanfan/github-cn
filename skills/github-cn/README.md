# github-cn

> 在国内网络下可靠地下载 GitHub 内容 —— 绕开 `raw.githubusercontent.com` 阻断和 `git clone` 重置。

一个 QwenPaw skill：把 GitHub 下载请求路由到实测可用的官方 API 通道（`api.github.com` + `codeload.github.com`），内置重试、退避、校验，无需代理、无需第三方镜像。

## 为什么需要它

国内网络环境下实测：

| 通道 | 状态 |
|---|---|
| `raw.githubusercontent.com` | ❌ SNI 阻断，强制 IPv4 也无效 |
| `git clone https://github.com/...` | ❌ 连接被重置 |
| 七款常见 ghproxy / 镜像站 | ❌ 全部不通 |
| `github.com` 网页 | ⚠️ 5 次通 1 次 |
| **`api.github.com`** | ✅ 稳定 |
| **`codeload.github.com`** | ✅ 稳定（大文件偶截断，需校验） |

本 skill 只用最后这两个官方通道。

## 触发场景

说这些话时会自动触发：

- "raw 打不开"、"git clone 失败"、"GitHub 慢/连不上"
- "下载某个 GitHub 仓库的文件/目录/整包"
- "装 skill 卡在 raw.githubusercontent.com"
- "下载 release 附件"、"批量下载 GitHub"、"固定 commit/tag"
- "查 GitHub 仓库 star / 默认分支 / 大小"

不触发：Gitee、npm、PyPI、普通 http 下载、本地文件读写、git commit 等本地操作。

## 快速开始

脚本默认已软链为 `gh-get`；未软链时用 `python3 scripts/gh-get.py` 调用。

```bash
# 下载单个文件
gh-get file anthropics/skills/skills/skill-creator/SKILL.md -o /tmp/skill.md

# 递归下载目录
gh-get dir obra/superpowers/skills/systematic-debugging -o /tmp/sysdebug

# 下载整个仓库（走 codeload，带 gzip 校验）
gh-get repo github/awesome-copilot -o /tmp/ac

# 查仓库信息
gh-get info cli/cli

# 下载 Release 附件
gh-get releases cli/cli
gh-get release cli/cli/v2.108.0 -o /tmp/cli --asset 'gh_*_linux_amd64.tar.gz'

# 固定版本（分支 / tag / commit SHA）
gh-get file anthropics/skills/skills/pdf/SKILL.md --ref v1.0.0

# 批量下载
gh-get batch /tmp/manifest.txt -o /tmp/out
```

## 子命令

| 命令 | 用途 | 通道 |
|---|---|---|
| `file OWNER/REPO/PATH` | 下载单个文件 | API |
| `dir OWNER/REPO/PATH` | 递归下载目录 | API |
| `repo OWNER/REPO` | 下载整仓库 tarball | codeload |
| `info OWNER/REPO` | 查 star / 默认分支 / 大小 | API |
| `releases OWNER/REPO` | 列出 release 及附件 | API |
| `release OWNER/REPO/TAG` | 下载 release 附件 | API→CDN |
| `batch MANIFEST` | 按清单批量下载 | 混合 |

全局选项（放子命令前后均可）：`-r` 重试次数（默认 6）、`-t` 单次超时秒（默认 60）、`-o` 输出路径、`--ref` 固定版本、`--token` / `GITHUB_TOKEN`、`-q` 静默、`-v` 详细错误。

## 从 GitHub 安装 skill

很多 skill 索引给出的是 `raw.githubusercontent.com` 直链，国内必失败。正确做法：

```bash
gh-get dir OWNER/REPO/skills/SKILL_NAME -o /tmp/SKILL_NAME
qwenpaw skills install /tmp/SKILL_NAME --agent-id <agent> --enable
```

## 前置检查

```bash
curl -sL --max-time 15 https://api.github.com/rate_limit | grep -o '"remaining":[0-9]*'
```

- 未认证配额 60 次/小时，批量下载前务必确认。
- 配额耗尽时设 `GITHUB_TOKEN` 提到 5000 次/小时，或等重置。

## 设计要点

- 所有下载带 6 次重试 + 递增退避，`.part` 临时文件，校验通过才落盘。
- `repo` 走 codeload tarball，`gzip -t` 校验通过才解压，坏包不落盘。
- `--ref` 支持分支名、tag、40 位 commit SHA；SHA 走 codeload 直连。
- 不依赖第三方镜像或代理，纯用 GitHub 官方 API 通道。

## 已知限制

- Release 附件最终走 API 302 到 `objects.githubusercontent.com`，国内该节点可能受限；脚本按 size 校验，节点不通时需换镜像或代理。
- `dir` 下载超大目录时逐文件请求会慢，这种情况改用 `repo`。
- API 有速率限制；大规模使用请配置 `GITHUB_TOKEN`。

## 目录结构

```
github-cn/
├── SKILL.md                       # skill 指令（触发、铁律、工作流、决策表、红旗）
├── README.md                      # 本文件
├── LICENSE                        # MIT
├── scripts/
│   └── gh-get.py                  # 下载器（7 子命令）
└── evals/
    ├── evals.json                 # 5 个功能用例 + 结构化 expectations
    ├── trigger-eval.json            # 24 条触发/不触发查询（13 触发 + 11 不触发）
    ├── trigger-eval-real.json       # 真实 agent 盲判结果：24/24（取代手动盲判）
    ├── trigger-optimization-result.json  # 触发描述优化记录（其中 20/20 为手动盲判，已废弃）
    └── ab-comparison.json           # with-skill vs baseline 对比报告（12/15 vs 11/15）

## 评测结果

- **触发准确率**：真实 agent 盲判 **24/24（100%）**（答案隐藏 + 顺序打乱，详见 `trigger-eval-real.json`）。此前 `trigger-optimization-result.json` 中的 20/20 为手动盲判，已废弃。
- **功能评测**：5 个用例 × 3 条 expectations，见 `evals.json`。
- **AB 对比**：with-skill **14/15** vs baseline **10/15**（见 `ab-comparison.json`）。4/5 用例 with 组满分、baseline 均需先撞 raw/git clone 墙再自建 API 调用；eval-4 中 gh-get 因 size 校验拒绝落盘残缺包，而 baseline 把 2.9MB 坏包当成功——体现 skill 的校验优势。差距体现在流程规范性、效率与校验正确性，而非 baseline 做不到。
```

## License

MIT — 见 [LICENSE](LICENSE)。

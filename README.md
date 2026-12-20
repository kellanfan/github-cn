# github-cn

> 在国内网络下可靠下载 GitHub 内容 —— 绕开 `raw.githubusercontent.com` 阻断和 `git clone` 重置，无需代理、无需第三方镜像。

一个 [QwenPaw](https://github.com/agentscope-ai/QwenPaw) / Agent Skills 生态的 skill。把 GitHub 下载请求路由到实测可用的官方 API 通道（`api.github.com` + `codeload.github.com`），内置重试、退避与完整性校验。

## 能做什么

- 下载 GitHub 单个文件、整个目录、整个仓库
- 查询仓库信息（star、默认分支、大小）
- 下载 Release 附件、按 manifest 批量下载
- 固定到指定分支 / tag / commit SHA（可复现下载）
- 解决"从 GitHub 装 skill 卡在 raw.githubusercontent.com"的问题

## 为什么需要

国内网络实测：

| 通道 | 状态 |
|---|---|
| `raw.githubusercontent.com` | ❌ SNI 阻断 |
| `git clone https://github.com/...` | ❌ 连接重置 |
| 常见 ghproxy / 镜像站 | ❌ 全不通 |
| **`api.github.com`** | ✅ 稳定 |
| **`codeload.github.com`** | ✅ 稳定 |

本 skill 只用最后两个官方通道。

## 安装

### 方式一：QwenPaw CLI（从本仓库）

```bash
qwenpaw skills install https://github.com/kellanfan/github-cn/raw/main/skills/github-cn/SKILL.md
```

或先克隆再本地导入：

```bash
git clone https://github.com/kellanfan/github-cn.git
qwenpaw skills install ./github-cn/skills/github-cn --enable
```

### 方式二：其他 Agent Skills 兼容工具

skill 位于 [`skills/github-cn/`](skills/github-cn/)，符合标准 SKILL.md 格式（frontmatter 仅需 `name` + `description`），可直接被 Claude Code / skills.sh 等工具识别：

```bash
npx skills add <owner>/github-cn
```

> 注：本仓库已在 GitHub 公开，别人用 `npx skills add kellanfan/github-cn` 安装时会触发 telemetry，被 skills.sh 自动索引（无需手动提交）。

### 方式三：直接用脚本

`gh-get.py` 可独立使用，不依赖任何 skill 运行时：

```bash
python3 skills/github-cn/scripts/gh-get.py file OWNER/REPO/PATH -o ./out.md
```

## 快速用法

```bash
# 下载单个文件
gh-get file anthropics/skills/skills/skill-creator/SKILL.md -o /tmp/skill.md

# 递归下载目录
gh-get dir obra/superpowers/skills/systematic-debugging -o /tmp/sysdebug

# 下载整个仓库（走 codeload，带 gzip 校验）
gh-get repo github/awesome-copilot -o /tmp/ac

# 查仓库信息 / 下 release 附件
gh-get info cli/cli
gh-get releases cli/cli
gh-get release cli/cli/v2.108.0 -o /tmp/cli --asset 'gh_*_linux_amd64.tar.gz'

# 固定 commit SHA + 批量下载
gh-get file anthropics/skills/skills/skill-creator/SKILL.md --ref <40位SHA>
gh-get batch manifest.txt -o /tmp/out
```

完整用法见 [`skills/github-cn/README.md`](skills/github-cn/README.md)。

## 评测

- **触发准确率**：真实 agent 盲判 24/24（100%），答案隐藏 + 顺序打乱
- **AB 对比**：with-skill 14/15 vs baseline 10/15，优势在流程规范性、效率与完整性校验

详见 [`skills/github-cn/evals/`](skills/github-cn/evals/)。

## 目录结构

```
.
├── README.md                    # 本文件
├── LICENSE                      # MIT
└── skills/
    └── github-cn/
        ├── SKILL.md             # skill 指令
        ├── README.md            # 详细文档
        ├── scripts/gh-get.py    # 下载器（7 子命令）
        └── evals/               # 评测数据与报告
```

## License

MIT

#!/usr/bin/env bash
# github-cn 发布到 Gitee —— 在"你已在 Gitee 网页建好空仓库"之后运行此脚本
# 用法: bash push-to-gitee.sh https://gitee.com/<你的用户名>/github-cn.git
set -euo pipefail

if [ -z "${1:-}" ]; then
  echo "用法: bash push-to-gitee.sh <Gitee仓库URL>"
  echo "例:   bash push-to-gitee.sh https://gitee.com/icyfk1989/github-cn.git"
  exit 1
fi

REPO_URL="$1"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "==> 本地仓库状态"
git status --short
echo "==> 推送到 $REPO_URL"
git remote remove origin 2>/dev/null || true
git remote add origin "$REPO_URL"
git branch -M main
git push -u origin main

echo "==> 完成。验证："
echo "    git ls-remote $REPO_URL HEAD"

#!/usr/bin/env python3
"""
gh-get — 受限网络下的 GitHub 下载器

绕过 raw.githubusercontent.com 与 git clone 的 SNI 阻断，
统一走 api.github.com（文件/目录/release）与 codeload.github.com（整仓库），
内置重试、指数退避与完整性校验。

用法:
  gh-get file OWNER/REPO/PATH [-o OUT] [--ref REF]      下载单个文件
  gh-get dir  OWNER/REPO/PATH [-o DIR] [--ref REF]      递归下载目录
  gh-get repo OWNER/REPO      [-o DIR] [--ref REF]      下载整仓库 tarball
  gh-get info OWNER/REPO                                查看仓库信息
  gh-get releases OWNER/REPO                            列出 releases 及附件
  gh-get release OWNER/REPO/TAG [-o DIR] [--asset NAME] 下载 release 附件
  gh-get batch MANIFEST [-o DIR] [--fail-fast]          批量下载（manifest 文件，- 表示 stdin）

REF 可以是分支名、tag、或 commit SHA——file/dir/repo 均支持固定到任意版本。

通用选项:
  -o, --out PATH      输出路径（默认按命令推断）
      --ref REF       分支/tag/commit SHA（默认 main，repo 自动回退 master）
  -b, --branch REF    --ref 的别名（向后兼容）
  -r, --retries N     重试次数（默认 6）
  -t, --timeout N     单次超时秒数（默认 60）
  -q, --quiet         静默模式
  -v, --verbose       显示详细错误
      --token TOKEN   GitHub token（或设 GITHUB_TOKEN 环境变量，提额到 5000次/h）

示例:
  gh-get file anthropics/skills/skills/skill-creator/SKILL.md
  gh-get file anthropics/skills/skills/skill-creator/SKILL.md --ref v1.0.0
  gh-get dir  obra/superpowers/skills/systematic-debugging -o /tmp/sysdebug
  gh-get repo obra/superpowers -o /tmp/superpowers --ref a1b2c3d
  gh-get releases cli/cli
  gh-get release cli/cli/v2.50.0 -o /tmp/cli-assets --asset 'gh_*_linux_amd64.tar.gz'
  gh-get batch /tmp/manifest.txt -o /tmp/batch-out
"""

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

API = "https://api.github.com"
CODELOAD = "https://codeload.github.com"

RETRIES = 6
TIMEOUT = 60
VERBOSE = False
QUIET = False
TOKEN = ""
SHA_RE = re.compile(r"^[0-9a-f]{7,40}$", re.I)


def log(msg):
    if not QUIET:
        print(msg, file=sys.stderr, flush=True)


def dbg(msg):
    if VERBOSE:
        print(f"[debug] {msg}", file=sys.stderr, flush=True)


def curl_args():
    a = ["-sSL", "-f", "--max-time", str(TIMEOUT)]
    if TOKEN:
        a += ["-H", f"Authorization: Bearer {TOKEN}"]
    return a


def curl_json(url, extra_headers=None):
    """GET JSON，带重试。失败返回 None。"""
    cmd = ["curl"] + curl_args()
    for h in (extra_headers or []):
        cmd += ["-H", h]
    cmd += ["-H", "Accept: application/vnd.github+json", url]
    for attempt in range(1, RETRIES + 1):
        dbg(f"json[{attempt}/{RETRIES}] {url}")
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=TIMEOUT + 10)
            if r.returncode == 0 and r.stdout.strip():
                try:
                    return json.loads(r.stdout)
                except json.JSONDecodeError as e:
                    dbg(f"JSON decode error: {e}")
            else:
                dbg(f"exit {r.returncode}: {r.stderr.decode(errors='replace').strip()[:160]}")
        except subprocess.TimeoutExpired:
            dbg("timeout")
        if attempt < RETRIES:
            time.sleep(min(attempt * 1.5, 8))
    return None


def curl_file(url, dest, extra_headers=None, verify=None, expected_size=None):
    """下载到 dest，成功返回 True。可选按 expected_size 校验完整性。"""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(dest) + ".part"
    cmd = ["curl"] + curl_args() + ["-o", tmp]
    for h in (extra_headers or []):
        cmd += ["-H", h]
    cmd += [url]

    def check(path):
        if expected_size is not None and os.path.getsize(path) != expected_size:
            dbg(f"size mismatch: got {os.path.getsize(path)}, expect {expected_size}")
            return False
        return verify is None or verify(path)

    for attempt in range(1, RETRIES + 1):
        dbg(f"file[{attempt}/{RETRIES}] {url}")
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
            r = subprocess.run(cmd, capture_output=True, timeout=TIMEOUT + 10)
            if r.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 0:
                if check(tmp):
                    os.replace(tmp, dest)
                    return True
                dbg("verify failed")
            else:
                dbg(f"exit {r.returncode}: {r.stderr.decode(errors='replace').strip()[:160]}")
        except subprocess.TimeoutExpired:
            dbg("timeout")
        if attempt < RETRIES:
            time.sleep(min(attempt * 1.5, 8))
    if os.path.exists(tmp):
        os.remove(tmp)
    return False


def api_contents_url(owner, repo, path, ref=None):
    url = f"{API}/repos/{owner}/{repo}/contents/{path}"
    if ref:
        url += f"?ref={ref}"
    return url


def parse_slug(s, min_parts=2):
    parts = s.strip("/").split("/")
    if len(parts) < min_parts:
        raise ValueError(f"路径至少需要 {min_parts} 段: {s}")
    return parts[0], parts[1], "/".join(parts[2:])


def verify_gzip(path):
    try:
        return subprocess.run(["gzip", "-t", path], capture_output=True, timeout=90).returncode == 0
    except Exception:
        return False


def resolve_ref(args):
    """--ref 优先，其次 -b 别名。"""
    return getattr(args, "ref", None) or getattr(args, "branch", None)


def cmd_file(args):
    owner, repo, path = parse_slug(args.target, min_parts=3)
    out = Path(args.out) if args.out else Path(path).name
    ok = curl_file(
        api_contents_url(owner, repo, path, resolve_ref(args)),
        out,
        extra_headers=["Accept: application/vnd.github.raw"],
    )
    if ok:
        log(f"✓ {out} ({out.stat().st_size} bytes)")
        return 0
    log(f"✗ 下载失败: {args.target}")
    return 1


def download_dir(owner, repo, remote_dir, local_dir, ref=None, depth=0):
    indent = "  " * depth
    data = curl_json(api_contents_url(owner, repo, remote_dir, ref))
    if not isinstance(data, list):
        log(f"{indent}✗ 无法列出目录: {remote_dir}")
        return False
    local_dir = Path(local_dir)
    local_dir.mkdir(parents=True, exist_ok=True)
    ok = True
    for item in data:
        name, p = item["name"], item["path"]
        if item["type"] == "dir":
            log(f"{indent}📁 {name}/")
            if not download_dir(owner, repo, p, local_dir / name, ref, depth + 1):
                ok = False
        elif item["type"] == "file":
            dest = local_dir / name
            if curl_file(
                api_contents_url(owner, repo, p, ref),
                dest,
                extra_headers=["Accept: application/vnd.github.raw"],
            ):
                log(f"{indent}✓ {name} ({dest.stat().st_size}B)")
            else:
                log(f"{indent}✗ {name}")
                ok = False
    return ok


def cmd_dir(args):
    owner, repo, path = parse_slug(args.target, min_parts=2)
    out = Path(args.out) if args.out else (Path(path).name if path else repo)
    return 0 if download_dir(owner, repo, path, out, resolve_ref(args)) else 1


def codeload_urls(owner, repo, ref):
    """根据 ref 类型生成候选 codeload URL：SHA 直连，否则先分支后 tag。"""
    if ref and SHA_RE.match(ref):
        return [f"{CODELOAD}/{owner}/{repo}/tar.gz/{ref}"]
    if ref:
        return [
            f"{CODELOAD}/{owner}/{repo}/tar.gz/refs/heads/{ref}",
            f"{CODELOAD}/{owner}/{repo}/tar.gz/refs/tags/{ref}",
        ]
    return [
        f"{CODELOAD}/{owner}/{repo}/tar.gz/refs/heads/main",
        f"{CODELOAD}/{owner}/{repo}/tar.gz/refs/heads/master",
    ]


def cmd_repo(args):
    owner, repo, _ = parse_slug(args.target)
    ref = resolve_ref(args)
    tarball = Path(tempfile.gettempdir()) / f"gh-get-{owner}-{repo}.tar.gz"
    ok = False
    for url in codeload_urls(owner, repo, ref):
        log(f"尝试 {url.rsplit('/', 1)[-1]} ...")
        ok = curl_file(url, tarball, verify=verify_gzip)
        if ok:
            break
    if not ok:
        log(f"✗ 仓库下载失败: {owner}/{repo} (ref={ref or 'default'})")
        return 1
    out = Path(args.out) if args.out else Path(repo)
    out.mkdir(parents=True, exist_ok=True)
    try:
        with tarfile.open(tarball, "r:gz") as tf:
            try:
                tf.extractall(out, filter="data")
            except TypeError:
                tf.extractall(out)  # Python < 3.12 fallback
    except Exception as e:
        log(f"✗ 解压失败: {e}")
        return 1
    tarball.unlink(missing_ok=True)
    log(f"✓ 解压完成: {out}")
    return 0


def cmd_info(args):
    owner, repo, _ = parse_slug(args.target)
    d = curl_json(f"{API}/repos/{owner}/{repo}")
    if not d or "full_name" not in d:
        log("✗ 无法获取仓库信息")
        return 1
    print(f"仓库:     {d['full_name']}")
    print(f"描述:     {d.get('description') or '(无)'}")
    print(f"默认分支: {d.get('default_branch')}")
    print(f"Stars:    {d.get('stargazers_count')}")
    print(f"大小:     {d.get('size')} KB")
    print(f"URL:      {d.get('html_url')}")
    return 0


def cmd_releases(args):
    """列出最近的 releases 及附件。"""
    owner, repo, _ = parse_slug(args.target)
    data = curl_json(f"{API}/repos/{owner}/{repo}/releases?per_page=10")
    if not isinstance(data, list):
        log("✗ 无法获取 releases（仓库可能不存在或无权限）")
        return 1
    if not data:
        print("(无 releases)")
        return 0
    for rel in data:
        print(f"\n◆ {rel['tag_name']}  {rel.get('name') or ''}")
        print(f"  发布: {rel.get('published_at', '?')} | URL: {rel.get('html_url')}")
        assets = rel.get("assets", [])
        if not assets:
            print("  (无附件)")
        for a in assets:
            print(f"  - {a['name']}  ({a['size']:,} B, {a.get('download_count', 0)} 次下载)  id={a['id']}")
    return 0


def cmd_release(args):
    """下载指定 release 的附件（全部或按 --asset glob 匹配）。"""
    owner, repo, tag = parse_slug(args.target, min_parts=3)
    # 按 tag 精确匹配 release
    data = curl_json(f"{API}/repos/{owner}/{repo}/releases/tags/{tag}")
    if not isinstance(data, dict) or "id" not in data:
        log(f"✗ 找不到 release: {tag}")
        return 1
    assets = data.get("assets", [])
    if not assets:
        log(f"✗ release {tag} 无附件")
        return 1
    if args.asset:
        assets = [a for a in assets if fnmatch.fnmatch(a["name"], args.asset)]
        if not assets:
            log(f"✗ 无附件匹配 --asset '{args.asset}'")
            return 1
    outdir = Path(args.out) if args.out else Path(f"{repo}-{tag}")
    outdir.mkdir(parents=True, exist_ok=True)
    ok = 0
    for a in assets:
        dest = outdir / a["name"]
        # 走 API asset endpoint + octet-stream，让 GitHub 302 到下载节点
        url = f"{API}/repos/{owner}/{repo}/releases/assets/{a['id']}"
        log(f"下载附件 {a['name']} ({a['size']:,} B) ...")
        if curl_file(
            url,
            dest,
            extra_headers=["Accept: application/octet-stream"],
            expected_size=a["size"],
        ):
            log(f"  ✓ {dest}")
            ok += 1
        else:
            log(f"  ✗ {a['name']}")
    log(f"完成: {ok}/{len(assets)} 个附件")
    return 0 if ok == len(assets) else 1


def parse_manifest(path):
    """读取 manifest：每行 '<kind> <target> [out]'，# 开头为注释。"""
    lines = sys.stdin.readlines() if path == "-" else Path(path).read_text(encoding="utf-8").splitlines()
    out = []
    for lineno, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            log(f"⚠ 跳过第 {lineno} 行（格式错误）: {raw}")
            continue
        kind, target = parts[0], parts[1]
        if kind not in ("file", "dir", "repo"):
            log(f"⚠ 跳过第 {lineno} 行（未知类型 {kind}）: {raw}")
            continue
        out.append((kind, target, parts[2] if len(parts) > 2 else None))
    return out


def cmd_batch(args):
    """按 manifest 批量下载。"""
    try:
        items = parse_manifest(args.target)
    except OSError as e:
        log(f"✗ 读取 manifest 失败: {e}")
        return 1
    if not items:
        log("✗ manifest 为空")
        return 1
    root = Path(args.out) if args.out else None
    ok = fail = 0
    for kind, target, subout in items:
        # 构造子任务：输出路径 = 全局 root / 行内 out（若有）
        dest = (root / subout) if (root and subout) else (Path(subout) if subout else (root / Path(target).name if root else None))
        log(f"\n=== [{kind}] {target} ===")
        fake = argparse.Namespace(target=target, out=str(dest) if dest else None, ref=resolve_ref(args), branch=None, asset=None)
        rc = {"file": cmd_file, "dir": cmd_dir, "repo": cmd_repo}[kind](fake)
        if rc == 0:
            ok += 1
        else:
            fail += 1
            if args.fail_fast:
                log("✗ fail-fast 触发，中止")
                break
    log(f"\n批量完成: {ok} 成功 / {fail} 失败")
    return 0 if fail == 0 else 1


def add_common_opts(sp):
    """全局选项加到顶层与每个子命令，支持前后两种顺序。"""
    sp.add_argument("-r", "--retries", type=int, default=6, help="重试次数（默认 6）")
    sp.add_argument("-t", "--timeout", type=int, default=60, help="单次超时秒数（默认 60）")
    sp.add_argument("-q", "--quiet", action="store_true", help="静默")
    sp.add_argument("-v", "--verbose", action="store_true", help="详细错误")
    sp.add_argument("--token", default=os.environ.get("GITHUB_TOKEN", ""), help="GitHub token")


def main():
    global RETRIES, TIMEOUT, VERBOSE, QUIET, TOKEN
    p = argparse.ArgumentParser(description="受限网络下的 GitHub 下载器（api + codeload + 重试 + 校验）")
    add_common_opts(p)

    sub = p.add_subparsers(dest="cmd", required=True)
    specs = [
        ("file", "下载单个文件", cmd_file, True, True),
        ("dir", "递归下载目录", cmd_dir, True, True),
        ("repo", "下载整仓库", cmd_repo, True, True),
        ("info", "查看仓库信息", cmd_info, False, False),
        ("releases", "列出 releases 及附件", cmd_releases, False, False),
        ("release", "下载 release 附件", cmd_release, True, False),
        ("batch", "批量下载（manifest）", cmd_batch, True, True),
    ]
    for name, help_text, func, has_out, has_ref in specs:
        sp = sub.add_parser(name, help=help_text)
        add_common_opts(sp)
        target_help = {
            "file": "owner/repo/path/to/file",
            "dir": "owner/repo/path/to/dir",
            "repo": "owner/repo",
            "info": "owner/repo",
            "releases": "owner/repo",
            "release": "owner/repo/tag",
            "batch": "manifest 文件路径（- 表示 stdin）",
        }[name]
        sp.add_argument("target", help=target_help)
        if has_out:
            sp.add_argument("-o", "--out", help="输出路径")
        if has_ref:
            sp.add_argument("--ref", help="分支/tag/commit SHA")
            sp.add_argument("-b", "--branch", help="--ref 的别名")
        if name == "release":
            sp.add_argument("--asset", help="附件名 glob 模式（如 'gh_*_linux_amd64.tar.gz'）")
        if name == "batch":
            sp.add_argument("--fail-fast", action="store_true", help="首个失败即中止")
        sp.set_defaults(func=func)

    args = p.parse_args()
    RETRIES = args.retries if args.retries != 6 else RETRIES
    TIMEOUT = args.timeout if args.timeout != 60 else TIMEOUT
    VERBOSE = args.verbose or VERBOSE
    QUIET = args.quiet or QUIET
    TOKEN = args.token or TOKEN
    try:
        return args.func(args)
    except ValueError as e:
        log(f"✗ {e}")
        return 2
    except KeyboardInterrupt:
        log("\n中断")
        return 130


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
按"元素交换"方式随机打乱目录下所有文件。

元素 = (目录, stem)，stem 取文件名第一个点之前的部分。
  aa.bb.cc.wav.ogg  ->  stem = "aa",  ext = ".bb.cc.wav.ogg"
  a.wav             ->  stem = "a",   ext = ".wav"
  README            ->  stem = "README", ext = ""
  .gitignore        ->  stem = ".gitignore", ext = ""（隐藏文件特殊处理）

同一目录下 stem 相同的所有文件算一个元素，整体参与交换；
每个文件的 ext 跟随自己走，目标位置用目标元素的 stem。

用法：
    python shuffle_elements.py ./dataset
    python shuffle_elements.py ./dataset --dry-run
    python shuffle_elements.py ./dataset --allow-fixed
    python shuffle_elements.py ./dataset --seed 42
    python shuffle_elements.py ./dataset --undo
"""

import argparse
import json
import random
import secrets
import sys
from pathlib import Path

EXCLUDE_NAMES = {"_shuffle_mapping.json"}
TMP_PREFIX = ".__shuffle_tmp_"


# ---------- 名字切分 ----------
def split_name(name: str):
    """
    以第一个点为界切分：返回 (stem, ext)。
      - 隐藏文件（以点开头）：从第 2 个字符开始找点，避免把整名当扩展名。
      - 没有点：ext = ""。
    ext 保留开头的点，便于直接拼接。
    """
    start = 1 if name.startswith(".") else 0
    idx = name.find(".", start)
    if idx == -1:
        return name, ""
    return name[:idx], name[idx:]


# ---------- 收集 ----------
def collect_elements(root: Path):
    """返回 {(dir_str, stem_lower): {"stem": 原始stem, "files": [...]}}"""
    groups = {}
    for p in root.rglob("*"):
        if not p.is_file() or p.is_symlink():
            continue
        if p.name in EXCLUDE_NAMES or p.name.startswith(TMP_PREFIX):
            continue
        stem, _ = split_name(p.name)              # 改动：第一个点前作为 stem
        key = (str(p.parent), stem.lower())       # 大小写不敏感 FS 上安全
        entry = groups.setdefault(key, {"stem": stem, "files": []})
        entry["files"].append(p)
    return groups


# ---------- 排列 ----------
def _shuffle_list(n, rng):
    perm = list(range(n))
    rng.shuffle(perm)
    return perm


def _derange_list(n, rng):
    """无固定点排列。n<=1 时退化。"""
    if n <= 1:
        return list(range(n))
    while True:
        perm = list(range(n))
        rng.shuffle(perm)
        if all(perm[i] != i for i in range(n)):
            return perm


def plan_elements(groups, rng, allow_fixed):
    keys = sorted(groups.keys())
    n = len(keys)
    perm = _shuffle_list(n, rng) if allow_fixed else _derange_list(n, rng)
    plan = {}
    for i in range(n):
        if perm[i] == i:
            continue
        plan[keys[i]] = keys[perm[i]]
    return plan


def expand_to_files(groups, element_plan):
    """元素级计划 -> 文件级计划 {src_path: dst_path}"""
    mapping = {}
    for src_key, dst_key in element_plan.items():
        dst_dir = Path(dst_key[0])
        dst_stem = groups[dst_key]["stem"]        # 目标元素原始大小写
        for f in groups[src_key]["files"]:
            _, ext = split_name(f.name)           # 改动：完整"多段扩展名"
            dst = dst_dir / (dst_stem + ext)
            mapping[f] = dst
    return mapping


# ---------- 执行（两阶段重命名） ----------
def execute(mapping):
    staged = []
    for src, dst in mapping.items():
        if src == dst or not src.exists():
            continue
        while True:
            tmp = src.with_name(TMP_PREFIX + secrets.token_hex(10))
            if not tmp.exists():
                break
        src.rename(tmp)
        staged.append((tmp, dst))
    for tmp, dst in staged:
        tmp.rename(dst)


# ---------- 映射持久化 ----------
def save_mapping(mapping, root: Path, path: Path):
    data = [
        {"from": str(src.relative_to(root)),
         "to":   str(dst.relative_to(root))}
        for src, dst in mapping.items()
    ]
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)


def undo(root: Path, path: Path):
    with open(path, encoding="utf-8") as fp:
        data = json.load(fp)
    reverse = {root / item["to"]: root / item["from"] for item in data}
    execute(reverse)
    print(f"已按 {path.name} 还原 {len(reverse)} 个文件")


# ---------- 主流程 ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="只打印元素级计划")
    ap.add_argument("--seed", type=int, default=None, help="随机种子，可复现")
    ap.add_argument("--allow-fixed", action="store_true",
                    help="允许部分元素原地不动（默认强制全部换位置）")
    ap.add_argument("--undo", action="store_true",
                    help="根据 _shuffle_mapping.json 还原")
    args = ap.parse_args()

    root = args.root.resolve()
    if not root.is_dir():
        sys.exit(f"不是目录：{root}")

    map_path = root / "_shuffle_mapping.json"

    if args.undo:
        if not map_path.exists():
            sys.exit(f"找不到映射文件：{map_path}")
        undo(root, map_path)
        return

    groups = collect_elements(root)
    if len(groups) < 2:
        sys.exit(f"元素数 {len(groups)} < 2，无法打乱")

    rng = random.Random(args.seed)
    element_plan = plan_elements(groups, rng, args.allow_fixed)
    if not element_plan:
        print("没有可执行的交换（元素太少或 allow-fixed 全部原样）")
        return

    file_mapping = expand_to_files(groups, element_plan)

    if args.dry_run:
        print(f"共 {len(groups)} 个元素，{len(file_mapping)} 个文件")
        for src_key, dst_key in element_plan.items():
            src_stem = groups[src_key]["stem"]
            dst_stem = groups[dst_key]["stem"]
            print(f"[{src_key[0]}] {src_stem}  ->  [{dst_key[0]}] {dst_stem}")
        return

    save_mapping(file_mapping, root, map_path)
    execute(file_mapping)
    print(f"已交换 {len(element_plan)} 个元素 / {len(file_mapping)} 个文件")
    print(f"映射：{map_path}")
    print(f"还原：python {Path(__file__).name} {root} --undo")


if __name__ == "__main__":
    main()
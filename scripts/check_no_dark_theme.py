#!/usr/bin/env python3
"""Fail if a `prefers-color-scheme: dark` rule/query is added under apps/dashboard/static (#3059)."""
import argparse, pathlib, re, sys

PAT = re.compile(r"prefers-color-scheme\s*:\s*dark")


def scan(root: pathlib.Path):
    hits = []
    for p in root.rglob("*"):
        if p.suffix not in {".css", ".html", ".js", ".mjs"} or {"dist", "vendor", "node_modules"} & set(p.parts):
            continue
        for n, line in enumerate(p.read_text(errors="ignore").splitlines(), 1):
            if PAT.search(line):
                hits.append(f"{p}:{n}: {line.strip()}")
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="apps/dashboard/static")
    hits = scan(pathlib.Path(ap.parse_args().root))
    print("\n".join(hits) or "ok: no prefers-color-scheme: dark")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())

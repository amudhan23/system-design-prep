#!/usr/bin/env python3
"""Extract every ```mermaid block from the markdown files and render it to
diagrams/<section>/<file>-<n>.svg and .png using mermaid-cli (mmdc).

Usage:  python3 scripts/render_diagrams.py [--check]
  --check   only validate that every diagram compiles (no files written)

Requires: npm i -g @mermaid-js/mermaid-cli
"""
import re, sys, subprocess, tempfile, pathlib, shutil

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "diagrams"
CHECK = "--check" in sys.argv
BLOCK = re.compile(r"```mermaid\s*\n(.*?)```", re.S)

md_files = sorted(p for p in ROOT.rglob("*.md") if "diagrams" not in p.parts and "node_modules" not in p.parts)
failures, count = [], 0
for md in md_files:
    blocks = BLOCK.findall(md.read_text(encoding="utf-8"))
    if not blocks:
        continue
    section = md.parent.name if md.parent != ROOT else "root"
    stem = md.stem if md.stem != "README" else section
    dest = OUT / section
    for i, src in enumerate(blocks, 1):
        count += 1
        name = f"{stem}-{i}"
        with tempfile.TemporaryDirectory() as td:
            mmd = pathlib.Path(td) / f"{name}.mmd"
            mmd.write_text(src, encoding="utf-8")
            if CHECK:
                target = pathlib.Path(td) / f"{name}.svg"
                r = subprocess.run(["mmdc", "-i", str(mmd), "-o", str(target), "-q"], capture_output=True, text=True)
                if r.returncode != 0 or not target.exists():
                    failures.append((md.relative_to(ROOT), i, r.stderr.strip()[-400:]))
                continue
            dest.mkdir(parents=True, exist_ok=True)
            for ext, extra in (("svg", ["-b", "transparent"]), ("png", ["-b", "white", "-s", "2"])):
                target = dest / f"{name}.{ext}"
                r = subprocess.run(["mmdc", "-i", str(mmd), "-o", str(target), "-q", *extra], capture_output=True, text=True)
                if r.returncode != 0 or not target.exists():
                    failures.append((md.relative_to(ROOT), i, r.stderr.strip()[-400:]))
                    break
        print(f"{'ok ' if not failures or failures[-1][:2] != (md.relative_to(ROOT), i) else 'ERR'} {md.relative_to(ROOT)} #{i}")

print(f"\n{count} diagrams, {len(failures)} failures")
for f in failures:
    print("FAIL", *f)
sys.exit(1 if failures else 0)

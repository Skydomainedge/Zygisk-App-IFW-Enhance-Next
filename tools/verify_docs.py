#!/usr/bin/env python3
"""Verify bilingual docs separation (docs/zh vs docs/en) and check all relative Markdown links."""
from pathlib import Path
import re
import sys
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r'!?\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)')

ZH_DIR = ROOT / "docs/zh"
EN_DIR = ROOT / "docs/en"


def collect_active_docs() -> tuple[list[Path], list[str]]:
    errors: list[str] = []
    # Enforce strict language directory separation: no loose Markdown docs directly under docs/.
    if (ROOT / "docs").is_dir():
        for p in sorted((ROOT / "docs").glob("*.md")):
            errors.append(f"stray doc directly under docs/ (must live in docs/zh/ or docs/en/): {p.relative_to(ROOT)}")

    zh_docs = sorted(ZH_DIR.glob("*.md"))
    en_docs = sorted(EN_DIR.glob("*.md"))
    zh_names = {p.name for p in zh_docs}
    en_names = {p.name for p in en_docs}
    if not zh_names:
        errors.append("docs/zh/ contains no Markdown documents")
    if zh_names != en_names:
        missing_en = sorted(zh_names - en_names)
        missing_zh = sorted(en_names - zh_names)
        if missing_en:
            errors.append(f"missing English mirrors in docs/en/: {', '.join(missing_en)}")
        if missing_zh:
            errors.append(f"missing Chinese mirrors in docs/zh/: {', '.join(missing_zh)}")

    active = [
        ROOT / "README.md",
        ROOT / "README_EN.md",
        ROOT / "CHANGELOG.md",
        ROOT / "NEXT-GEN-ARCHITECTURE.md",
        ROOT / "THIRD_PARTY_NOTICES.md",
        ROOT / "zygisk-module/README.md",
        ROOT / "manager-app/README.md",
    ]
    active.extend(zh_docs)
    active.extend(en_docs)
    active.extend(sorted((ROOT / "contracts").glob("*.md")))
    return active, errors


def main() -> int:
    active_docs, errors = collect_active_docs()
    checked = 0
    anchors_checked = 0
    for doc in active_docs:
        if not doc.is_file():
            errors.append(f"missing expected active doc: {doc.relative_to(ROOT)}")
            continue
        text = doc.read_text(encoding="utf-8")
        # Strip fenced code blocks so code examples do not trigger false positives.
        cleaned = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
        anchor_ids = set(re.findall(r'<a\s+id="([^"]+)"', cleaned))
        for match in LINK_RE.finditer(cleaned):
            raw = match.group(1).strip()
            if not raw or raw.startswith(("http://", "https://", "mailto:", "file://")):
                continue
            if raw.startswith("#"):
                target_anchor = raw[1:]
                anchors_checked += 1
                if anchor_ids and target_anchor not in anchor_ids:
                    errors.append(f"{doc.relative_to(ROOT)} -> broken internal anchor: {raw}")
                continue
            target_part = unquote(raw.split("#", 1)[0])
            if not target_part:
                continue
            checked += 1
            resolved = (doc.parent / target_part).resolve()
            if not resolved.exists():
                errors.append(f"{doc.relative_to(ROOT)} -> broken link: {raw}")
    if errors:
        for err in errors:
            print("FAIL:", err, file=sys.stderr)
        return 1
    zh_count = len(list(ZH_DIR.glob("*.md")))
    en_count = len(list(EN_DIR.glob("*.md")))
    print(f"PASS docs check: {len(active_docs)} files ({zh_count} zh / {en_count} en mirrored), {checked} relative links + {anchors_checked} internal anchors verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

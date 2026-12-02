"""提示词加载器：模板随版本入库，不是配置项（06 §3）。

文件头四行 `version/updated/eval/owner`，空行后按 `## 小节名` 分段。
改模板 = 新建 `<name>_v<n+1>.md` + 跑评测 + 归档结论，不改本文件里的读取逻辑。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"

_HEADER_KEYS = ("version", "updated", "eval", "owner")
_SECTION = re.compile(r"^## ([a-z_]+)\s*$")


@dataclass(frozen=True, slots=True)
class Prompt:
    name: str
    version: int
    sections: dict[str, str]

    def section(self, key: str) -> str:
        return self.sections[key]


def _parse(name: str, text: str) -> Prompt:
    head, _, body = text.partition("\n\n")
    header: dict[str, str] = {}
    for line in head.splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() in _HEADER_KEYS:
            header[key.strip()] = value.strip()
    missing = [key for key in _HEADER_KEYS if not header.get(key)]
    if missing:
        raise ValueError(f"提示词 {name} 文件头缺少字段：{','.join(missing)}")

    sections: dict[str, str] = {}
    current: str | None = None
    buffer: list[str] = []
    for line in body.splitlines():
        matched = _SECTION.match(line)
        if matched:
            if current is not None:
                sections[current] = "\n".join(buffer).strip()
            current = matched.group(1)
            buffer = []
        elif current is not None:
            buffer.append(line)
    if current is not None:
        sections[current] = "\n".join(buffer).strip()
    if not sections:
        raise ValueError(f"提示词 {name} 没有任何 ## 小节")
    return Prompt(name=name, version=int(header["version"]), sections=sections)


@lru_cache(maxsize=8)
def load_prompt(name: str) -> Prompt:
    """name 形如 `answer_v1`；进程内缓存，测试用 load_prompt.cache_clear()。"""
    path = PROMPTS_DIR / f"{name}.md"
    return _parse(name, path.read_text(encoding="utf-8"))

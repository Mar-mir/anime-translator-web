#!/usr/bin/env python3
"""SRT subtitle parser."""
import re
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class SubtitleBlock:
    index: int
    timestamp: str
    text: str
    translation: str = ""
    translated: bool = False


def parse_srt(content: str) -> List[SubtitleBlock]:
    """Parse SRT content into a list of subtitle blocks."""
    blocks = []
    # Strip BOM
    content = content.replace('\ufeff', '')
    # Split blocks on blank lines
    raw_blocks = re.split(r'\n\s*\n', content.strip())

    for block in raw_blocks:
        lines = block.strip().split('\n')
        if len(lines) < 2:
            continue

        # Find the timestamp line
        ts_idx = -1
        for i, line in enumerate(lines):
            if '-->' in line:
                ts_idx = i
                break

        if ts_idx < 0:
            continue

        # Subtitle number is the line before the timestamp
        try:
            idx = int(lines[ts_idx - 1].strip())
        except (ValueError, IndexError):
            continue

        timestamp = lines[ts_idx].strip()
        text = '\n'.join(lines[ts_idx + 1:]).strip()

        if text:
            blocks.append(SubtitleBlock(
                index=idx,
                timestamp=timestamp,
                text=text
            ))

    return blocks


def blocks_to_srt(blocks: List[SubtitleBlock]) -> str:
    """Serialize subtitle blocks back to SRT."""
    parts = []
    for b in blocks:
        text = b.translation if b.translated else b.text
        parts.append(f"{b.index}\n{b.timestamp}\n{text}")
    return '\n\n'.join(parts) + '\n'


def batch_blocks(blocks: List[SubtitleBlock], batch_size: int = 20, context_lines: int = 5) -> List[dict]:
    """Group blocks into batches with context lines before and after."""
    batches = []
    total = len(blocks)

    for i in range(0, total, batch_size):
        start = max(0, i - context_lines)
        end = min(total, i + batch_size + context_lines)

        context_before = blocks[start:i]
        current = blocks[i:i + batch_size]
        context_after = blocks[i + batch_size:end]

        batches.append({
            'context_before': context_before,
            'current': current,
            'context_after': context_after,
            'batch_num': len(batches) + 1,
            'total_batches': (total + batch_size - 1) // batch_size
        })

    return batches


def extract_translation(response: str, batch_size: int) -> List[str]:
    """Extract one translation per line from the model response."""
    lines = [l.strip() for l in response.strip().split('\n') if l.strip()]

    # Ignore empty lines and strip leading numbering such as "1. translate"
    translations = []
    for line in lines:

        cleaned = re.sub(r'^\d+[\.\)]\s*', '', line)
        if cleaned:
            translations.append(cleaned)

    return translations

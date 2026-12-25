#!/usr/bin/env python3
"""SSA/ASS subtitle parser.

Designed to sit next to srt_parser.py:
- Only Dialogue text is translated.
- Timing (Start/End), style, layer and every header line stay untouched.
- Override tags such as {\\pos(...)} or {\\i1} are split off for translation
  and restored in place when the file is rebuilt.
"""
import re
from dataclasses import dataclass
from typing import List, Tuple

OVERRIDE_RE = re.compile(r"\{[^}]*\}")


@dataclass
class SubtitleBlock:
    index: int
    timestamp: str      # "Start --> End", used by the UI
    text: str           # tag-free text, the part sent to the translator
    translation: str = ""
    translated: bool = False
    # ASS-only fields, kept for an exact rebuild:
    start: str = ""
    end: str = ""
    style: str = "Default"
    name: str = ""
    margin_l: str = "0"
    margin_r: str = "0"
    margin_v: str = "0"
    effect: str = ""
    prefix_tags: str = ""   # leading tags such as {\\pos(400,570)}


def strip_tags(text: str) -> str:
    """Remove override tags so only translatable text remains."""
    return OVERRIDE_RE.sub("", text)


def extract_prefix_tags(text: str) -> Tuple[str, str]:
    """Split leading tags from the rest of the text. Returns (tags, rest)."""
    m = re.match(r"^((?:\{[^}]*\})+)(.*)$", text, re.DOTALL)
    if m:
        return m.group(1), m.group(2)
    return "", text


def parse_ass(content: str) -> Tuple[str, List[SubtitleBlock], str]:
    """Parse ASS/SSA content.

    Returns (header, blocks, format_line):
    - header: every line before the first Dialogue (styles, sections, Events)
    - blocks: Dialogue lines with non-empty Text only
    - format_line: the Format line of the Events section
    """
    content = content.replace('\ufeff', "")
    lines = content.split("\n")

    header_lines: List[str] = []
    blocks: List[SubtitleBlock] = []
    format_line = "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
    in_events = False
    found_first_dialogue = False
    idx = 0

    for line in lines:
        stripped = line.strip()

        if stripped.lower() == "[events]":
            in_events = True
            if not found_first_dialogue:
                header_lines.append(line)
            continue

        if in_events and stripped.lower().startswith("format:"):
            format_line = stripped
            if not found_first_dialogue:
                header_lines.append(line)
            continue

        if in_events and stripped.lower().startswith("dialogue:"):
            found_first_dialogue = True
            # Split on the first 9 commas; the remainder is Text (may contain commas).
            payload = stripped[len("dialogue:"):].strip()
            parts = payload.split(",", 9)
            if len(parts) < 10:
                continue
            layer, start, end, style, name, ml, mr, mv, effect, text = [p.strip() for p in parts]
            if not strip_tags(text).strip():
                continue  # empty line, nothing to translate
            idx += 1
            tags, clean = extract_prefix_tags(text)
            blocks.append(SubtitleBlock(
                index=idx,
                timestamp=f"{start} --> {end}",
                text=strip_tags(clean).replace("\\N", "\n").replace("\\n", "\n").strip(),
                start=start, end=end, style=style, name=name,
                margin_l=ml, margin_r=mr, margin_v=mv, effect=effect,
                prefix_tags=tags,
            ))
            continue

        if not found_first_dialogue:
            header_lines.append(line)

    header = "\n".join(header_lines).rstrip("\n")
    return header, blocks, format_line


def blocks_to_ass(header: str, blocks: List[SubtitleBlock]) -> str:
    """Rebuild an ASS file: timing and style come from the source, only Text is swapped."""
    out = [header, ""]
    for b in blocks:
        text = b.translation if b.translated else b.text
        # Convert newlines back to ASS escapes and reattach the leading tags.
        ass_text = b.prefix_tags + text.replace("\n", "\\N")
        out.append(
            f"Dialogue: 0,{b.start},{b.end},{b.style},{b.name},"
            f"{b.margin_l},{b.margin_r},{b.margin_v},{b.effect},{ass_text}"
        )
    return "\n".join(out) + "\n"


def is_ass_filename(filename: str) -> bool:
    fn = filename.lower()
    return fn.endswith(".ass") or fn.endswith(".ssa")

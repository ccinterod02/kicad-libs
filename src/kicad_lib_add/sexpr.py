from __future__ import annotations


def string_end(text: str, start: int) -> int:
    index = start + 1
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == '"':
            return index + 1
        index += 1
    raise ValueError("unterminated string in s-expression")


def list_end(text: str, start: int) -> int:
    depth = 0
    index = start
    while index < len(text):
        char = text[index]
        if char == '"':
            index = string_end(text, index)
            continue
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index + 1
        index += 1
    raise ValueError("unbalanced parentheses in s-expression")


def top_level_lists(text: str) -> list[str]:
    start = text.find("(")
    if start < 0:
        raise ValueError("no s-expression found")
    end = list_end(text, start) - 1
    lists = []
    index = start + 1
    while index < end:
        char = text[index]
        if char == '"':
            index = string_end(text, index)
        elif char == "(":
            close = list_end(text, index)
            lists.append(text[index:close])
            index = close
        else:
            index += 1
    return lists


def quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'

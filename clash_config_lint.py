#!/usr/bin/env python3
"""Check a Clash / Mihomo YAML config for broken references before import.

A broken proxy-group reference or a misplaced MATCH rule usually surfaces
only after the config is loaded into a client, where it fails silently or
routes traffic somewhere unexpected. This tool catches the common
structural mistakes offline, with no dependencies.

It intentionally parses only the YAML subset these configs use for the
sections it checks (top-level keys; ``proxies`` / ``proxy-groups`` list
items with name/type/server/port/proxies fields, in block or flow style;
``rules`` list items). It is not a general YAML parser and does not
validate proxy protocol options.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

BUILTIN_TARGETS = {
    "DIRECT", "REJECT", "REJECT-DROP", "PASS", "COMPATIBLE", "GLOBAL",
}
# Proxy types that legitimately have no server/port.
SERVERLESS_TYPES = {"direct", "reject", "reject-drop", "pass", "compatible", "dns"}
SECTIONS = {"proxies", "proxy-groups", "rules"}


@dataclass
class Finding:
    code: str
    severity: str
    line: int
    message: str


def unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def split_top_level(text: str) -> list[str]:
    """Split on commas that are not inside brackets or quotes."""
    parts, depth, quote, current = [], 0, None, []
    for ch in text:
        if quote:
            current.append(ch)
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
            current.append(ch)
        elif ch in "[{(":
            depth += 1
            current.append(ch)
        elif ch in "]})":
            depth -= 1
            current.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    if current:
        parts.append("".join(current).strip())
    return [p for p in parts if p != ""]


def parse_flow_list(value: str) -> list[str]:
    value = value.strip()
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        return [unquote(p) for p in split_top_level(inner)] if inner else []
    return [unquote(value)] if value else []


def parse_field(item: dict, text: str, line: int) -> bool:
    """Parse one ``key: value`` field into item. Returns True if it opens a
    block list (``proxies:`` with no inline value)."""
    match = re.match(r"^([\w-]+)\s*:\s*(.*)$", text)
    if not match:
        return False
    key, value = match.group(1), match.group(2).strip()
    if key == "proxies":
        if value:
            item["proxies"] = parse_flow_list(value)
            return False
        item.setdefault("proxies", [])
        return True
    item[key] = unquote(value)
    item.setdefault("_field_lines", {})[key] = line
    return False


def parse_flow_item(text: str, line: int) -> dict:
    """Parse ``{name: X, type: ss, proxies: [A, B]}`` style items."""
    item: dict = {"_line": line, "_field_lines": {}}
    inner = text.strip()[1:-1]
    for part in split_top_level(inner):
        parse_field(item, part, line)
    return item


def strip_comment(line: str) -> str:
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def parse_config(text: str) -> dict:
    config: dict = {"proxies": [], "proxy-groups": [], "rules": [],
                    "sections_seen": set()}
    section = None
    item = None
    item_indent = -1
    block_list_indent = None  # indent of the `proxies:` key opening a block list

    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = strip_comment(raw.expandtabs(2))
        stripped = line.strip()
        if not stripped:
            continue
        indent = len(line) - len(line.lstrip(" "))

        if indent == 0:
            match = re.match(r"^([\w-]+)\s*:(.*)$", stripped)
            section = match.group(1) if match else None
            if section in SECTIONS:
                config["sections_seen"].add(section)
            item = None
            block_list_indent = None
            continue

        if section not in SECTIONS:
            continue

        if stripped == "-" or stripped.startswith("- "):
            content = stripped[1:].strip()
            # Nested item of a block `proxies:` list inside a group.
            if (block_list_indent is not None and item is not None
                    and indent > block_list_indent):
                if content:
                    item.setdefault("proxies", []).append(unquote(content))
                continue
            block_list_indent = None
            item_indent = indent
            if section == "rules":
                config["rules"].append({"text": unquote(content), "line": lineno})
                item = None
            elif content.startswith("{"):
                item = parse_flow_item(content, lineno)
                config[section].append(item)
            else:
                item = {"_line": lineno, "_field_lines": {}}
                config[section].append(item)
                if content and parse_field(item, content, lineno):
                    block_list_indent = indent
            continue

        # A field line belonging to the current proxy / group item.
        if item is not None and section in ("proxies", "proxy-groups"):
            if block_list_indent is not None and indent <= block_list_indent:
                block_list_indent = None
            if parse_field(item, stripped, lineno):
                block_list_indent = indent

    return config


def check_duplicates(items: list[dict], kind: str, code: str,
                     findings: list[Finding]) -> dict[str, dict]:
    seen: dict[str, dict] = {}
    for item in items:
        name = item.get("name")
        if not name:
            continue
        if name in seen:
            findings.append(Finding(
                code, "error", item["_line"],
                f"Duplicate {kind} name '{name}' "
                f"(first defined on line {seen[name]['_line']})."))
        else:
            seen[name] = item
    return seen


def lint(text: str) -> list[Finding]:
    config = parse_config(text)
    findings: list[Finding] = []
    proxies, groups, rules = (config["proxies"], config["proxy-groups"],
                              config["rules"])

    proxy_by_name = check_duplicates(proxies, "proxy", "CCL001", findings)
    group_by_name = check_duplicates(groups, "proxy-group", "CCL002", findings)

    for proxy in proxies:
        label = proxy.get("name") or f"(unnamed proxy on line {proxy['_line']})"
        for field in ("name", "type"):
            if not proxy.get(field):
                findings.append(Finding(
                    "CCL003", "error", proxy["_line"],
                    f"Proxy {label} is missing '{field}'."))
        ptype = (proxy.get("type") or "").lower()
        if ptype and ptype not in SERVERLESS_TYPES:
            for field in ("server", "port"):
                if not proxy.get(field):
                    findings.append(Finding(
                        "CCL003", "error", proxy["_line"],
                        f"Proxy '{label}' is missing '{field}'."))
        port = proxy.get("port")
        if port:
            line = proxy.get("_field_lines", {}).get("port", proxy["_line"])
            if not str(port).isdigit():
                findings.append(Finding(
                    "CCL004", "error", line,
                    f"Proxy '{label}' has a non-numeric port '{port}'."))
            elif not 1 <= int(port) <= 65535:
                findings.append(Finding(
                    "CCL004", "error", line,
                    f"Proxy '{label}' port {port} is outside 1-65535."))

    if not groups:
        findings.append(Finding(
            "CCL005", "error", 0,
            "No proxy-groups defined; rules have nothing to route to."))

    known = set(proxy_by_name) | set(group_by_name) | BUILTIN_TARGETS
    for group in groups:
        label = group.get("name") or f"(unnamed group on line {group['_line']})"
        if not group.get("name"):
            findings.append(Finding(
                "CCL006", "error", group["_line"],
                "Proxy-group is missing 'name'."))
        members = group.get("proxies")
        if members is not None and len(members) == 0:
            findings.append(Finding(
                "CCL007", "error", group["_line"],
                f"Proxy-group '{label}' has an empty proxies list."))
        for member in members or []:
            if member not in known:
                findings.append(Finding(
                    "CCL008", "error", group["_line"],
                    f"Proxy-group '{label}' references unknown "
                    f"proxy/group '{member}'."))

    match_lines = []
    for index, rule in enumerate(rules):
        parts = split_top_level(rule["text"])
        if not parts:
            continue
        if parts[0].upper() == "MATCH":
            match_lines.append((index, rule["line"]))
            target = parts[1] if len(parts) > 1 else ""
        else:
            target = parts[-1]
            if target.lower() == "no-resolve" and len(parts) > 1:
                target = parts[-2]
        if target and target not in known:
            findings.append(Finding(
                "CCL009", "error", rule["line"],
                f"Rule '{rule['text']}' targets unknown group '{target}'."))

    if rules and not match_lines:
        findings.append(Finding(
            "CCL010", "error", rules[-1]["line"],
            "No MATCH rule; unmatched traffic has no explicit destination."))
    for index, line in match_lines:
        if index != len(rules) - 1:
            findings.append(Finding(
                "CCL011", "error", line,
                "MATCH rule is not the last rule; rules after it never run."))

    findings.sort(key=lambda f: (f.line, f.code))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Lint a Clash / Mihomo YAML config for broken references.")
    parser.add_argument("path", help="Config file to check")
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    args = parser.parse_args(argv)

    path = Path(args.path)
    if not path.is_file():
        print(f"error: no such file: {path}", file=sys.stderr)
        return 2
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"error: cannot read {path}: {exc}", file=sys.stderr)
        return 2

    findings = lint(text)
    errors = [f for f in findings if f.severity == "error"]

    if args.json:
        print(json.dumps({
            "file": str(path),
            "findings": [asdict(f) for f in findings],
            "verdict": "fail" if errors else "pass",
        }, ensure_ascii=False, indent=2))
    else:
        for f in findings:
            loc = f"line {f.line}" if f.line else "config"
            print(f"[{f.severity.upper()}] {f.code} {loc}: {f.message}")
        if errors:
            print(f"\n{len(errors)} error(s) in {path}. Fix before importing.")
        else:
            print(f"OK: no reference errors in {path}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())

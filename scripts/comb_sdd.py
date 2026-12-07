#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["PyYAML==6.0.3"]
# ///
"""Read-only preflight and bounded context packets for Markdown Comb tickets."""

import argparse
import hashlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import yaml


class PlanError(ValueError):
    """An input cannot be safely interpreted as a Comb plan."""


class HeaderLoader(yaml.BaseLoader):
    """Keep identifiers such as 01, 08 and ON exactly as written."""


def unique_mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if not isinstance(key, str) or key in result:
            raise PlanError(f"duplicate or invalid frontmatter key: {key!r}")
        result[key] = loader.construct_object(value_node)
    return result


HeaderLoader.add_constructor("tag:yaml.org,2002:map", unique_mapping)


def frontmatter(content, label):
    lines = content.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise PlanError(f"{label}: missing YAML frontmatter")
    end = lines.index("---", 1)
    data = yaml.load("\n".join(lines[1:end]), Loader=HeaderLoader)
    if not isinstance(data, dict):
        raise PlanError(f"{label}: expected a frontmatter mapping")
    return data


def string_list(value, label):
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise PlanError(f"{label}: expected a list of strings")
    if len(value) != len(set(value)):
        raise PlanError(f"{label}: duplicate item")
    return tuple(value)


def repo_path(raw):
    parts = raw.removesuffix("/").split("/")
    if any(p in ("", ".", "..") for p in parts) or re.search(r"[\\:*?\[\]{}\x00-\x1f]", raw):
        raise PlanError(f"expected a literal repository-relative path: {raw!r}")
    return PurePosixPath(*parts)


def read_local(root, raw):
    path = (root / repo_path(raw)).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise PlanError(f"file missing or outside root: {raw!r}")
    return path.read_text(encoding="utf-8")


@dataclass(frozen=True)
class Ticket:
    id: str
    status: str
    model: str
    gate: str
    deps: tuple
    writes: tuple
    refs: tuple
    text: str


def load_tickets(root):
    directory = root / "tickets"
    if not directory.is_dir():
        raise PlanError("tickets/ was not found")
    result = {}
    for path in sorted(directory.glob("*.md")):
        raw = read_local(root, path.relative_to(root).as_posix())
        meta = frontmatter(raw, path.name)
        key = meta.get("id", "")
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", key) or key in result:
            raise PlanError(f"{path.name}: invalid or duplicate id {key!r}")
        if meta.get("status") not in ("todo", "doing", "blocked", "done"):
            raise PlanError(f"{key}: invalid status")
        if meta.get("model") not in ("haiku", "sonnet", "opus", "local"):
            raise PlanError(f"{key}: invalid model")
        gate = meta.get("gate", "default")
        if not isinstance(gate, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", gate):
            raise PlanError(f"{key}: invalid gate")
        attempts = meta.get("max_attempts", "")
        if not isinstance(attempts, str) or not re.fullmatch(r"[1-9][0-9]*", attempts):
            raise PlanError(f"{key}: invalid max_attempts")
        writes = [repo_path(p) for p in string_list(meta.get("files"), f"{key}.files")]
        checks = re.search(r"^## Checks\b[^\n]*\n(.*?)(?=^## |\Z)", raw, re.M | re.S)
        if not checks or not re.search(r"^\s*\d+\.\s+`[^`\n]+`", checks[1], re.M):
            raise PlanError(f"{key}: expected at least one numbered command under Checks")
        result[key] = Ticket(key, meta["status"], meta["model"], gate,
                             string_list(meta.get("depends_on"), f"{key}.depends_on"),
                             tuple(writes), string_list(meta.get("spec_refs", []), f"{key}.spec_refs"), raw)
    if not result:
        raise PlanError("tickets/ contains no Markdown tickets")
    return result


def validate_graph(tickets):
    ancestors = {}
    visiting = set()

    def visit(key):
        if key in visiting:
            raise PlanError(f"dependency cycle through {key}")
        if key not in tickets:
            raise PlanError(f"unknown dependency {key!r}")
        if key not in ancestors:
            visiting.add(key)
            expanded = set()
            for parent in tickets[key].deps:
                expanded.add(parent)
                expanded.update(visit(parent))
            visiting.remove(key)
            ancestors[key] = expanded
        return ancestors[key]

    for key in tickets:
        visit(key)
    ordered = list(tickets.values())
    for index, first in enumerate(ordered):
        if first.status in ("doing", "done") and any(tickets[d].status != "done" for d in first.deps):
            raise PlanError(f"{first.id}: started before dependencies completed")
        for second in ordered[index + 1:]:
            if first.id in ancestors[second.id] or second.id in ancestors[first.id]:
                continue
            for a in first.writes:
                for b in second.writes:
                    if a == b or a in b.parents or b in a.parents:
                        raise PlanError(f"unordered writes collide: {first.id}:{a} and {second.id}:{b}")


def index_sections(content):
    """Read numbered H2 sections. Ignore heading-like text in fenced examples."""
    result = {}
    key = None
    fence = ""
    for line in content.splitlines():
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if marker:
            run, tail = marker.groups()
            if not fence:
                fence = run
            elif run.startswith(fence) and not tail.strip():
                fence = ""
        elif not fence and re.match(r"^ {0,3}#{1,2}(?:\s|$)", line):
            key = None
            match = re.match(r"^## ([A-Za-z][A-Za-z0-9_-]*[0-9])(?:\s|$)", line)
            if match:
                key = match[1]
                if key in result:
                    raise PlanError(f"duplicate section {key}")
                result[key] = []
        if key is not None and not re.fullmatch(r'<a id="[A-Za-z0-9_-]+"></a>', line):
            result[key].append(line)
    return {name: "\n".join(lines).strip() for name, lines in result.items()}


def read_sections(root, tickets):
    refs = sorted({ref for item in tickets.values() for ref in item.refs})
    if not refs:
        return {}
    product = frontmatter(read_local(root, "PRODUCT.md"), "PRODUCT.md")
    allowed = set(string_list(product.get("spec_files"), "PRODUCT.md spec_files"))
    cache, result = {}, {}
    for ref in refs:
        source, anchor, section = ref.partition("#")
        if not anchor or not section or source not in allowed or not source.endswith(".md"):
            raise PlanError(f"unapproved or malformed spec ref: {ref!r}")
        if source not in cache:
            cache[source] = index_sections(read_local(root, source))
        if section not in cache[source]:
            raise PlanError(f"unknown section: {ref}")
        result[ref] = cache[source][section]
    return result


def packet(ticket, sections, limit):
    chunks = [ticket.text.strip()]
    for ref in ticket.refs:
        excerpt = sections[ref]
        digest = hashlib.sha256(excerpt.encode("utf-8")).hexdigest()
        chunks.append(f"Source {ref} | sha256 {digest}\n\n{excerpt}")
    payload = "\n\n---\n\n".join(chunks) + "\n"
    size = len(payload.encode("utf-8"))
    if size > limit:
        raise PlanError(f"{ticket.id}: packet is {size} bytes, cap {limit}; narrow spec_refs")
    return payload


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path.cwd(), help="consumer repository, not the plugin directory")
    sub = cli.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="validate all tickets, dependencies, write sets and packets")
    check.add_argument("--max-bytes", type=int, default=32768)
    ready = sub.add_parser("ready", help="list unclaimed work for one explicitly selected gate")
    ready.add_argument("--gate", required=True)
    ready.add_argument("--slots", type=int, default=2)
    pack = sub.add_parser("packet", help="print one ticket with its canonical spec excerpts to stdout")
    pack.add_argument("id")
    pack.add_argument("--max-bytes", type=int, default=32768)
    args = cli.parse_args(argv)
    try:
        root = args.root.resolve(strict=True)
        tickets = load_tickets(root)
        validate_graph(tickets)
        sections = read_sections(root, tickets)
        if args.command == "check":
            sizes = [len(packet(t, sections, args.max_bytes).encode("utf-8")) for t in tickets.values()]
            print(f"{len(tickets)} tickets | {len(sections)} sections | largest packet {max(sizes)} bytes")
        elif args.command == "ready":
            if args.slots < 1 or args.gate not in {t.gate for t in tickets.values()}:
                raise PlanError("select a known gate and at least one slot")
            occupied = sum(t.status == "doing" for t in tickets.values())
            candidates = [t for t in tickets.values() if t.gate == args.gate and t.status == "todo"
                          and all(tickets[d].status == "done" for d in t.deps)]
            for t in sorted(candidates, key=lambda item: item.id)[:max(0, args.slots - occupied)]:
                print(f"{t.id} {t.model}")
        else:
            if args.id not in tickets:
                raise PlanError(f"unknown ticket {args.id!r}")
            sys.stdout.write(packet(tickets[args.id], sections, args.max_bytes))
    except (OSError, UnicodeError, yaml.YAMLError, PlanError) as exc:
        print(f"comb-sdd: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

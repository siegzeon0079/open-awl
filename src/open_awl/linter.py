"""Static PLC linter (OA001-OA006) with SARIF 2.1.0 export."""

from __future__ import annotations

from collections import defaultdict
import hashlib
import re
from typing import Any

from . import __version__
from .project import S7Project
from .symbols import SymbolTable, normalize_address
from .xref import _network_for_offset, _resolve_tag_and_address, _strip_scl_comments_and_strings

_HELP_URI = "https://github.com/siegzeon0079/open-awl#static-plc-linter"
_SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"

LINT_RULES: dict[str, dict[str, str]] = {
    "OA001": {
        "id": "OA001",
        "name": "DuplicateCoilWrite",
        "shortDescription": "Duplicate '=' coil write to the same bit or symbol.",
        "fullDescription": (
            "The same physical/memory bit or symbol is written by multiple '=' coil "
            "instructions across non-flagged blocks; only the last scan write takes effect."
        ),
        "defaultLevel": "error",
        "severity": "ERROR",
        "helpUri": _HELP_URI,
    },
    "OA002": {
        "id": "OA002",
        "name": "SetResetImbalance",
        "shortDescription": "Unpaired Set (S) or Reset (R) instruction on a bit operand.",
        "fullDescription": (
            "A bit operand is written with S (Set) without a matching R (Reset), "
            "or with R without a matching S, across non-flagged blocks."
        ),
        "defaultLevel": "warning",
        "severity": "WARNING",
        "helpUri": _HELP_URI,
    },
    "OA003": {
        "id": "OA003",
        "name": "DuplicateFbInstanceDb",
        "shortDescription": "Instance DB reused across multiple CALL FBx, DBy sites.",
        "fullDescription": (
            "The same instance data block (DBn) is assigned to multiple CALL FBx, DBy "
            "call sites in non-flagged blocks, causing state corruption between instances."
        ),
        "defaultLevel": "warning",
        "severity": "WARNING",
        "helpUri": _HELP_URI,
    },
    "OA004": {
        "id": "OA004",
        "name": "UnresolvedMc7Opcode",
        "shortDescription": "Undecoded MC7 opcode in a non-flagged user block.",
        "fullDescription": (
            "An MC7 bytecode instruction could not be decoded in a non-flagged user block. "
            "Review the raw hex word before migrating the block to TIA Portal."
        ),
        "defaultLevel": "note",
        "severity": "INFO",
        "helpUri": _HELP_URI,
    },
    "OA005": {
        "id": "OA005",
        "name": "SclCaseMissingElse",
        "shortDescription": "SCL CASE ... OF statement missing an ELSE branch.",
        "fullDescription": (
            "A CASE ... OF statement in a verbatim .scl source lacks an ELSE branch "
            "to handle unexpected selector values safely."
        ),
        "defaultLevel": "warning",
        "severity": "WARNING",
        "helpUri": _HELP_URI,
    },
    "OA006": {
        "id": "OA006",
        "name": "SclUnboundedLoop",
        "shortDescription": "SCL WHILE TRUE or REPEAT ... UNTIL FALSE loop without EXIT/RETURN.",
        "fullDescription": (
            "An unbounded loop in a verbatim .scl source lacks an EXIT or RETURN "
            "statement in its body, risking a PLC scan-cycle watchdog fault."
        ),
        "defaultLevel": "warning",
        "severity": "WARNING",
        "helpUri": _HELP_URI,
    },
}

_SEVERITY_TO_SARIF: dict[str, str] = {
    "ERROR": "error",
    "WARNING": "warning",
    "INFO": "note",
}

_CALL_FB_DB_RE = re.compile(
    r'^(?:"([^"]+)"|FB\s*(\d+))\s*,\s*(?:"([^"]+)"|DB\s*(\d+))$',
    re.IGNORECASE,
)

_SCL_TOKEN_RE = re.compile(
    r"\b(CASE|END_CASE|IF|END_IF|ELSE|WHILE|END_WHILE|REPEAT|UNTIL|EXIT|RETURN|TRUE|FALSE)\b",
    re.IGNORECASE,
)

_SKIP_BIT_PREFIXES = ("T ", "C ", "L ", "DIX", "LD ", "LW ", "LB ", "AR", "P#", "#")


def _make_finding(
    rule_id: str,
    block: str,
    block_id: str,
    network: str,
    line: int,
    symbol: str,
    message: str,
) -> dict[str, Any]:
    rule = LINT_RULES[rule_id]
    return {
        "rule_id": rule_id,
        "severity": rule["severity"],
        "block": block,
        "block_id": block_id,
        "network": network,
        "line": max(1, int(line)),
        "symbol": symbol,
        "message": message,
    }


def _resolve_instance_db(raw_fb: str | None, raw_fb_num: str | None, raw_db: str | None, raw_db_num: str | None, symbols: SymbolTable) -> tuple[str, str]:
    if raw_fb_num is not None:
        fb_ref = f"FB {int(raw_fb_num)}"
    else:
        entry = symbols.lookup_name(raw_fb or "")
        fb_ref = entry.symbol if (entry and entry.symbol) else (raw_fb or "")

    if raw_db_num is not None:
        db_addr = normalize_address(f"DB {int(raw_db_num)}")
        entry = symbols.lookup_address(db_addr)
        db_ref = entry.symbol if (entry and entry.symbol) else db_addr
    else:
        entry = symbols.lookup_name(raw_db or "")
        db_ref = entry.symbol if (entry and entry.symbol) else normalize_address(raw_db or "")
    return (fb_ref, db_ref)


def _lint_scl_source(filename: str, block_id: str, content: str) -> list[dict[str, Any]]:
    """Scan verbatim SCL source for OA005 (CASE missing ELSE) and OA006 (unbounded loops)."""
    findings: list[dict[str, Any]] = []
    cleaned = _strip_scl_comments_and_strings(content)

    # Tokenize keywords with their 1-based line numbers
    tokens: list[tuple[str, int]] = []
    for line_no, line in enumerate(cleaned.splitlines(), start=1):
        for match in _SCL_TOKEN_RE.finditer(line):
            tokens.append((match.group(1).upper(), line_no))

    # OA005: CASE ... OF missing ELSE (ignoring ELSE belonging to nested IF blocks)
    case_stack: list[dict[str, Any]] = []
    for tok, line_no in tokens:
        if tok == "CASE":
            case_stack.append({"line": line_no, "has_else": False, "if_depth": 0})
        elif tok == "IF" and case_stack:
            case_stack[-1]["if_depth"] += 1
        elif tok == "END_IF" and case_stack:
            if case_stack[-1]["if_depth"] > 0:
                case_stack[-1]["if_depth"] -= 1
        elif tok == "ELSE" and case_stack:
            if case_stack[-1]["if_depth"] == 0:
                case_stack[-1]["has_else"] = True
        elif tok == "END_CASE" and case_stack:
            frame = case_stack.pop()
            if not frame["has_else"]:
                findings.append(
                    _make_finding(
                        "OA005",
                        filename,
                        block_id,
                        "SCL",
                        frame["line"],
                        "",
                        f"CASE statement in {filename} (line {frame['line']}) is missing an ELSE branch.",
                    )
                )

    # OA006: WHILE TRUE ... END_WHILE or REPEAT ... UNTIL FALSE without EXIT/RETURN
    while_stack: list[dict[str, Any]] = []
    repeat_stack: list[dict[str, Any]] = []
    n = len(tokens)
    for idx, (tok, line_no) in enumerate(tokens):
        next_tok = tokens[idx + 1][0] if idx + 1 < n else ""
        if tok == "WHILE":
            while_stack.append(
                {"line": line_no, "is_true": next_tok == "TRUE", "has_exit": False}
            )
        elif tok == "REPEAT":
            repeat_stack.append({"line": line_no, "has_exit": False})
        elif tok in ("EXIT", "RETURN"):
            if while_stack:
                while_stack[-1]["has_exit"] = True
            if repeat_stack:
                repeat_stack[-1]["has_exit"] = True
        elif tok == "END_WHILE" and while_stack:
            frame = while_stack.pop()
            if frame["is_true"] and not frame["has_exit"]:
                findings.append(
                    _make_finding(
                        "OA006",
                        filename,
                        block_id,
                        "SCL",
                        frame["line"],
                        "",
                        f"WHILE TRUE loop in {filename} (line {frame['line']}) has no EXIT or RETURN.",
                    )
                )
        elif tok == "UNTIL" and repeat_stack:
            frame = repeat_stack.pop()
            if next_tok == "FALSE" and not frame["has_exit"]:
                findings.append(
                    _make_finding(
                        "OA006",
                        filename,
                        block_id,
                        "SCL",
                        frame["line"],
                        "",
                        f"REPEAT ... UNTIL FALSE loop in {filename} (line {frame['line']}) has no EXIT or RETURN.",
                    )
                )

    return findings


def lint_project(project: S7Project) -> list[dict[str, Any]]:
    """Run static lint rules OA001-OA006 on a loaded S7Project."""
    findings: list[dict[str, Any]] = []
    symbols = project.symbols

    coil_writes: dict[str, list[dict[str, Any]]] = defaultdict(list)
    set_sites: dict[str, list[dict[str, Any]]] = defaultdict(list)
    reset_sites: dict[str, list[dict[str, Any]]] = defaultdict(list)
    fb_instance_dbs: dict[str, list[dict[str, Any]]] = defaultdict(list)

    # Scan non-flagged user blocks only (skips S7-GRAPH and runtime FC 72)
    for blk in project.user_blocks:
        if not blk.disassembly:
            continue
        block_id = f"blk-{blk.filename_stem}"
        for inst_idx, inst in enumerate(blk.disassembly.instructions, start=1):
            net_idx = _network_for_offset(inst.offset, blk.network_lengths)
            net_label = f"NW {net_idx}"

            # OA004: Unresolved MC7 opcode in non-flagged user block
            if not inst.known:
                findings.append(
                    _make_finding(
                        "OA004",
                        blk.label,
                        block_id,
                        net_label,
                        inst_idx,
                        "",
                        f"Unresolved MC7 opcode {inst.raw.hex().upper()} at 0x{inst.offset:04X} in {blk.label}.",
                    )
                )
                continue

            mnem = inst.mnemonic.upper()
            operand = inst.operand.strip()
            if not operand:
                continue

            # OA003: CALL FBx, DBy instance DB tracking
            if mnem == "CALL":
                call_match = _CALL_FB_DB_RE.match(operand)
                if call_match:
                    fb_ref, db_ref = _resolve_instance_db(
                        call_match.group(1),
                        call_match.group(2),
                        call_match.group(3),
                        call_match.group(4),
                        symbols,
                    )
                    if db_ref:
                        fb_instance_dbs[db_ref].append(
                            {
                                "block": blk.label,
                                "block_id": block_id,
                                "network": net_label,
                                "line": inst_idx,
                                "fb": fb_ref,
                                "db": db_ref,
                            }
                        )
                continue

            if operand[0:1].isdigit() or operand.startswith(("-", "+")):
                continue
            if operand.upper().startswith(_SKIP_BIT_PREFIXES):
                continue

            if mnem in ("=", "S", "R"):
                tag, addr = _resolve_tag_and_address(operand, symbols)
                if not tag:
                    continue
                site = {
                    "block": blk.label,
                    "block_id": block_id,
                    "network": net_label,
                    "line": inst_idx,
                    "tag": tag,
                    "addr": addr,
                }
                if mnem == "=":
                    coil_writes[tag].append(site)
                elif mnem == "S":
                    set_sites[tag].append(site)
                elif mnem == "R":
                    reset_sites[tag].append(site)

    # Emit OA001 findings
    for tag in sorted(coil_writes):
        sites = coil_writes[tag]
        if len(sites) > 1:
            for site in sites:
                findings.append(
                    _make_finding(
                        "OA001",
                        site["block"],
                        site["block_id"],
                        site["network"],
                        site["line"],
                        tag,
                        f"Duplicate '=' coil write to '{tag}' ({site['addr']}); {len(sites)} total coil sites.",
                    )
                )

    # Emit OA002 findings
    for tag in sorted(set(set_sites) | set(reset_sites)):
        has_s = tag in set_sites
        has_r = tag in reset_sites
        if has_s and not has_r:
            for site in set_sites[tag]:
                findings.append(
                    _make_finding(
                        "OA002",
                        site["block"],
                        site["block_id"],
                        site["network"],
                        site["line"],
                        tag,
                        f"Bit '{tag}' ({site['addr']}) has Set (S) without a matching Reset (R).",
                    )
                )
        elif has_r and not has_s:
            for site in reset_sites[tag]:
                findings.append(
                    _make_finding(
                        "OA002",
                        site["block"],
                        site["block_id"],
                        site["network"],
                        site["line"],
                        tag,
                        f"Bit '{tag}' ({site['addr']}) has Reset (R) without a matching Set (S).",
                    )
                )

    # Emit OA003 findings
    for db_ref in sorted(fb_instance_dbs):
        sites = fb_instance_dbs[db_ref]
        if len(sites) > 1:
            for site in sites:
                findings.append(
                    _make_finding(
                        "OA003",
                        site["block"],
                        site["block_id"],
                        site["network"],
                        site["line"],
                        db_ref,
                        f"Instance DB '{db_ref}' reused across {len(sites)} CALL sites (here calling {site['fb']}).",
                    )
                )

    # Scan verbatim .scl sources for OA005 and OA006
    for src_idx, src in enumerate(project.verbatim_sources):
        if src.extension.lower() == ".scl":
            findings.extend(_lint_scl_source(src.filename, f"src-{src_idx}", src.content))

    return findings


def summarize_lint(findings: list[dict[str, Any]]) -> dict[str, Any]:
    """Return compact severity and per-rule counts for lint findings."""
    errors = sum(1 for f in findings if f["severity"] == "ERROR")
    warnings = sum(1 for f in findings if f["severity"] == "WARNING")
    info = sum(1 for f in findings if f["severity"] == "INFO")
    by_rule: dict[str, int] = {}
    for f in findings:
        rid = f["rule_id"]
        by_rule[rid] = by_rule.get(rid, 0) + 1
    return {
        "total": len(findings),
        "errors": errors,
        "warnings": warnings,
        "info": info,
        "by_rule": dict(sorted(by_rule.items())),
    }


def _sanitize_uri(uri: str) -> str:
    """Ensure SARIF artifactLocation.uri is relative and never leaks absolute local paths."""
    cleaned = uri.strip().replace("\\", "/")
    if not cleaned:
        return "project"
    # Strip Windows drive prefix (e.g. C:/...) or UNC/POSIX root
    is_abs = bool(re.match(r"^[A-Za-z]:/", cleaned)) or cleaned.startswith("/") or cleaned.startswith("//")
    if is_abs:
        return cleaned.rsplit("/", 1)[-1] or "project"
    return cleaned.lstrip("./") or "project"


def format_lint_markdown(findings: list[dict[str, Any]], project_name: str) -> str:
    """Render lint findings as a clean Markdown report."""
    summary = summarize_lint(findings)
    lines = [
        f"# Lint Report: {project_name}",
        "",
        f"- **Total findings:** {summary['total']}",
        f"- **Errors / Warnings / Info:** {summary['errors']} / {summary['warnings']} / {summary['info']}",
        "",
    ]
    if not findings:
        lines.append("No lint issues detected.")
        return "\n".join(lines) + "\n"

    lines.append("| Rule | Severity | Block | Network | Line | Symbol | Message |")
    lines.append("| --- | --- | --- | --- | ---: | --- | --- |")
    for f in findings:
        sym = f"`{f['symbol']}`" if f["symbol"] else "-"
        lines.append(
            f"| `{f['rule_id']}` | {f['severity']} | {f['block']} | {f['network']} "
            f"| {f['line']} | {sym} | {f['message']} |"
        )
    return "\n".join(lines) + "\n"


def format_lint_sarif(
    findings: list[dict[str, Any]],
    *,
    source_uri: str = "project",
    tool_version: str | None = None,
) -> dict[str, Any]:
    """Produce a valid SARIF 2.1.0 dict from lint findings with sanitized URIs."""
    safe_default_uri = _sanitize_uri(source_uri)
    rules_list = [
        {
            "id": rule["id"],
            "name": rule["name"],
            "shortDescription": {"text": rule["shortDescription"]},
            "fullDescription": {"text": rule["fullDescription"]},
            "defaultConfiguration": {"level": rule["defaultLevel"]},
            "helpUri": rule["helpUri"],
        }
        for rule in LINT_RULES.values()
    ]

    results: list[dict[str, Any]] = []
    for f in findings:
        block_name = str(f.get("block", "")).strip()
        if block_name.lower().endswith((".scl", ".awl")):
            artifact_uri = _sanitize_uri(block_name)
        else:
            artifact_uri = safe_default_uri
        line_no = max(1, int(f.get("line", 1)))
        fp_src = f"{f['rule_id']}|{block_name}|{f.get('network', '')}|{line_no}|{f.get('symbol', '')}|{f['message']}"
        fp_hash = hashlib.sha256(fp_src.encode("utf-8")).hexdigest()[:32]
        results.append(
            {
                "ruleId": f["rule_id"],
                "level": _SEVERITY_TO_SARIF.get(f["severity"], "note"),
                "message": {"text": f["message"]},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": artifact_uri},
                            "region": {"startLine": line_no},
                        }
                    }
                ],
                "partialFingerprints": {
                    "primaryLocationLineHash": fp_hash,
                },
            }
        )

    return {
        "$schema": _SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "open-awl",
                        "version": tool_version or __version__,
                        "informationUri": "https://github.com/siegzeon0079/open-awl",
                        "rules": rules_list,
                    }
                },
                "results": results,
            }
        ],
    }

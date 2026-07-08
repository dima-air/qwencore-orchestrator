"""
@file: robin_parser.py
@description: Парсинг экспорта Robin (.itrobot C#-подобный и .rfs XML) — логика согласована с MCP mcp-robin-converter.
@dependencies: re, xml.etree.ElementTree
@created: 2026-04-09
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from io import BytesIO
from typing import Literal


@dataclass
class RobinVariable:
    name: str
    type: str
    default_value: str
    description: str = ""


@dataclass
class MainFlowStep:
    type: str
    label: str
    action_guid: str
    raw_snippet: str


@dataclass
class SharpcodeBlock:
    index: int
    patterns: list[str]
    urls: list[str]
    parameters_hint: list[str]
    preview: str


@dataclass
class ApiCallSummary:
    method: str
    url_pattern: str
    purpose: str


@dataclass
class BrowserActionHint:
    type: str
    xpath: str
    text_hint: str


@dataclass
class ParseItrobotResult:
    variables: list[RobinVariable]
    main_flow: list[MainFlowStep]
    sharpcode_blocks: list[SharpcodeBlock]
    api_calls: list[ApiCallSummary]
    excel_mapping: dict[str, str]
    report_templates_used: list[int]
    security_findings: list[str]
    robot_type: Literal["browser", "api", "mixed"]
    browser_actions: list[BrowserActionHint]


@dataclass
class RfsVariable:
    guid: str
    name: str
    robin_type: str
    value: str


@dataclass
class RfsAction:
    type: str
    name: str
    guid: str
    exclude: bool
    properties: dict[str, str]
    children: list[RfsAction] = field(default_factory=list)


@dataclass
class ParseRfsResult:
    variables: list[RfsVariable]
    actions: list[RfsAction]
    """Плоский список типов узлов (для оценки покрытия)."""
    flat_action_types: list[str]


URL_RE = re.compile(
    r"https?://[^\s\"'<>]+|/service/v\d/[^\s\"'<>]+|reportTemplates/\d+/[^\s\"'<>]+",
    re.IGNORECASE,
)
REPORT_TEMPLATE_RE = re.compile(r"reportTemplates/(\d+)", re.IGNORECASE)


def _extract_block(source: str, start_idx: int) -> tuple[str, int] | None:
    open_idx = source.find("{", start_idx)
    if open_idx < 0:
        return None
    depth = 0
    i = open_idx
    while i < len(source):
        c = source[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return source[open_idx + 1 : i], i + 1
        i += 1
    return None


def _detect_patterns(text: str) -> list[str]:
    p: list[str] = []
    t = text.lower()
    checks: list[tuple[str, str]] = [
        ("md5", "md5_sign"),
        ("customloginformaction", "web_login"),
        ("uploadfileaction", "upload_file"),
        ("importcourseaction", "import_course"),
        ("contentsectionlist", "grid_content_section"),
        ("include(", "include"),
        ("save(", "save"),
        (".get(", "api_get"),
        (".post(", "api_post"),
        (".put(", "api_put"),
        (".delete(", "api_delete"),
    ]
    for needle, name in checks:
        if needle in t:
            p.append(name)
    return list(dict.fromkeys(p))


def _extract_urls(text: str) -> list[str]:
    m = URL_RE.findall(text)
    out: list[str] = []
    for u in m:
        u = re.sub(r"[,;).]+$", "", u)
        if u not in out:
            out.append(u)
    return out


def _excel_column_refs(text: str) -> dict[str, str]:
    m: dict[str, str] = {}
    re_cell = re.compile(
        r'GetTextCell\s*\(\s*"[^"]*"\s*,\s*\$?@"COL(\d+)"\s*\)',
        re.IGNORECASE,
    )
    for match in re_cell.finditer(text):
        col = match.group(1)
        before = text[max(0, match.start() - 80) : match.start()]
        assign = re.search(r"(\w+)\s*=\s*$", before)
        var_name = assign.group(1) if assign else f"col_{col}"
        m[f"COL{col}"] = var_name
    return m


def _security_scan(source: str) -> list[str]:
    lines = source.splitlines()
    out: list[str] = []
    bad = re.compile(
        r"(secretkey|SecretKey|password\s*=\s*\"[^\"]{3,}\"|appid\s*=\s*\"[^\"]+\"\s*;\s*[\s\S]{0,120}secret)",
        re.IGNORECASE,
    )
    for i, ln in enumerate(lines):
        if bad.search(ln) and not ln.strip().startswith("//"):
            out.append(f"L{i + 1}: {ln.strip()[:200]}")
    return out[:80]


def _parse_variables(source: str) -> list[RobinVariable]:
    vars_out: list[RobinVariable] = []
    prop_re = re.compile(
        r"(?:public|private)\s+(string|decimal|bool|DateTime|int|long|double)\s+(\w+)\s*\{\s*get",
        re.IGNORECASE,
    )
    for m in prop_re.finditer(source):
        typ = m.group(1)
        name = m.group(2)
        before = source[: m.start()]
        def_m = re.search(
            rf"(?:string|decimal|bool|DateTime|int|long|double)\s+_a_{re.escape(name)}\s*=\s*@?\"([^\"]*)\"",
            before,
            re.IGNORECASE | re.DOTALL,
        )
        vars_out.append(
            RobinVariable(name=name, type=typ or "string", default_value=def_m.group(1) if def_m else "")
        )
    return vars_out


def _parse_main_flow(main_body: str) -> list[MainFlowStep]:
    steps: list[MainFlowStep] = []
    guid_re = re.compile(r'ActionGuid\s*\(\s*"([a-f0-9-]{36})"\s*,\s*([^;]+);', re.IGNORECASE)
    for m in guid_re.finditer(main_body):
        guid = m.group(1)
        rest = m.group(2).strip()
        label = rest
        if rest.startswith('@\"'):
            end = rest.find('"', 2)
            label = rest[2:end].replace('""', '"') if end > 0 else rest
        elif rest.startswith('"'):
            end = rest.find('"', 1)
            label = rest[1:end] if end > 0 else rest
        step_type = "step"
        before = main_body[max(0, m.start() - 200) : m.start()]
        if re.search(r"\bif\s*\([^)]*\)\s*\{[^}]*$", before, re.IGNORECASE) or re.search(
            r"\bif\s*\(", before[-80:]
        ):
            step_type = "if_context"
        if re.search(r"\bwhile\s*\(", before[-100:], re.IGNORECASE):
            step_type = "while_context"
        if re.search(r"\bforeach\s*\(", before[-100:], re.IGNORECASE):
            step_type = "foreach_context"
        steps.append(
            MainFlowStep(
                type=step_type,
                label=label[:500],
                action_guid=guid,
                raw_snippet=m.group(0)[:300],
            )
        )
    return steps


def _parse_sharp_blocks(source: str) -> list[SharpcodeBlock]:
    blocks: list[SharpcodeBlock] = []
    re_void = re.compile(r"\bvoid\s+sharpcode(\d+)\s*\(\s*\)\s*", re.IGNORECASE)
    for m in re_void.finditer(source):
        idx = int(m.group(1))
        blk = _extract_block(source, m.start())
        if not blk:
            continue
        body, _end = blk
        pats = _detect_patterns(body)
        urls = _extract_urls(body)
        ph_m = re.findall(r"\bnew\s+NameValueCollection\b|\bMultipartFormDataContent\b", body, re.IGNORECASE)
        blocks.append(
            SharpcodeBlock(
                index=idx,
                patterns=pats,
                urls=urls,
                parameters_hint=ph_m,
                preview=re.sub(r"\s+", " ", body).strip()[:400],
            )
        )
    blocks.sort(key=lambda b: b.index)
    return blocks


def _collect_api_calls(source: str, sharps: list[SharpcodeBlock]) -> list[ApiCallSummary]:
    seen: dict[str, ApiCallSummary] = {}
    all_t = "\n".join([source] + [s.preview for s in sharps])

    def add(method: str, url: str, purpose: str) -> None:
        key = f"{method} {url}"
        if key not in seen:
            seen[key] = ApiCallSummary(method=method, url_pattern=url, purpose=purpose)

    service_re = re.compile(r'(GET|POST|PUT|DELETE)\s+[`"\']?([/`][^`"\'\s]+[`"\']?)', re.IGNORECASE)
    for m in service_re.finditer(all_t):
        add(m.group(1).upper(), m.group(2).replace("`", "").replace("'", "").replace('"', ""), "service")
    for u in _extract_urls(source):
        if "reportTemplates" in u:
            add("GET", u.split("?")[0] or u, "report")
    return list(seen.values())[:200]


def _unescape_csharp_verbatim(s: str) -> str:
    return s.replace('""', '"')


def _verbatim_strings(line: str) -> list[str]:
    out: list[str] = []
    for m in re.finditer(r'\$@"((?:[^"]|"")*)"', line):
        out.append(_unescape_csharp_verbatim(m.group(1) or ""))
    return out


def _looks_like_xpath(s: str) -> bool:
    return "//" in s or "@id=" in s or "]/" in s


def _extract_browser_actions(source: str) -> list[BrowserActionHint]:
    hints: list[BrowserActionHint] = []
    web_re = re.compile(r"Web\.(\w+)\s*\(")
    for line in source.splitlines():
        wm = web_re.search(line)
        if not wm:
            continue
        kind = wm.group(1)
        strs = _verbatim_strings(line)
        if not strs:
            continue
        if kind == "Navigate":
            url = strs[0] if strs else ""
            hints.append(BrowserActionHint(type="Web.Navigate", xpath="", text_hint=url[:500]))
            continue
        xpath = next((s for s in strs if _looks_like_xpath(s)), strs[0])
        text_hint = ""
        if kind == "SetText" and len(strs) >= 2:
            text_hint = next((s for s in strs if s != xpath), "") or ""
        hints.append(
            BrowserActionHint(
                type=f"Web.{kind}",
                xpath=xpath[:2000],
                text_hint=(text_hint or "")[:200],
            )
        )
    return hints[:500]


def _detect_robot_type(
    source: str,
    browser_actions: list[BrowserActionHint],
    api_patterns: list[str],
) -> Literal["browser", "api", "mixed"]:
    webish = len(browser_actions) > 0 or bool(re.search(r"\bWeb\.\w+\s*\(", source, re.IGNORECASE))
    apiish = any(
        p in ("api_get", "api_post", "api_put", "api_delete", "md5_sign") for p in api_patterns
    ) or bool(re.search(r"/service/v\d/", source, re.IGNORECASE))
    if webish and apiish:
        return "mixed"
    if webish:
        return "browser"
    return "api"


def _report_template_ids(source: str) -> list[int]:
    ids: list[int] = []
    for m in REPORT_TEMPLATE_RE.finditer(source):
        ids.append(int(m.group(1)))
    return sorted(set(ids))


def parse_itrobot(source: str) -> ParseItrobotResult:
    """Разбор текста .itrobot (логика близка к ``parseItrobotFile`` в MCP)."""
    variables = _parse_variables(source)
    main_idx = source.find("public void Main(")
    if main_idx < 0:
        main_idx = source.find("public void Main (")
    if main_idx < 0:
        main_idx = source.find("void Main(")
    main_body = ""
    if main_idx >= 0:
        blk = _extract_block(source, main_idx)
        if blk:
            main_body, _ = blk
    main_flow = _parse_main_flow(main_body)
    sharpcode_blocks = _parse_sharp_blocks(source)
    pattern_union: list[str] = []
    for s in sharpcode_blocks:
        pattern_union.extend(s.patterns)
    pattern_union = list(dict.fromkeys(pattern_union))
    api_calls = _collect_api_calls(source, sharpcode_blocks)
    excel_mapping = _excel_column_refs(source)
    report_templates_used = _report_template_ids(source)
    security_findings = _security_scan(source)
    browser_actions = _extract_browser_actions(source)
    robot_type = _detect_robot_type(source, browser_actions, pattern_union)

    return ParseItrobotResult(
        variables=variables,
        main_flow=main_flow,
        sharpcode_blocks=sharpcode_blocks,
        api_calls=api_calls,
        excel_mapping=excel_mapping,
        report_templates_used=report_templates_used,
        security_findings=security_findings,
        robot_type=robot_type,
        browser_actions=browser_actions,
    )


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _text_val(el: ET.Element | None) -> str:
    if el is None:
        return ""
    if el.text and el.text.strip():
        return el.text.strip()
    return ""


def _flatten_properties(props_el: ET.Element | None) -> dict[str, str]:
    out: dict[str, str] = {}
    if props_el is None:
        return out
    for child in list(props_el):
        t = _local_tag(child.tag)
        if t == "#text" or t.startswith("#"):
            continue
        v = (child.text or "").strip()
        if len(child) > 0:
            inner = "".join(child.itertext()).strip()
            if inner:
                v = inner
        if v:
            out[t] = v
    return out


def _is_action_tag(tag: str) -> bool:
    return "." in tag and not tag.startswith("#")


def _parse_rfs_variables(robot: ET.Element) -> list[RfsVariable]:
    vars_out: list[RfsVariable] = []
    for section in robot:
        if _local_tag(section.tag) != "Variables":
            continue
        for list_el in section:
            if _local_tag(list_el.tag) != "List":
                continue
            for item in list_el:
                it = _local_tag(item.tag)
                if it == "List":
                    continue
                guid = item.attrib.get("GUID", "")
                name = item.attrib.get("Name", "")
                value = ""
                for ch in item:
                    if _local_tag(ch.tag) == "Value":
                        value = "".join(ch.itertext()).strip()
                        break
                vars_out.append(RfsVariable(guid=guid, name=name, robin_type=it, value=value))
    return vars_out


def _parse_action_node(tag: str, body: ET.Element) -> RfsAction | None:
    exclude = body.attrib.get("Exclude", "false").lower() == "true"
    guid = body.attrib.get("GUID", "")
    name = body.attrib.get("Name", "")
    props_el = None
    for ch in body:
        if _local_tag(ch.tag) == "Properties":
            props_el = ch
            break
    props = _flatten_properties(props_el)
    children: list[RfsAction] = []
    for ch in body:
        lt = _local_tag(ch.tag)
        if lt == "List":
            for item in ch:
                itag = _local_tag(item.tag)
                if _is_action_tag(itag):
                    sub = _parse_action_node(itag, item)
                    if sub:
                        children.append(sub)
    if not _is_action_tag(tag):
        return None
    return RfsAction(
        type=tag,
        name=name,
        guid=guid,
        exclude=exclude,
        properties=props,
        children=children,
    )


def _find_root_actions(robot: ET.Element) -> list[RfsAction]:
    schema = None
    for ch in robot:
        if _local_tag(ch.tag) == "Schema":
            schema = ch
            break
    if schema is None:
        return []
    seq_el = None
    for ch in schema:
        lt = _local_tag(ch.tag)
        if "Sequence" in lt:
            seq_el = ch
            break
    if seq_el is None:
        return []
    lst = None
    for ch in seq_el:
        if _local_tag(ch.tag) == "List":
            lst = ch
            break
    if lst is None:
        return []
    out: list[RfsAction] = []
    for item in lst:
        itag = _local_tag(item.tag)
        if _is_action_tag(itag):
            node = _parse_action_node(itag, item)
            if node:
                out.append(node)
    return out


def _collect_flat_types(actions: list[RfsAction], sink: list[str]) -> None:
    for a in actions:
        sink.append(a.type)
        _collect_flat_types(a.children, sink)


def collect_rfs_web_actions(actions: list[RfsAction]) -> list[RfsAction]:
    """Рекурсивно собирает узлы с типом ``Web.*``."""
    out: list[RfsAction] = []
    for a in actions:
        if a.type.startswith("Web."):
            out.append(a)
        out.extend(collect_rfs_web_actions(a.children))
    return out


def parse_rfs(source: str) -> ParseRfsResult:
    """Разбор XML .rfs (корень ``Robot``)."""
    try:
        root = ET.parse(BytesIO(source.encode("utf-8"))).getroot()
    except ET.ParseError as e:
        raise ValueError(f"Некорректный XML .rfs: {e}") from e
    if _local_tag(root.tag) != "Robot":
        raise ValueError("Некорректный .rfs: ожидается корень Robot")
    variables = _parse_rfs_variables(root)
    actions = _find_root_actions(root)
    flat: list[str] = []
    _collect_flat_types(actions, flat)
    return ParseRfsResult(variables=variables, actions=actions, flat_action_types=flat)

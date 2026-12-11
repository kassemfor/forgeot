"""Module 8 & 9: Architecture Designer, DSL/Mermaid Sync, Decomposition, and Approved Python Scaffold Generation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..python_studio.service import write_workspace_file

HIERARCHY_LEVELS = [
    "programme",
    "project",
    "system",
    "subsystem",
    "component",
    "module",
    "epic",
    "story",
    "task",
    "subtask",
]


def synthesize_dsl_and_mermaid(
    name: str,
    diagram_type: str,
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
) -> tuple[str, str]:
    """Generate clean Structurizr-style DSL and strict Mermaid syntax from diagram nodes/edges."""
    dsl_lines = [f'workspace "{name}" {{', "  model {"]
    for n in nodes:
        nid = str(n.get("id", "node")).replace("-", "_")
        label = str(n.get("label", nid)).replace('"', "'")
        tech = str(n.get("technology", "Python/FastAPI")).replace('"', "'")
        kind = str(n.get("kind", "component"))
        dsl_lines.append(f'    {nid} = {kind} "{label}" "" "{tech}"')
    for e in edges:
        src = str(e.get("source", "")).replace("-", "_")
        dst = str(e.get("target", "")).replace("-", "_")
        lbl = str(e.get("label", "uses")).replace('"', "'")
        if src and dst:
            dsl_lines.append(f'    {src} -> {dst} "{lbl}"')
    dsl_lines.extend(["  }", "}"])

    if diagram_type == "uml_sequence":
        m_lines = ["sequenceDiagram"]
        for e in edges:
            src = str(e.get("source", "A"))
            dst = str(e.get("target", "B"))
            lbl = str(e.get("label", "call"))
            m_lines.append(f"  {src}->>{dst}: {lbl}")
    elif diagram_type == "uml_class":
        m_lines = ["classDiagram"]
        for n in nodes:
            cid = str(n.get("id", "ClassA")).replace("-", "_")
            m_lines.append(f"  class {cid} {{")
            m_lines.append(f"    +{n.get('technology', 'str')} interface")
            m_lines.append("  }")
        for e in edges:
            m_lines.append(f"  {str(e.get('source')).replace('-', '_')} --> {str(e.get('target')).replace('-', '_')} : {e.get('label', 'uses')}")
    else:
        m_lines = ["flowchart LR"]
        for n in nodes:
            nid = str(n.get("id", "n")).replace("-", "_")
            lbl = str(n.get("label", nid)).replace('"', "'")
            tech = str(n.get("technology", "")).replace('"', "'")
            txt = f"{lbl} ({tech})" if tech else lbl
            m_lines.append(f'  {nid}["{txt}"]')
        for e in edges:
            src = str(e.get("source", "")).replace("-", "_")
            dst = str(e.get("target", "")).replace("-", "_")
            lbl = str(e.get("label", "communicates")).replace('"', "'")
            if src and dst:
                m_lines.append(f'  {src} -->|"{lbl}"| {dst}')

    return "\n".join(dsl_lines), "\n".join(m_lines)


def preview_component_scaffold(
    package_name: str,
    components: list[dict[str, Any]],
) -> dict[str, str]:
    """Generate deterministic, executable Python package scaffolding from approved architecture components."""
    pkg = "".join(c if c.isalnum() or c == "_" else "_" for c in package_name.lower()).strip("_") or "forgeot_app"
    files: dict[str, str] = {}

    files["pyproject.toml"] = (
        f'[project]\nname = "{pkg}"\nversion = "0.1.0"\n'
        'requires-python = ">=3.12"\ndependencies = ["pymodbus>=3.16.3", "pydantic>=2.10.0"]\n'
    )
    files[f"src/{pkg}/__init__.py"] = f'"""Generated ForgeOT package: {pkg}."""\n'

    comp_docs = [f"# {pkg} Architecture Implementation\n\nGenerated from approved ForgeOT Architecture Components.\n"]
    for comp in components:
        cname = "".join(c if c.isalnum() or c == "_" else "_" for c in comp["name"].lower()).strip("_")
        cls_name = "".join(part.capitalize() for part in cname.split("_")) or "Component"
        purpose = comp.get("business_purpose", "")
        resp = comp.get("technical_responsibility", "")
        inputs = comp.get("inputs", [])
        outputs = comp.get("outputs", [])
        contract = comp.get("data_contracts", {"type": "object", "properties": {"value": {"type": "number"}}})

        comp_docs.append(f"## {comp.get('code', cname)}: {comp['name']}\n- **Purpose**: {purpose}\n- **Responsibility**: {resp}\n")

        files[f"contracts/{cname}.schema.json"] = json.dumps(contract, indent=2)
        files[f"src/{pkg}/{cname}.py"] = f'''"""Component {comp.get("code", cname)}: {comp["name"]}."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any
from pydantic import BaseModel


class {cls_name}Input(BaseModel):
    payload: dict[str, Any] = {{}}
    # Expected inputs: {inputs}


class {cls_name}Output(BaseModel):
    status: str = "ok"
    data: dict[str, Any] = {{}}
    # Expected outputs: {outputs}


class {cls_name}Interface(ABC):
    """Contract interface derived from approved ForgeOT architecture."""

    @abstractmethod
    def execute(self, request: {cls_name}Input) -> {cls_name}Output: ...


class {cls_name}Service({cls_name}Interface):
    """Concrete baseline service for {comp["name"]}."""

    def execute(self, request: {cls_name}Input) -> {cls_name}Output:
        return {cls_name}Output(status="ok", data={{"processed_keys": sorted(request.payload.keys())}})
'''
        files[f"tests/test_{cname}.py"] = f'''"""Automated test scaffold for component {comp.get("code", cname)}."""

from src.{pkg}.{cname} import {cls_name}Input, {cls_name}Service


def test_{cname}_contract() -> None:
    svc = {cls_name}Service()
    out = svc.execute({cls_name}Input(payload={{"sensor": 42.0}}))
    assert out.status == "ok"
    assert "sensor" in out.data["processed_keys"]
'''

    files["README.md"] = "\n".join(comp_docs)
    return files


def apply_approved_scaffold(workspace_path: str, files: dict[str, str]) -> list[str]:
    """Write human-approved scaffold files into the Python Studio workspace."""
    written: list[str] = []
    for rel, content in files.items():
        write_workspace_file(workspace_path, rel, content)
        written.append(rel)
    return written

"""design.md names its parallelism seams so agent-TDD can slice into disjoint-file slices."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = (ROOT / "references" / "artifact-templates.md").read_text()
SKILL = (ROOT / "skills" / "design-author" / "SKILL.md").read_text()


def _design_template():
    return TEMPLATE[TEMPLATE.index("## `design/design.md`"):]


def test_template_has_parallelism_seams_between_touchpoints_and_contracts():
    t = _design_template()
    a = t.index("## Architecture Or Code Touchpoints")
    b = t.index("## Parallelism Seams")
    c = t.index("## Data Contracts And Interfaces")
    assert a < b < c


def test_template_section_asks_for_the_three_things_slicing_needs():
    t = _design_template()
    sec = t[t.index("## Parallelism Seams"):t.index("## Data Contracts And Interfaces")]
    for needle in ("contract", "shared", "serial"):
        assert needle in sec.lower(), needle


def test_design_author_requires_it_in_output_and_gate():
    assert SKILL.count("Parallelism Seams") >= 2
    gate = SKILL[SKILL.index("## Design Gate"):SKILL.index("## Diagrams")]
    out = SKILL[SKILL.index("## Required Output"):SKILL.index("## Guardrails")]
    assert "Parallelism Seams" in gate and "Parallelism Seams" in out

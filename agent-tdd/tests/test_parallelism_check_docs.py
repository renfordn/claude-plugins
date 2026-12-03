"""Task slicing with Parallel: on checks the plan's width with parallel_plan.py analyze."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODE = (ROOT / "references" / "design-spec-mode.md").read_text()
AGENT = (ROOT / "agents" / "agent-TDD.md").read_text()


def _section():
    i = MODE.index("### Parallelism check")
    j = MODE.find("\n## ", i)
    return MODE[i:j if j != -1 else None]


def test_design_spec_mode_documents_the_check():
    sec = _section()
    for needle in ("parallel_plan.py", "analyze", "slack_waves", "conflict_paths", "contract",
                   "Parallelism Seams", "same 3"):
        assert needle in sec, needle


def test_agent_points_slicing_at_it_without_growing():
    assert "parallel_plan.py` analyze" in AGENT or "parallel_plan.py analyze" in AGENT
    assert "design-spec-mode.md" in AGENT
    assert len(AGENT.splitlines()) < 300

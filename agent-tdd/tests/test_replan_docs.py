"""Mid-run reassessment of remaining slices is documented where the lead and tasks.md authors look."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REF = (ROOT / "references" / "parallel-delivery.md").read_text()
FMT = (ROOT / "references" / "tasks-format.md").read_text()


def _section():
    i = REF.index("## 5. Reassess between waves")
    j = REF.find("\n## ", i + 1)
    return REF[i:j if j != -1 else None]


def test_reassess_section_documents_the_loop():
    sec = _section()
    for needle in ('parallel_plan.py" replan', "--done", "--write", "ready now", "slack_waves",
                   "**Blocked:**", "Shared Files", "serial run", "switch the remainder to waves"):
        assert needle in sec, needle


def test_finish_section_still_follows():
    assert "## 6. Finish" in REF


def test_tasks_format_points_at_replan():
    assert "replan" in FMT and "parallel-delivery.md" in FMT

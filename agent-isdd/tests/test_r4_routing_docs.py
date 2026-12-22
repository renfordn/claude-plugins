"""Release 4 docs: agent-isdd must not treat a declined fix as accepted risk."""
from pathlib import Path

DOC = (Path(__file__).resolve().parents[1] / "references" / "interop-reviewers.md").read_text()


def test_declined_fix_is_not_a_fallback_or_followup():
    flat = " ".join(DOC.split())
    assert "`resolution: declined`" in flat
    assert ("is never a Review Fallback, `decision: accept` or a `deferred-defect` "
            "follow-up") in flat

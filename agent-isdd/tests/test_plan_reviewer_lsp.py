"""plan-reviewer tiers may use the read-only LSP tool, falling back to text search."""
import os
import re

AGENTS = os.path.join(os.path.dirname(__file__), "..", "agents")
SKILL = os.path.join(os.path.dirname(__file__), "..", "skills", "plan-reviewer", "SKILL.md")


def _read(name):
    with open(os.path.join(AGENTS, name), encoding="utf-8") as f:
        return f.read()


def _tools(text):
    m = re.search(r"^tools:\s*\[(.*?)\]", text, re.M)
    return [t.strip() for t in m.group(1).split(",")]


def test_every_tier_lists_lsp_and_stays_read_only():
    for n in (1, 2, 3):
        tools = _tools(_read(f"plan-reviewer-tier{n}.md"))
        assert "LSP" in tools
        assert "Edit" not in tools and "Write" not in tools


def test_tier1_and_tier2_require_fallback_and_method_field():
    for n in (1, 2):
        text = _read(f"plan-reviewer-tier{n}.md")
        assert "text-search" in text
        assert '"method"' in text
        assert "fall back" in text.lower()


def test_tier2_retries_text_search_findings_with_lsp():
    assert "method: text-search" in _read("plan-reviewer-tier2.md")


def test_skill_notes_lsp_is_automatic_when_available():
    with open(SKILL, encoding="utf-8") as f:
        assert "LSP" in f.read()

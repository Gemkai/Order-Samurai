"""A tag can be moved to other code; a commit can't."""
import re
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"


def test_every_action_is_pinned_to_a_commit():
    uses = [(p.name, u) for p in WORKFLOWS.glob("*.yml")
            for u in re.findall(r"uses:\s*(\S+)", p.read_text(encoding="utf-8"))]
    assert uses
    for name, action in uses:
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", action), f"{name}: {action}"

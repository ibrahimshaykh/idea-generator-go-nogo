import asyncio

import httpx
import pytest

from services.orchestrator.src.state import Run, transition
from services.orchestrator.src.transport import BackendError, Backends


@pytest.mark.parametrize("kind,path", [
    ("validate", ["intake", "evidence", "scoring", "features", "verdict", "challenge", "stability", "card", "done"]),
    ("discover", ["request", "niches", "debate", "validate", "result", "done"]),
    ("whatif", ["intake", "scoring", "features", "verdict", "stability", "card", "done"]),
])
def test_normal_transitions(kind, path):
    run = Run("run_1", "u_1", kind, {})
    assert run.phase == path[0]
    for expected in path[1:]:
        run.phase, _ = transition(kind, run.phase, "complete")
        assert run.phase == expected
    with pytest.raises(ValueError):
        transition(kind, run.phase, "complete")


def test_wait_states_and_debate_cap():
    assert transition("validate", "intake", "ask") == ("awaiting_answer", [])
    assert transition("validate", "awaiting_answer", "answer") == ("evidence", ["evidence"])
    assert transition("validate", "evidence", "approval") == ("awaiting_approval", [])
    assert transition("validate", "awaiting_approval", "decline") == ("evidence", ["evidence"])
    assert transition("discover", "debate", "round", rounds=3) == ("debate", ["debate"])
    assert transition("discover", "debate", "round", rounds=4) == ("failed", [])
    assert transition("validate", "scoring", "budget") == ("stopped_budget", [])


def test_timeout_retries_twice_but_never_retries_bad_input():
    async def scenario():
        calls = []

        def timeout(request):
            calls.append(request)
            if request.url.path == "/invalid":
                return httpx.Response(422, json={"error": {"code": "VALIDATION_ERROR", "message": "invalid"}})
            raise httpx.ReadTimeout("test timeout", request=request)

        backends = Backends({"kb": "http://kb"}, {"tool": 0.01}, 2, transport=httpx.MockTransport(timeout))
        try:
            with pytest.raises(BackendError, match="timed out"):
                await backends.call("kb", "POST", "/search", run_id="run_1", retry=True)
            assert len(calls) == 3
            with pytest.raises(BackendError) as invalid:
                await backends.call("kb", "POST", "/invalid", run_id="run_1", retry=True)
            assert invalid.value.status == 422
            assert len(calls) == 4
        finally:
            await backends.close()

    asyncio.run(scenario())

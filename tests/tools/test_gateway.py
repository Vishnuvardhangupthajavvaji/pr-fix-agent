from pathlib import Path

from agent.contracts import CommandResult, ErrorCode, RunContext, RunState
from agent.tools.gateway import Gateway


class FakeSandbox:
    def run(self, workdir: Path, argv: list[str], timeout_s: int) -> CommandResult:
        return CommandResult(
            exit_code=1, stdout="", stderr="", duration_s=0, timed_out=True
        )


def test_unknown_state_and_timeout(tmp_path: Path) -> None:
    gateway = Gateway(FakeSandbox(), Path("skills.yaml"))
    ctx = RunContext(
        run_id="1", repo_path=tmp_path, base_sha="abc", head_sha="def", task=""
    )
    assert gateway.run(ctx, RunState.TRIAGE, "nope", {}).error == ErrorCode.INVALID_ARGS
    assert (
        gateway.run(ctx, RunState.READY, "run_tests", {"suite": "all"}).error
        == ErrorCode.INVALID_ARGS
    )
    assert (
        gateway.run(ctx, RunState.VERIFY, "run_tests", {"suite": "all"}).error
        == ErrorCode.TIMEOUT
    )

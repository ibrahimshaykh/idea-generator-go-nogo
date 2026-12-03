import argparse
import asyncio
import json
import os
from pathlib import Path
from typing import Any

import httpx

from .traces import TraceFiles


def differences(before: Any, after: Any, prefix: str = "") -> list[dict]:
    if isinstance(before, dict) and isinstance(after, dict):
        return [change for key in sorted(before.keys() | after.keys())
                for change in differences(before.get(key), after.get(key), f"{prefix}.{key}" if prefix else key)]
    if before == after:
        return []
    return [{"path": prefix, "before": before, "after": after}]


class ReplayToolClient:
    def __init__(self, records: list[dict]):
        self.results = {(row["tool"], row["input"]): row["output"] for row in records
                        if row["kind"] in ("tool_call", "llm_call") and row["input"] and row["output"] and not row["error"]}

    def response(self, tool: str, input_value: str):
        return json.loads(self.results[(tool, input_value)])


async def replay(files: TraceFiles, run_id: str, engine_url: str, from_step: int = 0) -> dict:
    records = files.read(run_id, full=True)
    decisions = [row for row in records if row["step_id"] >= from_step and row["tool"] in {"verdict/verdict", "verdict/whatif"}
                 and row["input"] and row["output"] and not row["error"]]
    if not decisions:
        raise ValueError("No recorded verdict call for this run at or after that step")
    decision = decisions[-1]
    tools = ReplayToolClient(records)
    previous = tools.response(decision["tool"], decision["input"])
    request = json.loads(decision["input"])["body"]
    async with httpx.AsyncClient(timeout=httpx.Timeout(10, connect=3), trust_env=False) as client:
        response = await client.post(engine_url.rstrip("/") + "/" + decision["tool"].split("/", 1)[1], json=request)
        response.raise_for_status()
    current = response.json()
    return {"run_id": run_id, "verdict": current, "diff": differences(previous, current)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id")
    parser.add_argument("--from-step", type=int, default=0)
    args = parser.parse_args()
    result = asyncio.run(replay(TraceFiles(Path(os.getenv("TRACE_DIR", "traces"))), args.run_id, os.environ["VERDICT_URL"], args.from_step))
    print(json.dumps(result))

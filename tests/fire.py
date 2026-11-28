#!/usr/bin/env python3
"""Fire one effect as the operator, from the command line.

    tools/mvp fire input.mouse_mirror 20000
"""
import asyncio
import sys

sys.path.insert(0, "/opt/oos/tests")
from e2e import operator  # noqa: E402


async def main() -> None:
    op = await operator()
    await op.until(lambda s: s["room"]["agent_online"], 10)
    body = {"t": "op.fire", "effect": sys.argv[1]}
    if len(sys.argv) > 2:
        body["ttl_ms"] = int(sys.argv[2])
    print(await op.call(**body))
    await op.close()


asyncio.run(main())

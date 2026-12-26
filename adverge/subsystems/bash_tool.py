#!/usr/bin/env python3
"""Async bash tool (PART 311 C-01 canonical form)."""
import asyncio
import os
import subprocess
from typing import Any, Dict, Optional


class BashHandle:
    """Handle for an async bash command."""

    def __init__(self, proc: asyncio.subprocess.Process):
        self.proc = proc

    async def wait(self) -> Dict[str, Any]:
        stdout, stderr = await self.proc.communicate()
        return {
            "stdout": stdout.decode() if stdout else "",
            "stderr": stderr.decode() if stderr else "",
            "returncode": self.proc.returncode,
        }

    async def kill(self) -> None:
        self.proc.kill()
        await self.proc.wait()


async def bash(command: str, cwd: Optional[str] = None, env: Optional[Dict] = None) -> BashHandle:
    """Start a bash command asynchronously and return a handle."""
    proc = await asyncio.create_subprocess_shell(
        command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=cwd,
        env=env or os.environ.copy(),
    )
    return BashHandle(proc)

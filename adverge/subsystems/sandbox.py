"""A filesystem sandbox for a harness process, when one can be built.

Absolute path:
    /opt/peerforge

Every other control in this tree is an *observation*: the chain says a file
changed, the workspace snapshot says the tree moved, the manifest says the gate
was edited. A harness runs as the same user as the runner, so it can write the
gate, read the operator's credentials in `$HOME`, and leave. `bwrap` (bubblewrap)
turns the cheapest of those acts from *detected* into *impossible*: the process
sees the filesystem read-only except the task directory, gets its own PID
namespace and its own session, and dies with the runner.

**Network stays on.** A harness must reach its provider; `--unshare-net` without
a proxy would break every run, so this module does not claim to stop exfiltration.
It stops the filesystem acts, which is the half that matters for a gate.

**What it cannot do** is the reason `mode` is named in every result:

* `bwrap`        — the sandbox is applied;
* `none`         — the operator asked for none;
* `unavailable`  — `mode: auto` and no usable `bwrap`; the run proceeds bare and
  the result says so;
* a `mode: bwrap` run on a host without it **halts** (`sandbox_unavailable`), it
  does not silently degrade.

The probe runs once per process: `which` alone is not enough (a bwrap that
cannot create a namespace is installed and unusable), so the first call executes
`bwrap --ro-bind / / --unshare-pid /bin/true`.

Stdlib only. No network.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence

#: The argv prefix `build` puts in front of a harness command.
_SELF_TEST = ("--ro-bind", "/", "/", "--unshare-pid", "--die-with-parent")

_PROBE: Dict[str, Any] = {}


def available() -> str:
    """Path to a bwrap that can make a namespace, or `""`. Measured once."""
    if _PROBE:
        return str(_PROBE.get("path") or "")
    path = shutil.which("bwrap") or ""
    ok = False
    reason = "bwrap is not installed"
    if path:
        try:
            probe = subprocess.run([path, *_SELF_TEST, "/bin/true"],
                                   capture_output=True, timeout=10)
            ok = probe.returncode == 0
            reason = ("bwrap cannot create a namespace, so it is not used"
                      if not ok else "")
        except (OSError, subprocess.SubprocessError) as exc:
            ok = False
            reason = "bwrap probe failed: %s: %s" % (type(exc).__name__, exc)
    _PROBE.clear()
    _PROBE.update({"path": path if ok else "", "available": ok, "reason": reason})
    return str(_PROBE.get("path") or "")


def reset_probe() -> None:
    """Forget the cached probe. Tests and a post-install doctor use this."""
    _PROBE.clear()


def build(mode: str, task_dir: Any,
          writable: Iterable[Any] = ()) -> Dict[str, Any]:
    """The sandbox plan for one run. `argv` is empty when nothing is applied."""
    wanted = str(mode or "auto").strip().lower()
    if wanted not in ("auto", "bwrap", "none"):
        return {"mode": "invalid", "argv": [], "reason":
                "sandbox.mode must be auto, bwrap or none; got %r" % mode}
    if wanted == "none":
        return {"mode": "none", "argv": [],
                "reason": "sandbox.mode is none: the harness runs with this "
                          "process's filesystem access"}
    path = available()
    if not path:
        reason = str(_PROBE.get("reason") or "bwrap is not installed")
        return {"mode": "unavailable", "argv": [], "reason": reason}
    task = Path(task_dir).resolve()
    argv: List[str] = [path, "--ro-bind", "/", "/", "--dev", "/dev",
                       "--proc", "/proc", "--tmpfs", "/tmp",
                       "--die-with-parent", "--unshare-pid", "--new-session"]
    # The home directory holds credentials that have nothing to do with the
    # task: `~/.ssh`, `~/.aws`, `~/.netrc`, a browser profile. The read-only
    # root still *exposes* them, so an empty tmpfs is mounted over HOME. A
    # harness that needs its own config must have that path declared in
    # `sandbox.writable`; a path under HOME is refused rather than silently
    # shadowed, because a bind that a later mount hides is a control that lies.
    home = str(os.environ.get("HOME") or "").strip()
    home_path = Path(home).resolve() if home else None
    if home_path and home_path != Path("/") and home_path not in task.parents:
        argv += ["--tmpfs", str(home_path)]
    for item in writable or ():
        folder = Path(str(item)).resolve()
        if folder == task:
            continue
        if home_path and (folder == home_path or home_path in folder.parents):
            return {"mode": "invalid", "argv": [], "reason":
                    "sandbox.writable names %s, which is inside the masked home "
                    "directory; copy the harness config into the task directory "
                    "or declare a path outside $HOME" % folder}
        state = folder if folder.is_dir() else folder.parent
        argv += ["--bind", str(state), str(state)]
    argv += ["--bind", str(task), str(task)]
    return {"mode": "bwrap", "argv": argv,
            "bind": str(task), "writable": [str(task)] +
            [str(Path(str(item)).resolve()) for item in writable or ()],
            "reason": "the harness sees the filesystem read-only except the task "
                      "directory, an empty $HOME and a fresh /tmp; the network "
                      "is still reachable"}


def wrap(argv: Sequence[str], prefix: Sequence[str]) -> List[str]:
    """Put the sandbox in front of a command. An empty prefix is the identity."""
    return list(prefix or ()) + list(argv)

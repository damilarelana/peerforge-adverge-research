"""Discovery and harness-neutral MCP seam for an optional system SpecDeck install.

SpecDeck is an external analytical-chemistry workspace and stdio MCP server.
The package installs a pinned provision service and a warm loopback service;
this module discovers the installed runtime, talks to the warm service when it
is available, and falls back to a one-shot stdio MCP child for harnesses. It
does not execute chemistry analysis itself, call a model, or return a secret.
The upstream plugin is installed through the pinned provisioner rather than a
Codex/Claude plugin manager; any MCP-capable harness can use the generic
``specdeck-mcp`` command.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import select
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

SCHEMA = "adverge-specdeck-client/1"
SERVICE_SCHEMA = "adverge-specdeck-service/1"
DEFAULT_ROOT = Path("/opt/specdeck")
DEFAULT_MCP = Path("/usr/bin/specdeck-mcp")
LEGACY_MCP = Path("/usr/local/bin/specdeck-mcp")
DEFAULT_SERVICE_URL = "http://127.0.0.1:8797"
DEFAULT_SERVICE_TOKEN = Path("/run/peerforge-specdeck/token")
DOC = "docs/SPEC_DECK_SERVICE.md"
SKILL_NAMES = ("specdeck", "experimental-analysis", "create-scientific-report",
               "render-3d-molecules", "setup")
FINGERPRINT_RE = re.compile(r"^env-[A-Za-z0-9]+$")


def _environ(environ: Optional[Mapping[str, str]]) -> Mapping[str, str]:
    return os.environ if environ is None else environ


def install_root(environ: Optional[Mapping[str, str]] = None) -> Path:
    """The system install root, or an explicit test/operator override."""
    raw = str(_environ(environ).get("PEERFORGE_SPEC_DECK_ROOT", "") or "").strip()
    return Path(raw).expanduser() if raw else DEFAULT_ROOT


def plugin_root(root: Optional[Path] = None) -> Path:
    return (root if root is not None else install_root()) / "plugin"


def data_root(environ: Optional[Mapping[str, str]] = None,
              home: Optional[Path] = None) -> Path:
    env = _environ(environ)
    base = str(env.get("XDG_DATA_HOME", "") or "").strip()
    if base:
        return Path(base).expanduser() / "SpecDeck2"
    home_dir = Path(home).expanduser() if home is not None else Path.home()
    return home_dir / ".local" / "share" / "SpecDeck2"


def library_root(environ: Optional[Mapping[str, str]] = None,
                 home: Optional[Path] = None) -> Path:
    env = _environ(environ)
    explicit = str(env.get("SPECDECK_LIBRARY_HOME", "") or "").strip()
    return Path(explicit).expanduser() if explicit else data_root(env, home) / "library"


def reports_root(environ: Optional[Mapping[str, str]] = None,
                 home: Optional[Path] = None) -> Path:
    env = _environ(environ)
    explicit = str(env.get("SPECDECK_STATE_HOME", "") or "").strip()
    return Path(explicit).expanduser() if explicit else data_root(env, home) / "reports"


def mcp_command(environ: Optional[Mapping[str, str]] = None,
                root: Optional[Path] = None) -> List[str]:
    """The command a harness can put in an MCP stdio server entry."""
    env = _environ(environ)
    explicit = str(env.get("PEERFORGE_SPEC_DECK_MCP", "") or "").strip()
    if explicit:
        return [explicit]
    base = root if root is not None else install_root(env)
    for candidate in (DEFAULT_MCP, LEGACY_MCP, base / "bin" / "specdeck-mcp"):
        if candidate.is_file():
            return [str(candidate)]
    return [str(DEFAULT_MCP)]


def skills_root(root: Optional[Path] = None) -> Path:
    return plugin_root(root) / "skills"


def _skill_names(root: Path) -> List[str]:
    base = skills_root(root)
    found: List[str] = []
    try:
        for child in sorted(base.iterdir()):
            if child.is_dir() and (child / "SKILL.md").is_file():
                found.append(child.name)
    except OSError:
        return []
    return found


def _node_status(root: Path) -> Dict[str, Any]:
    selected = root / "node" / "selected-node"
    result: Dict[str, Any] = {"ready": False, "path": None, "version": None}
    try:
        node = Path(selected.read_text(encoding="utf-8").strip())
        if not node.is_file() or not os.access(node, os.X_OK):
            return result
        result["path"] = str(node)
        proc = subprocess.run([str(node), "--version"], capture_output=True,
                              text=True, timeout=5, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            result["version"] = proc.stdout.strip()
            result["ready"] = True
        else:
            result["error"] = (proc.stderr or proc.stdout or "").strip()[:200]
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        result["error"] = "%s: %s" % (type(exc).__name__, exc)
    return result


def _science_status(root: Path) -> Dict[str, Any]:
    home = root / "science"
    result: Dict[str, Any] = {
        "ready": False, "home": str(home), "fingerprint": None,
        "active": None, "python": None,
    }
    envs = home / "environments"
    try:
        directories = sorted(envs.iterdir())
    except OSError:
        return result
    for slot in directories:
        active_file = slot / "active.json"
        try:
            record = json.loads(active_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(record, Mapping):
            continue
        active = str(record.get("directory") or "")
        if not FINGERPRINT_RE.match(active):
            continue
        python = slot / active / "environment" / "bin" / "python"
        if not python.is_file() or not os.access(python, os.X_OK):
            continue
        result.update({
            "ready": True,
            "fingerprint": slot.name,
            "active": active,
            "python": str(python),
        })
        return result
    return result


def _command_available(argv: Sequence[str]) -> bool:
    if not argv:
        return False
    executable = Path(argv[0])
    if executable.is_absolute():
        return executable.is_file() and os.access(executable, os.X_OK)
    return bool(shutil.which(argv[0]))


def service_url(environ: Optional[Mapping[str, str]] = None) -> str:
    env = _environ(environ)
    raw = str(env.get("PEERFORGE_SPEC_DECK_URL", "") or
              env.get("SPECDECK_SERVICE_URL", "") or "").strip()
    return (raw or DEFAULT_SERVICE_URL).rstrip("/")


def service_token_file(environ: Optional[Mapping[str, str]] = None,
                       home: Optional[Path] = None) -> Path:
    env = _environ(environ)
    explicit = str(env.get("PEERFORGE_SPEC_DECK_TOKEN_FILE", "") or "").strip()
    if explicit:
        return Path(explicit).expanduser()
    if DEFAULT_SERVICE_TOKEN.is_file():
        return DEFAULT_SERVICE_TOKEN
    home_dir = Path(home).expanduser() if home is not None else Path.home()
    state = str(env.get("XDG_STATE_HOME", "") or "").strip()
    base = Path(state).expanduser() if state else home_dir / ".local" / "state"
    return base / "peerforge-specdeck" / "token"


def service_token(environ: Optional[Mapping[str, str]] = None,
                  home: Optional[Path] = None) -> str:
    env = _environ(environ)
    explicit = str(env.get("PEERFORGE_SPEC_DECK_TOKEN", "") or "").strip()
    if explicit:
        return explicit
    try:
        return service_token_file(env, home).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _service_request(method: str, path: str, body: Optional[Mapping[str, Any]] = None,
                     *, environ: Optional[Mapping[str, str]] = None,
                     timeout: float = 5.0,
                     home: Optional[Path] = None) -> tuple[int, Dict[str, Any]]:
    url = service_url(environ) + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    token = service_token(environ, home)
    if token:
        headers["X-SpecDeck-Token"] = token
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=max(0.1, float(timeout))) as response:
            raw = response.read()
            payload = json.loads(raw or b"{}")
            return int(response.status), (payload if isinstance(payload, dict) else {"result": payload})
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            payload = json.loads(raw or b"{}")
        except ValueError:
            payload = {}
        return int(exc.code), (payload if isinstance(payload, dict) else {"error": str(payload)})
    except (OSError, urllib.error.URLError, ValueError) as exc:
        return 0, {"error": "%s: %s" % (type(exc).__name__, exc)}


def service_status(environ: Optional[Mapping[str, str]] = None,
                   home: Optional[Path] = None, *, timeout: float = 1.5) -> Dict[str, Any]:
    """Read-only probe of the warm loopback SpecDeck service."""
    code, payload = _service_request("GET", "/health", environ=environ,
                                     timeout=timeout, home=home)
    if code == 200 and payload.get("schema") == SERVICE_SCHEMA:
        result = dict(payload)
        result.update({"ok": True, "available": True, "url": service_url(environ)})
        return result
    detail = payload.get("error") or ("HTTP %s" % code if code else "unreachable")
    return {
        "schema": SERVICE_SCHEMA,
        "ok": False,
        "available": False,
        "ready": False,
        "url": service_url(environ),
        "reason": "SpecDeck local service is unavailable (%s)." % detail,
    }


def service_tools(environ: Optional[Mapping[str, str]] = None, *,
                  timeout: float = 30.0, home: Optional[Path] = None) -> Dict[str, Any]:
    code, payload = _service_request("GET", "/tools", environ=environ,
                                     timeout=timeout, home=home)
    if code == 200 and payload.get("ok"):
        return {"ok": True, "tools": list(payload.get("tools") or []),
                "server": {"name": "specdeck-service"},
                "url": service_url(environ)}
    return {"ok": False, "tools": [],
            "error": payload.get("error") or ("SpecDeck service returned HTTP %s" % code)}


def service_call(tool: str, arguments: Optional[Mapping[str, Any]] = None, *,
                 environ: Optional[Mapping[str, str]] = None,
                 timeout: float = 60.0, home: Optional[Path] = None) -> Dict[str, Any]:
    name = str(tool or "").strip()
    if not name:
        return {"ok": False, "error": "tool name is required"}
    code, payload = _service_request(
        "POST", "/call",
        {"tool": name, "arguments": dict(arguments or {}), "timeout": float(timeout)},
        environ=environ, timeout=max(1.0, float(timeout) + 5.0), home=home)
    if code == 200 and payload.get("ok"):
        return {"ok": True, "tool": name, "result": payload.get("result"),
                "url": service_url(environ)}
    return {"ok": False, "tool": name,
            "error": payload.get("error") or ("SpecDeck service returned HTTP %s" % code)}


def _prefer_service(environ: Optional[Mapping[str, str]] = None,
                    root: Optional[Path] = None) -> bool:
    env = _environ(environ)
    if str(env.get("PEERFORGE_SPEC_DECK_SERVICE", "") or "").strip().lower() in (
            "0", "false", "no", "off"):
        return False
    # An explicit MCP command is a direct harness/test override.
    if str(env.get("PEERFORGE_SPEC_DECK_MCP", "") or "").strip():
        return False
    if root is not None:
        try:
            if Path(root).expanduser().resolve() != DEFAULT_ROOT.resolve():
                return False
        except OSError:
            return False
    return bool(service_status(env, timeout=1.0).get("available"))


def status(environ: Optional[Mapping[str, str]] = None,
           home: Optional[Path] = None, *,
           root: Optional[Path] = None,
           include_service: bool = True) -> Dict[str, Any]:
    """Measured install/runtime facts; never starts an MCP process or model."""
    env = _environ(environ)
    chosen_root = root if root is not None else install_root(env)
    plugin = plugin_root(chosen_root)
    version = None
    commit = None
    source = "https://github.com/oxpig/SpecDeck"
    try:
        meta = json.loads((plugin / "plugin.json").read_text(encoding="utf-8"))
        version = meta.get("version")
        source = meta.get("repository") or source
    except (OSError, ValueError):
        pass
    try:
        manifest = json.loads((chosen_root / "manifest.json").read_text(encoding="utf-8"))
        commit = manifest.get("commit")
    except (OSError, ValueError):
        pass
    installed = (plugin / "plugin.json").is_file() and (
        plugin / "src" / "mcp-launch.mjs").is_file()
    command = mcp_command(env, root=chosen_root)
    command_ready = _command_available(command)
    node = _node_status(chosen_root)
    science = _science_status(chosen_root)
    missing: List[str] = []
    if not installed:
        missing.append("installed payload (%s)" % chosen_root)
    if not command_ready:
        missing.append("MCP command (%s)" % command[0])
    if installed and not node.get("ready"):
        missing.append("pinned Node 22 runtime")
    if installed and not science.get("ready"):
        missing.append("pinned scientific Python runtime")
    available = bool(installed and command_ready)
    ready = bool(available and node.get("ready") and science.get("ready"))
    reason = ""
    if not available:
        reason = ("SpecDeck is not installed system-wide. Expected %s "
                  "(see %s)." % (chosen_root, DOC))
    elif not ready:
        reason = "SpecDeck is installed but its runtime is missing: %s." % ", ".join(missing)
    config = {
        "mcpServers": {
            "specdeck": {
                "type": "stdio",
                "command": command[0],
                "args": list(command[1:]),
            }
        }
    }
    service = (service_status(env, home)
               if include_service else {"ok": False, "available": False,
                                        "ready": False, "url": service_url(env)})
    local_library = str(library_root(env, home))
    local_reports = str(reports_root(env, home))
    service_ready = bool(service.get("ready") or service.get("available"))
    active_library = (str(service.get("library_root") or "")
                      if service_ready else "")
    active_reports = (str(service.get("reports_root") or "")
                      if service_ready else "")
    return {
        "schema": SCHEMA,
        "installed": installed,
        "available": available,
        "ready": ready,
        "root": str(chosen_root),
        "plugin_root": str(plugin),
        "version": version,
        "source": source,
        "commit": commit,
        "node": node,
        "science": science,
        "mcp_command": list(command),
        "mcp_config": config,
        "skills_root": str(skills_root(chosen_root)),
        "skills": _skill_names(chosen_root),
        "skill_names_expected": list(SKILL_NAMES),
        "library_root": active_library or local_library,
        "reports_root": active_reports or local_reports,
        "local_library_root": local_library,
        "local_reports_root": local_reports,
        "missing": missing,
        "reason": reason,
        "operator_path": DOC,
        "service": service,
        "privacy": ("SpecDeck stores reports locally; the MCP server performs no "
                    "model call. An agent harness may send data it reads to its "
                    "configured provider, so follow institutional data policy."),
        "no_daemon": not bool(service.get("available")),
    }


def _read_response(proc: subprocess.Popen, request_id: int, timeout: float) -> Dict[str, Any]:
    deadline = time.monotonic() + max(0.1, float(timeout))
    assert proc.stdout is not None
    while time.monotonic() < deadline:
        remaining = max(0.0, deadline - time.monotonic())
        ready, _, _ = select.select([proc.stdout], [], [], remaining)
        if not ready:
            break
        line = proc.stdout.readline()
        if not line:
            break
        try:
            payload = json.loads(line)
        except ValueError:
            continue
        if payload.get("id") == request_id:
            return payload
    return {"error": {"message": "MCP response timed out"}}


def _mcp_exchange(environ: Optional[Mapping[str, str]],
                  request: Optional[Mapping[str, Any]] = None,
                  *, timeout: float = 30.0,
                  root: Optional[Path] = None) -> Dict[str, Any]:
    env = dict(_environ(environ))
    command = mcp_command(env, root=root)
    if not _command_available(command):
        return {"ok": False, "command": command,
                "error": "SpecDeck MCP command is not installed: %s" % command[0]}
    try:
        proc = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
            cwd="/",
        )
    except OSError as exc:
        return {"ok": False, "command": command, "error": "%s: %s" % (type(exc).__name__, exc)}
    try:
        assert proc.stdin is not None
        proc.stdin.write(json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "peerforge", "version": "1"},
            },
        }, separators=(",", ":")) + "\n")
        proc.stdin.flush()
        initialized = _read_response(proc, 1, timeout)
        if initialized.get("error") and "result" not in initialized:
            return {"ok": False, "command": command,
                    "error": str(initialized.get("error")),
                    "server": None, "tools": []}
        server = (initialized.get("result") or {}).get("serverInfo") or {}
        proc.stdin.write(json.dumps({
            "jsonrpc": "2.0", "method": "notifications/initialized", "params": {},
        }, separators=(",", ":")) + "\n")
        proc.stdin.flush()
        if request is not None:
            message = dict(request)
            message.setdefault("jsonrpc", "2.0")
            message.setdefault("id", 2)
            proc.stdin.write(json.dumps(message, separators=(",", ":")) + "\n")
            proc.stdin.flush()
            reply = _read_response(proc, int(message["id"]), timeout)
            if reply.get("error"):
                return {"ok": False, "command": command,
                        "server": server,
                        "error": reply.get("error")}
            return {"ok": True, "command": command, "server": server,
                    "result": reply.get("result")}
        return {"ok": True, "command": command, "server": server}
    except (OSError, ValueError) as exc:
        return {"ok": False, "command": command,
                "error": "%s: %s" % (type(exc).__name__, exc)}
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:  # noqa: BLE001 - a probe reports, it does not crash
            try:
                proc.kill()
            except Exception:  # noqa: BLE001
                pass


def mcp_tools(environ: Optional[Mapping[str, str]] = None, *,
              timeout: float = 30.0, root: Optional[Path] = None) -> Dict[str, Any]:
    """List tools through the warm service when available, else one-shot stdio."""
    if _prefer_service(environ, root):
        via = service_tools(environ, timeout=timeout)
        if via.get("ok"):
            return {"ok": True, "command": [service_url(environ)],
                    "server": via.get("server") or {"name": "specdeck-service"},
                    "tools": via.get("tools") or [], "via": "service"}
    reply = _mcp_exchange(environ, {"method": "tools/list", "id": 2}, timeout=timeout, root=root)
    if not reply.get("ok"):
        return {"ok": False, "command": reply.get("command"),
                "error": reply.get("error"), "tools": [], "via": "stdio"}
    result = reply.get("result") or {}
    rows = result.get("tools") if isinstance(result, Mapping) else []
    tools = []
    for row in rows or []:
        if not isinstance(row, Mapping):
            continue
        tools.append({
            "name": row.get("name"),
            "description": str(row.get("description") or "")[:240],
        })
    return {"ok": bool(tools), "command": reply.get("command"),
            "server": reply.get("server"), "tools": tools, "via": "stdio"}


def mcp_call(tool: str, arguments: Optional[Mapping[str, Any]] = None, *,
             environ: Optional[Mapping[str, str]] = None,
             timeout: float = 60.0, root: Optional[Path] = None) -> Dict[str, Any]:
    """Call one MCP tool through the warm service when available, else stdio."""
    name = str(tool or "").strip()
    if not name:
        return {"ok": False, "error": "tool name is required"}
    if _prefer_service(environ, root):
        via = service_call(name, dict(arguments or {}), environ=environ, timeout=timeout)
        if via.get("ok"):
            return {"ok": True, "tool": name, "command": [service_url(environ)],
                    "result": via.get("result"), "via": "service"}
    reply = _mcp_exchange(environ, {
        "method": "tools/call", "id": 2,
        "params": {"name": name, "arguments": dict(arguments or {})},
    }, timeout=timeout, root=root)
    if not reply.get("ok"):
        return {"ok": False, "tool": name, "command": reply.get("command"),
                "error": reply.get("error"), "via": "stdio"}
    result = reply.get("result") or {}
    return {"ok": True, "tool": name, "command": reply.get("command"),
            "result": result, "via": "stdio"}


# --------------------------------------------------------------------- CLI


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="peerforge specdeck",
        description="Discover and probe the optional system-wide SpecDeck MCP service",
    )
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("status", "info"):
        sub.add_parser(name, help="JSON install/runtime paths and readiness")
    tools = sub.add_parser("tools", help="Initialize the MCP server and list tools")
    tools.add_argument("--timeout", type=float, default=30.0)
    call = sub.add_parser("call", help="Call one local SpecDeck MCP tool")
    call.add_argument("tool")
    call.add_argument("arguments", nargs="?", default="{}")
    call.add_argument("--timeout", type=float, default=60.0)
    sub.add_parser("mcp-command", help="Print the MCP argv as JSON")
    sub.add_parser("mcp-config", help="Print a generic mcpServers JSON snippet")
    sub.add_parser("skills", help="Print the installed skills directory")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(list(argv) if argv else ["status"])
    if args.action in ("status", "info"):
        print(json.dumps(status(), indent=2, sort_keys=True))
        return 0
    if args.action == "tools":
        result = mcp_tools(timeout=args.timeout)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result.get("ok") else 1
    if args.action == "call":
        try:
            arguments = json.loads(args.arguments)
        except ValueError as exc:
            print(json.dumps({"ok": False, "error": "arguments must be JSON: %s" % exc}))
            return 2
        if not isinstance(arguments, dict):
            print(json.dumps({"ok": False, "error": "arguments must be a JSON object"}))
            return 2
        result = mcp_call(args.tool, arguments, timeout=args.timeout)
        print(json.dumps(result, indent=2, sort_keys=True, default=str))
        return 0 if result.get("ok") else 1
    if args.action == "mcp-command":
        print(json.dumps({"command": mcp_command()}))
        return 0
    if args.action == "mcp-config":
        print(json.dumps(status()["mcp_config"], indent=2, sort_keys=True))
        return 0
    if args.action == "skills":
        print(skills_root())
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

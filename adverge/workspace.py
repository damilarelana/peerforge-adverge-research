"""Designer / owner workspace binding.

The local capability that lets the designer write the curated corpus into a
checkout's ``design/data/work`` directory without an account or an administrator
login. The contract is deliberately small and explicit:

* the binding is a JSON file at
  ``${XDG_CONFIG_HOME:-~/.config}/peerforge/workspace.json`` (mode ``0600``),
  written atomically through a temporary file plus :func:`os.replace`;
* its schema is ``peerforge-workspace/1`` and its mode is ``design`` or ``user``;
* a design workspace path must be absolute, exist as a directory, be writable
  and contain the marker ``.peerforge-workspace.json``;
* precedence is ``--workspace PATH`` (one-shot) > ``workspace.json`` with
  ``mode: "design"`` > default user mode;
* an invalid or unwritable path raises :class:`WorkspaceError` naming the path
  and never silently falls back to user mode.

Runtime state (tasks, ledgers, provider state, caches) does not route through
this module; it stays in :mod:`adverge.paths`' normal state root.
"""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "peerforge-workspace/1"
MODE_DESIGN = "design"
MODE_USER = "user"
MODES = (MODE_DESIGN, MODE_USER)
MARKER_NAME = ".peerforge-workspace.json"
DESIGN_WORK_RELATIVE = Path("design") / "data" / "work"

# The one-shot CLI override for this process. It is set only by an entry point
# holding `--workspace` and is cleared before the process exits; it is never
# written to disk.
_ACTIVE_CLI_WORKSPACE: Path | None = None


class WorkspaceError(ValueError):
    """A workspace binding or path that cannot be used.

    The message always names the offending path; :attr:`path` carries it for
    callers that render structured refusals.
    """

    def __init__(self, message: str, path: Path | str | None = None):
        self.path = str(path) if path is not None else ""
        if self.path and self.path not in message:
            message = "%s: %s" % (message, self.path)
        super().__init__(message)


@dataclass(frozen=True)
class WorkspaceResolution:
    """The effective workspace for one run or request."""

    mode: str
    design_workspace: Path | None
    source: str
    config_path: Path

    def as_dict(self) -> dict:
        return {
            "mode": self.mode,
            "design_workspace": str(self.design_workspace) if self.design_workspace else None,
            "source": self.source,
            "config_path": str(self.config_path),
        }


def _home() -> Path:
    return Path.home()


def default_config_path(home: Path | None = None,
                        xdg_config_home: str | Path | None = None) -> Path:
    """The default config path, honouring XDG when supplied.

    With no arguments it returns the documented default under the home
    directory; :func:`config_path` reads the environment.
    """
    base: Path | None = None
    if xdg_config_home is not None and str(xdg_config_home).strip():
        base = Path(xdg_config_home).expanduser()
    if base is None:
        base = (Path(home) if home is not None else _home()) / ".config"
    return base / "peerforge" / "workspace.json"


def config_path() -> Path:
    """``${XDG_CONFIG_HOME:-~/.config}/peerforge/workspace.json``."""
    override = os.environ.get("XDG_CONFIG_HOME", "").strip()
    return default_config_path(xdg_config_home=override or None)


def config_path_display() -> str:
    """Symbolic display of the default config location for setup notes."""
    return "${XDG_CONFIG_HOME:-~/.config}/peerforge/workspace.json"


def marker_name() -> str:
    return MARKER_NAME


def design_work_example() -> str:
    """The checkout-relative design work directory named in setup notes."""
    return "<checkout>/" + DESIGN_WORK_RELATIVE.as_posix()


def validate_workspace(path: Path | str) -> Path:
    """Validate a design workspace path and return its resolved absolute path.

    Every refusal names the path and raises :class:`WorkspaceError`; no caller
    should catch this and use the user root instead.
    """
    if path is None or not str(path).strip():
        raise WorkspaceError("design workspace path is required", path or "")
    raw = str(path)
    candidate = Path(raw)
    if not candidate.is_absolute():
        raise WorkspaceError(
            "design workspace path must be absolute (got %r)" % raw, raw)
    try:
        stat = candidate.stat()
    except OSError as exc:
        raise WorkspaceError(
            "design workspace path does not exist or cannot be read (%s)" % exc,
            raw) from None
    if not candidate.is_dir():
        raise WorkspaceError("design workspace path is not a directory", raw)
    marker = candidate / MARKER_NAME
    if not marker.is_file():
        raise WorkspaceError(
            "design workspace is missing marker %s" % MARKER_NAME, raw)
    if not os.access(candidate, os.W_OK | os.X_OK) or not (stat.st_mode & 0o222):
        raise WorkspaceError("design workspace path is not writable", raw)
    try:
        return candidate.resolve()
    except OSError as exc:
        raise WorkspaceError(
            "design workspace path cannot be resolved (%s)" % exc, raw) from None


def read_config(path: Path | str | None = None) -> dict | None:
    """Read and validate ``workspace.json``; ``None`` when no file exists.

    A present file with a bad schema, mode or JSON body is refused rather than
    treated as user mode.
    """
    target = Path(path) if path is not None else config_path()
    if not target.exists():
        return None
    try:
        raw = target.read_text(encoding="utf-8")
    except OSError as exc:
        raise WorkspaceError(
            "workspace config cannot be read (%s)" % exc, target) from None
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise WorkspaceError(
            "workspace config is not valid JSON (%s)" % exc, target) from None
    if not isinstance(data, dict):
        raise WorkspaceError("workspace config must be a JSON object", target)
    schema = data.get("schema")
    if schema != SCHEMA:
        raise WorkspaceError(
            "workspace config schema must be %r" % SCHEMA, target)
    mode = data.get("mode")
    if mode not in MODES:
        raise WorkspaceError(
            "workspace config mode must be one of %s" % ", ".join(MODES),
            target)
    if mode == MODE_DESIGN:
        workspace = data.get("design_workspace")
        if not isinstance(workspace, str) or not workspace.strip():
            raise WorkspaceError(
                "workspace config mode=design requires design_workspace", target)
        if not Path(workspace).is_absolute():
            raise WorkspaceError(
                "design_workspace must be absolute", workspace)
        validate_workspace(workspace)
    return data


def _timestamp() -> str:
    return (datetime.now(timezone.utc).replace(microsecond=0)
            .isoformat().replace("+00:00", "Z"))


def write_config(mode: str, design_workspace: Path | str | None = None,
                 path: Path | str | None = None) -> dict:
    """Atomically write ``workspace.json`` with mode ``0600``.

    Returns the written record. Switching to user mode clears the design path
    but never touches corpus files on disk.
    """
    if mode not in MODES:
        raise WorkspaceError(
            "workspace mode must be one of %s" % ", ".join(MODES))
    resolved: Path | None = None
    if mode == MODE_DESIGN:
        if design_workspace is None or not str(design_workspace).strip():
            raise WorkspaceError("design workspace path is required")
        resolved = validate_workspace(design_workspace)
    payload = {
        "schema": SCHEMA,
        "mode": mode,
        "design_workspace": str(resolved) if resolved is not None else "",
        "updated_at": _timestamp(),
    }
    target = Path(path) if path is not None else config_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise WorkspaceError(
            "cannot create workspace config directory (%s)" % exc,
            target.parent) from None
    fd, tmp_name = tempfile.mkstemp(
        prefix=".workspace.", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    return payload


def set_cli_workspace(path: Path | str) -> Path:
    """Activate a validated one-shot CLI workspace in this process."""
    global _ACTIVE_CLI_WORKSPACE
    resolved = validate_workspace(path)
    _ACTIVE_CLI_WORKSPACE = resolved
    return resolved


def clear_cli_workspace() -> None:
    global _ACTIVE_CLI_WORKSPACE
    _ACTIVE_CLI_WORKSPACE = None


def cli_workspace() -> Path | None:
    return _ACTIVE_CLI_WORKSPACE


def resolve_workspace(cli_workspace_path: Path | str | None = None) -> WorkspaceResolution:
    """Resolve the active workspace with the documented precedence.

    ``--workspace`` (argument or process override) > ``workspace.json`` with
    ``mode: "design"`` > default user mode. Validation failures raise
    :class:`WorkspaceError` naming the path; there is no fallback.
    """
    cfg = config_path()
    explicit = cli_workspace_path if cli_workspace_path is not None else _ACTIVE_CLI_WORKSPACE
    if explicit is not None:
        resolved = validate_workspace(explicit)
        return WorkspaceResolution(MODE_DESIGN, resolved, "cli", cfg)
    data = read_config(cfg)
    if data is None:
        return WorkspaceResolution(MODE_USER, None, "default", cfg)
    if data.get("mode") == MODE_DESIGN:
        resolved = validate_workspace(str(data["design_workspace"]))
        return WorkspaceResolution(MODE_DESIGN, resolved, "config", cfg)
    return WorkspaceResolution(MODE_USER, None, "config", cfg)


def active_design_workspace() -> Path | None:
    """The active design workspace, or ``None`` in user mode.

    Raises :class:`WorkspaceError` when the binding is invalid; callers must
    not swallow that into a user-mode fallback.
    """
    resolution = resolve_workspace()
    if resolution.mode == MODE_DESIGN:
        return resolution.design_workspace
    return None

"""Where the application and the checkout live.

The runtime may be imported from a source checkout (where the core package lives
under ``development/code/``) or from an installed payload (``/usr/lib/peerforge``).
Two roots matter:

* :func:`app_root` — the directory that contains the ``adverge`` package. It holds
  the shipped config, assets, prompts and the user guide *as packaged*.
* :func:`checkout_root` — the repository that contains the checkout. It is found
  by the ``design/`` + ``development/`` markers (Phase C layout) and falls back to
  :func:`app_root` for an installed tree, where no checkout exists.

Code that reads packaged runtime material uses :func:`app_root`; code that names
the operator's checkout (trust plane, secret-store refusal, run state) uses
:func:`checkout_root`.
"""
from __future__ import annotations

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
APP_ROOT = PACKAGE_DIR.parent


def app_root() -> Path:
    """The directory containing the ``adverge`` package."""

    return APP_ROOT


def checkout_root(start: Path | None = None) -> Path:
    """The repository root, or :func:`app_root` when running from an install.

    The ``design/`` + ``development/`` markers identify a four-root checkout
    only when this application tree is the source tree inside
    ``<checkout>/development/code``. A disposable stage under
    ``<checkout>/production/code`` sits below the same markers but is a copy of
    an installed tree: resolving it to the outer checkout let staged code read
    and write the operator's checkout state (``agents.yaml``, git build info)
    instead of behaving like the payload the package ships.
    """

    current = Path(start) if start is not None else APP_ROOT
    try:
        current = current.resolve()
    except OSError:
        current = Path(current)
    app = APP_ROOT.resolve()
    for candidate in (current, *current.parents):
        if not ((candidate / "design").is_dir() and (candidate / "development").is_dir()):
            continue
        try:
            app.relative_to((candidate / "development" / "code").resolve())
        except ValueError:
            continue
        return candidate
    return app_root()


def readonly_asset(*parts: str) -> Path:
    """A shipped, read-only file inside the application tree (config, layers, docs)."""

    return app_root().joinpath(*parts)


def default_state_root(home: Path | None = None,
                       xdg_state_home: str | Path | None = None) -> Path:
    """The default state root for a home directory and XDG state base."""

    base = Path(xdg_state_home).expanduser() if xdg_state_home else None
    if base is None:
        base = (Path(home) if home is not None else Path.home()) / ".local" / "state"
    return base / "peerforge" / "adverge-research"


def state_root() -> Path:
    """Where runtime state lives: the XDG state dir, overridable for tests."""

    import os

    override = os.environ.get("ADVERGE_STATE_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    base = os.environ.get("XDG_STATE_HOME", "").strip()
    return default_state_root(xdg_state_home=base or None)


def _display_path(path: Path) -> str:
    """A path with the home prefix shortened to ``~`` for generated docs."""

    try:
        rel = Path(path).relative_to(Path.home())
    except ValueError:
        return str(path)
    return "~" if str(rel) == "." else "~/" + rel.as_posix()


def state_root_display() -> str:
    """Default state root as shown in setup notes (environment overrides omitted)."""

    return _display_path(default_state_root())


def shelf_default_display() -> str:
    """Default curated shelf root as shown in setup notes."""

    return _display_path(default_state_root() / "references")


def state_location(default: Path | str) -> Path:
    """Resolve a state path under the XDG state root.

    Absolute paths (tests and explicit operator overrides) pass through
    unchanged. A relative default resolves under ``ADVERGE_STATE_DIR`` when set,
    otherwise under :func:`state_root`; it never resolves against the caller's
    working directory, and it never falls back into the checkout, so a QA run
    cannot recreate state folders at the repository root.
    """

    import os

    path = Path(default)
    if path.is_absolute():
        return path
    parts = path.parts[1:] if path.parts and path.parts[0] == "adverge" else path.parts
    override = os.environ.get("ADVERGE_STATE_DIR", "").strip()
    if override:
        return Path(override).expanduser().joinpath(*parts)
    return state_root().joinpath(*parts)

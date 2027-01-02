"""Where the operator's secrets live — and it is never inside a checkout.

The rule this module exists to enforce, in one sentence: **a secret key is stored
outside every repository, working directory and artefact, and is read into the
process at the moment it is used.**

That is a structural rule, not a build-time scrub. A package that scrubs keys out
of its payload is still a package whose source tree *holds* the keys: one careless
`git add -f`, one `tar czf`, one `rsync` of the checkout and they are gone. Four of
this family's five products shipped live keys inside their `.deb` files exactly
that way (coding's `ledger/credentials.json`, supervisor's
`data/provider_state/credentials.json`, job-search's `data/credentials_processed.json`,
study's `server/.env`). The scrub stays as a belt; this module is the braces.

Two files, both outside the checkout, both 0600:

  ``secrets.env``
      ``NAME=value`` lines, the names the engine already injects into a harness
      (``DEEPSEEK_API_KEY``, ``OPENAI_API_KEY``, …). The format is the format the
      process environment already uses, so nothing downstream changes.
  ``state/credentials.json``
      The provider seam's write-only key store (see :mod:`adverge.routing.provider_store`).

Precedence, highest first — and the checkout is not on the list at any rank:

  1. the process environment (a variable exported from ``~/.zshrc``, a systemd
     ``Environment=``, a container ``-e``)
  2. ``$PEERFORGE_SECRETS`` — an explicit path to an env file
  3. ``$XDG_CONFIG_HOME/peerforge/secrets.env`` (default ``~/.config/peerforge/…``)

A file is read, never written, by this module's readers; the writers live in the
provider seam and in ``scripts/relocate_secrets.py``. Nothing here logs a value:
the one operation that would leak a key into a log, a page or a record is the one
that does not exist.
"""
from __future__ import annotations

import os
import re
import stat
from pathlib import Path

from adverge.paths import checkout_root
from typing import Dict, Iterable, List, Mapping, Optional

#: The one directory an operator has to know about, on every product.
HOME_NAME = "peerforge"
SECRETS_NAME = "secrets.env"
STATE_NAME = "state"

#: The only environment variable that names a *file*. Everything else is a value.
PATH_VARIABLE = "PEERFORGE_SECRETS"
STATE_VARIABLE = "ADVERGE_STATE_DIR"


class SecretsPathInRepo(ValueError):
    """A secrets path resolves inside a checkout — the failure this module prevents."""


def config_home() -> Path:
    """``$XDG_CONFIG_HOME`` or ``~/.config`` — never a working directory."""
    root = os.environ.get("XDG_CONFIG_HOME") or ""
    return Path(root) if root.strip() else Path.home() / ".config"


def home() -> Path:
    """The directory that holds the operator's secrets for every product."""
    return config_home() / HOME_NAME


PRODUCT_SLUG = "peerforge-adverge-research"
LEGACY_SLUGS = ("peerforge",)


def state_dir() -> Path:
    """The provider seam's state directory, outside every checkout.

    ``ADVERGE_STATE_DIR`` still wins when it is set: the installed service sets it
    to its service state root, and a test sets it to a tmp path.  When it is not
    set the answer is ``~/.config/peerforge/state/<product>`` — never a checkout.
    """
    override = os.environ.get(STATE_VARIABLE)
    if override:
        return Path(override)
    canonical = home() / STATE_NAME / product()
    if not os.environ.get("PEERFORGE_PRODUCT", "").strip():
        for legacy in LEGACY_SLUGS:
            candidate = home() / STATE_NAME / legacy
            if not canonical.exists() and candidate.is_dir():
                return candidate
    return canonical


def product() -> str:
    """This product's stable slug; checkout and install share one state directory."""
    name = os.environ.get("PEERFORGE_PRODUCT", "").strip()
    if name:
        return re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")
    return PRODUCT_SLUG


def repo_root() -> Path:
    """The checkout this module was imported from (installed: the app root)."""
    return checkout_root()


def refuse_if_in_repo(path: Path) -> Path:
    """Refuse a secrets file inside the checkout; a key in the tree is the failure."""
    target = Path(path)
    if never_in_repo(target, repo_root()):
        return target
    raise SecretsPathInRepo(
        "refusing secrets path %s: it is inside the checkout %s. Move it to %s "
        "(mode 0600, outside every repository) and delete the checkout copy."
        % (target, repo_root(), home() / SECRETS_NAME))


def secrets_file() -> Path:
    """The env file the process reads keys from — shared by every product.

    A ``$PEERFORGE_SECRETS`` that resolves inside this checkout is refused: a key
    file in the tree is exactly the failure this module exists to prevent.
    """
    explicit = os.environ.get(PATH_VARIABLE)
    return refuse_if_in_repo(Path(explicit) if explicit else home() / SECRETS_NAME)


def product_env_file() -> Path:
    """This product's own env file, for settings that are not shared.

    A product's `.env` used to live in its checkout. Model names, flags and OCR
    revisions are not secrets, but they were stored beside the keys, so the file
    moved as a whole rather than being split. It is read after the shared file, so
    a product-specific value wins for its own process.
    """
    return home() / "env" / (product() + ".env")


def ensure_dir(path: Optional[Path] = None, mode: int = 0o700) -> Path:
    """Create a secrets directory 0700, and repair a wider mode if it is found."""
    target = Path(path) if path is not None else home()
    target.mkdir(parents=True, exist_ok=True)
    try:
        current = stat.S_IMODE(target.stat().st_mode)
        if current & 0o077:
            target.chmod(mode)
    except OSError:
        pass
    return target


def _parse(text: str) -> Dict[str, str]:
    """``NAME=value`` lines. ``export`` is accepted so a shell file works as-is."""
    values: Dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        if "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            # `NAME=120  # comment` is a valid shell assignment; the comment is
            # not part of the value. Quoted values above are left untouched.
            value = value.split(" #", 1)[0].rstrip()
        if name:
            values[name] = value
    return values


def read_env_file(path: Optional[Path] = None) -> Dict[str, str]:
    """The names and values in the secrets file, or an empty map when it is absent.

    Every candidate is checked first: a path inside the checkout raises
    :class:`SecretsPathInRepo` instead of being read.
    """
    if path is not None:
        try:
            return _parse(refuse_if_in_repo(path).read_text(encoding="utf-8"))
        except OSError:
            return {}
    values = {}
    for target in (secrets_file(), refuse_if_in_repo(product_env_file())):
        try:
            values.update(_parse(target.read_text(encoding="utf-8")))
        except OSError:
            continue
    return values


def load_env_file(path: Optional[Path] = None, *,
                  override: bool = False) -> List[str]:
    """Merge the secrets file into the process environment.

    Returns the names that were *set* (never the values). A variable already in the
    environment wins unless ``override`` is asked for, because an explicit
    ``export`` in the operator's shell is a more specific statement than a file.
    """
    values = read_env_file(path)
    applied: List[str] = []
    for name, value in values.items():
        if not name or value == "":
            continue
        current = os.environ.get(name)
        # systemd EnvironmentFile keeps a trailing "# comment" in the value;
        # repair it when the env file carries the clean assignment.
        polluted = (
            bool(current)
            and current != value
            and "#" in current
            and current.split("#", 1)[0].strip() == value
        )
        if override or not current or polluted:
            os.environ[name] = value
            applied.append(name)
    return applied


def secret(name: str) -> Optional[str]:
    """One key, by the same precedence the loader uses. Never logged."""
    value = os.environ.get(name)
    if value:
        return value
    return read_env_file().get(name) or None


def retrieval_secret(name: str) -> Optional[str]:
    """One retrieval key from the process environment or the provider store.

    The DeepSeek provider's saved credential and the retrieval Search/Fetch
    adapters are the same key. Reading only ``os.environ`` made a key saved in
    Providers & routing invisible to retrieval until the operator exported a
    second copy. A credential saved before the env-name field existed has
    ``env: null`` in ``credentials.json`` while the provider record still names
    ``DEEPSEEK_API_KEY``; matching only the credential's env field missed that
    real workflow key. Resolution is therefore: environment, credential env
    name, then the provider record bound to that env name (or its catalog
    provider alias), resolved by record id. The process loader already merges
    ``secrets.env`` into the environment, so this helper keeps that precedence
    and does not re-read the user's home secrets file behind an isolated test
    state.
    """
    wanted = str(name or "").strip()
    if not wanted:
        return None
    value = os.environ.get(wanted)
    if value:
        return value
    try:
        from adverge.routing import provider_store

        stored = provider_store.credential_value_for_env(wanted)
        if stored:
            return stored
        rows = provider_store.effective_records()
        provider_ids: List[str] = []
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            if str(row.get("api_key_env") or "").strip() == wanted:
                ident = str(row.get("id") or "").strip()
                if ident and ident not in provider_ids:
                    provider_ids.append(ident)
            provider = str(row.get("provider") or "").strip().lower()
            if provider:
                try:
                    from adverge.routing import provider_catalog
                    catalog = provider_catalog.catalog_entry(provider) or {}
                except Exception:  # noqa: BLE001
                    catalog = {}
                if str(catalog.get("api_key_env") or "").strip() == wanted:
                    ident = str(row.get("id") or "").strip()
                    if ident and ident not in provider_ids:
                        provider_ids.append(ident)
        for ident in provider_ids:
            stored = provider_store.credential_value(ident)
            if stored:
                return stored
        # Last, a credential keyed by the conventional catalog provider id
        # (for example ``deepseek``) even when its env field was never
        # populated. This is the exact shape found in an existing operator
        # state file and is still a stored provider key, never a guess.
        try:
            from adverge.routing import provider_catalog
            for catalog in provider_catalog.catalog_rows():
                if str(catalog.get("api_key_env") or "").strip() != wanted:
                    continue
                ident = str(catalog.get("id") or "").strip()
                if ident:
                    stored = provider_store.credential_value(ident)
                    if stored:
                        return stored
        except Exception:  # noqa: BLE001
            pass
        return None
    except Exception:  # noqa: BLE001 - a missing store is simply no key
        return None


def presence(names: Iterable[str]) -> Dict[str, bool]:
    """Which of ``names`` are available — the shape a status page is allowed to see."""
    return {name: bool(secret(name)) for name in names}


def health() -> Dict[str, object]:
    """What the settings page may report: where the file is, and its mode."""
    path = secrets_file()
    detail: Dict[str, object] = {
        "path": str(path),
        "exists": path.is_file(),
        "directory": str(home()),
        "state_dir": str(state_dir()),
        "path_variable": PATH_VARIABLE,
    }
    try:
        detail["mode"] = oct(stat.S_IMODE(path.stat().st_mode))
        detail["too_open"] = bool(stat.S_IMODE(path.stat().st_mode) & 0o077)
    except OSError:
        detail["mode"] = None
        detail["too_open"] = False
    return detail


def explain() -> str:
    """The paragraph an installer and a runbook both print, word for word."""
    return (
        "Secret keys do not live inside a repository, a working directory or a\n"
        "package. Put them in one file outside the checkout:\n"
        "\n"
        "    %s\n"
        "\n"
        "one NAME=value per line, mode 0600:\n"
        "\n"
        "    DEEPSEEK_API_KEY=...\n"
        "    OPENAI_API_KEY=...\n"
        "\n"
        "Then either leave it there (the engine reads it) or point %s at\n"
        "another path. On an installed service the same file lives at\n"
        "/etc/peerforge/secrets.env and the unit exports %s to it.\n"
        "Provider state (the write-only key store) is %s."
    ) % (secrets_file(), PATH_VARIABLE, PATH_VARIABLE, state_dir())


def mask(value: Optional[str]) -> str:
    """A key rendered for a human: presence and shape, never the value."""
    if not value:
        return "(not set)"
    return "%s…%s (%d chars)" % (value[:2], value[-2:], len(value))


def never_in_repo(path: Path, repo_root: Optional[Path] = None) -> bool:
    """Whether ``path`` is outside the checkout — the property the gate asserts."""
    root = Path(repo_root) if repo_root is not None else checkout_root()
    try:
        Path(path).resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return True
    return False


def require_outside_repo(path: Path, repo_root: Optional[Path] = None) -> Path:
    """Refuse a secrets path inside a checkout, and say where to put it instead."""
    if not never_in_repo(path, repo_root):
        raise ValueError(
            "refusing to use %s: it is inside the checkout. Secrets belong at %s"
            % (path, home() / SECRETS_NAME))
    return Path(path)

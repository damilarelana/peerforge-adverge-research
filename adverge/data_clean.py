"""Managed data cleaning with recoverable 30-day trash.

This module is shared by the five PeerForge products.  A product passes a list
of category roots; the manager enumerates immediate children, computes sizes
and status, and performs either a recoverable soft delete (moved into a trash
bundle under the user state root with an ``expires_at`` stamp) or a permanent
delete guarded by a typed confirmation.  Expired bundles are removed by the
application itself on every overview/trash read.

Security invariants:

* Every target is an immediate child of a configured category root.
* Resolved paths cannot escape their category root; symlink children are not
  followed for deletion.
* Live-looking runs (running/active status or a live PID in their metadata)
  are refused instead of being deleted under a worker.
* Permanent deletion requires ``confirm == "DELETE"``.
* Trash manifests are written atomically before the caller sees a success.
"""
from __future__ import annotations

import datetime as _dt
import fnmatch
import json
import os
import secrets
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional

DEFAULT_TRASH_DAYS = 30
TRASH_DIRNAME = "data-clean-trash"
LOG_FILENAME = "data-clean-log.jsonl"
STATUS_FILES = (
    "run.json", "status.json", "state.json", "task.json", "result.json",
    "manifest.json", "meta.json", "job.json",
)
LIVE_STATES = {"running", "active", "live", "in_progress", "executing", "working"}
CONFIRM_PHRASE = "DELETE"


class DataCleanError(Exception):
    """A typed refusal the API can map directly to an HTTP status."""

    def __init__(self, message: str, status: int = 400, **details: Any) -> None:
        super().__init__(message)
        self.status = status
        self.details = details


def _now(clock: Optional[Callable[[], _dt.datetime]] = None) -> _dt.datetime:
    value = clock() if clock else _dt.datetime.now(_dt.timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=_dt.timezone.utc)
    return value


def _iso(value: _dt.datetime) -> str:
    return value.astimezone(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_iso(value: Any) -> Optional[_dt.datetime]:
    if not value:
        return None
    try:
        text = str(value).replace("Z", "+00:00")
        parsed = _dt.datetime.fromisoformat(text)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=_dt.timezone.utc)
    except (TypeError, ValueError):
        return None


def _tree_stats(path: Path) -> tuple[int, int]:
    """Return (bytes, files) for a file or directory without following links."""
    try:
        if path.is_symlink():
            return 0, 0
        if path.is_file():
            return path.stat().st_size, 1
        if not path.is_dir():
            return 0, 0
    except OSError:
        return 0, 0
    total = 0
    files = 0
    for base, dirs, names in os.walk(path, followlinks=False):
        dirs[:] = [name for name in dirs if not (Path(base) / name).is_symlink()]
        for name in names:
            try:
                entry = Path(base) / name
                if entry.is_symlink():
                    continue
                total += entry.stat().st_size
                files += 1
            except OSError:
                continue
    return total, files


def _read_json(path: Path) -> Mapping[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _normalize_status(value: Any) -> str:
    text = str(value or "").strip().lower().replace("-", "_")
    if text in ("done", "finished", "ok", "success", "passed", "complete"):
        return "completed"
    if text in ("error", "errored", "fail", "failed", "blocked", "withheld"):
        return "failed"
    if text in LIVE_STATES:
        return "running"
    return text or "unknown"


def _pid_alive(pid: Any) -> bool:
    try:
        number = int(pid)
    except (TypeError, ValueError):
        return False
    if number <= 0:
        return False
    try:
        os.kill(number, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _item_metadata(path: Path) -> Dict[str, Any]:
    if not path.is_dir():
        return {"status": "unknown", "live": False}
    status = "unknown"
    live = False
    pid = None
    for name in STATUS_FILES:
        data = _read_json(path / name)
        if not data:
            continue
        for key in ("status", "state", "outcome", "phase", "verdict"):
            if data.get(key) is not None:
                status = _normalize_status(data.get(key))
                break
        if data.get("pid") is not None:
            pid = data.get("pid")
        if data.get("running") is True or data.get("live") is True:
            live = True
        if status != "unknown":
            break
    if status in LIVE_STATES:
        live = True
    if pid is not None and _pid_alive(pid):
        live = True
    lock_names = ("lock", "run.lock", ".lock", "pid")
    if any((path / name).exists() for name in lock_names):
        # A lock can be stale; a live PID is the stronger signal.  A lock file
        # alone is only advisory unless its PID is alive.
        for name in lock_names:
            try:
                raw = (path / name).read_text(encoding="utf-8").strip()
            except (OSError, UnicodeDecodeError):
                continue
            if raw and raw.split()[0].isdigit() and _pid_alive(raw.split()[0]):
                live = True
    return {"status": status, "live": live}


class DataCleanManager:
    def __init__(
        self,
        state_root: Path | str,
        categories: Iterable[Mapping[str, Any]],
        *,
        repo: str = "",
        trash_days: float = DEFAULT_TRASH_DAYS,
        clock: Optional[Callable[[], _dt.datetime]] = None,
        actions: Optional[Iterable[Mapping[str, Any]]] = None,
    ) -> None:
        self.state_root = Path(state_root).expanduser()
        self.repo = repo
        self.trash_days = float(trash_days)
        self.clock = clock
        self.trash_root = self.state_root / TRASH_DIRNAME
        self.log_path = self.state_root / LOG_FILENAME
        self._categories: List[Dict[str, Any]] = []
        for raw in categories:
            root = Path(str(raw.get("root", ""))).expanduser()
            self._categories.append({
                "id": str(raw.get("id") or "").strip(),
                "label": str(raw.get("label") or raw.get("id") or "Data"),
                "description": str(raw.get("description") or ""),
                "root": root,
                "kind": str(raw.get("kind") or "any"),
                "pattern": str(raw.get("pattern") or "*"),
                "selectable": raw.get("selectable", True),
                "soft": raw.get("soft", True),
                "permanent": raw.get("permanent", True),
                "exclude": list(raw.get("exclude") or []),
            })
        if not all(c["id"] for c in self._categories):
            raise ValueError("every data-clean category needs an id")
        ids = [c["id"] for c in self._categories]
        if len(ids) != len(set(ids)):
            raise ValueError("data-clean category ids must be unique")
        self._actions: Dict[str, Dict[str, Any]] = {}
        for raw_action in actions or []:
            action_id = str(raw_action.get("id") or "").strip()
            if not action_id:
                raise ValueError("every data-clean action needs an id")
            if action_id in self._actions:
                raise ValueError("data-clean action ids must be unique")
            self._actions[action_id] = {
                "id": action_id,
                "label": str(raw_action.get("label") or action_id),
                "description": str(raw_action.get("description") or ""),
                "confirm": str(raw_action.get("confirm") or ""),
                "danger": bool(raw_action.get("danger", True)),
                "fields": list(raw_action.get("fields") or []),
                "preview": raw_action.get("preview"),
                "apply": raw_action.get("apply"),
                "available": raw_action.get("available"),
            }

    # ── helpers ───────────────────────────────────────────────
    def _category(self, category_id: str) -> Dict[str, Any]:
        for category in self._categories:
            if category["id"] == category_id:
                return category
        raise DataCleanError(f"unknown data-clean category: {category_id}", 404)

    def _item_path(self, category: Mapping[str, Any], item_id: str) -> Path:
        raw = str(item_id or "").strip()
        if not raw or raw in (".", "..") or "/" in raw or "\\" in raw or "\x00" in raw:
            raise DataCleanError(f"invalid item id: {item_id!r}", 400)
        root = Path(category["root"])
        path = root / raw
        try:
            resolved_root = root.resolve(strict=False)
            resolved_path = path.resolve(strict=False)
            if resolved_path.parent != resolved_root:
                raise DataCleanError("item escapes its category root", 400)
        except OSError as exc:
            raise DataCleanError(f"cannot resolve path: {exc}", 400) from exc
        if path.is_symlink():
            raise DataCleanError("symlink items are not deleted", 400)
        return path

    def _enumerate(self, category: Mapping[str, Any]) -> List[Dict[str, Any]]:
        root = Path(category["root"])
        if not root.is_dir():
            return []
        rows: List[Dict[str, Any]] = []
        try:
            children = sorted(root.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            return []
        for path in children:
            if path.is_symlink():
                continue
            try:
                if category["kind"] == "dir" and not path.is_dir():
                    continue
                if category["kind"] == "file" and not path.is_file():
                    continue
                if not fnmatch.fnmatch(path.name, category["pattern"]):
                    continue
                if any(fnmatch.fnmatch(path.name, pattern) for pattern in category.get("exclude", [])):
                    continue
                stat = path.stat()
            except OSError:
                continue
            size, files = _tree_stats(path)
            meta = _item_metadata(path) if path.is_dir() else {"status": "file", "live": False}
            rows.append({
                "id": path.name,
                "name": path.name,
                "kind": "dir" if path.is_dir() else "file",
                "bytes": size,
                "files": files,
                "modified": _iso(_dt.datetime.fromtimestamp(stat.st_mtime, _dt.timezone.utc)),
                "status": meta["status"],
                "live": bool(meta["live"]),
                "selectable": bool(category["selectable"]) and not bool(meta["live"]),
            })
        return sorted(rows, key=lambda row: (row["modified"], row["name"]), reverse=True)

    def _log(self, event: str, **payload: Any) -> None:
        record = {"ts": _iso(_now(self.clock)), "event": event, **payload}
        try:
            self.state_root.mkdir(parents=True, exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def _atomic_json(self, path: Path, payload: Mapping[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + "." + secrets.token_hex(4) + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    # ── trash bookkeeping ────────────────────────────────────
    def _bundle_manifest(self, bundle_id: str) -> Optional[Dict[str, Any]]:
        raw = str(bundle_id or "").strip()
        if not raw or raw in (".", "..") or "/" in raw or "\\" in raw:
            return None
        path = self.trash_root / raw / "manifest.json"
        if not path.is_file():
            return None
        data = _read_json(path)
        return data or None

    def _trash_bundles(self) -> List[Dict[str, Any]]:
        if not self.trash_root.is_dir():
            return []
        rows: List[Dict[str, Any]] = []
        for child in sorted(self.trash_root.iterdir(), key=lambda p: p.name, reverse=True):
            if not child.is_dir():
                continue
            manifest = self._bundle_manifest(child.name)
            if manifest is None:
                rows.append({
                    "id": child.name, "created_at": None, "expires_at": None,
                    "days_left": 0, "items": [], "count": 0, "bytes": 0,
                    "unreadable": True, "category": "",
                })
                continue
            items = manifest.get("items") if isinstance(manifest.get("items"), list) else []
            total = sum(int(item.get("bytes") or 0) for item in items if isinstance(item, dict))
            expires = _parse_iso(manifest.get("expires_at"))
            days_left = max(0, int((expires - _now(self.clock)).total_seconds() // 86400)) if expires else 0
            rows.append({
                "id": child.name,
                "created_at": manifest.get("created_at"),
                "expires_at": manifest.get("expires_at"),
                "days_left": days_left,
                "category": manifest.get("category") or "",
                "reason": manifest.get("reason") or "",
                "items": [{
                    "id": item.get("id"),
                    "name": item.get("name"),
                    "original": item.get("original"),
                    "bytes": int(item.get("bytes") or 0),
                } for item in items if isinstance(item, dict)],
                "count": len(items),
                "bytes": total,
                "unreadable": False,
            })
        return rows

    def _remove_path(self, path: Path) -> None:
        if path.is_symlink() or path.is_file():
            path.unlink(missing_ok=True)
        elif path.is_dir():
            shutil.rmtree(path)

    def _purge_bundle(self, bundle_id: str) -> Dict[str, Any]:
        manifest = self._bundle_manifest(bundle_id)
        if manifest is None:
            raise DataCleanError("trash bundle not found", 404)
        bundle = self.trash_root / str(bundle_id)
        self._remove_path(bundle)
        self._log("purge", trash_id=bundle_id, repo=self.repo,
                  items=[i.get("original") for i in manifest.get("items", []) if isinstance(i, dict)])
        return {"ok": True, "trash_id": str(bundle_id), "purged": True}

    def purge_expired(self) -> List[str]:
        """Purge bundles whose 30-day recovery window elapsed.  Idempotent."""
        removed: List[str] = []
        now = _now(self.clock)
        for bundle in self._trash_bundles():
            if bundle.get("unreadable"):
                continue
            expires = _parse_iso(bundle.get("expires_at"))
            if expires is not None and expires <= now:
                try:
                    self._remove_path(self.trash_root / bundle["id"])
                    removed.append(bundle["id"])
                    self._log("auto_purge", trash_id=bundle["id"], repo=self.repo,
                              expires_at=bundle.get("expires_at"))
                except OSError:
                    continue
        return removed

    def _action(self, action_id: str) -> Dict[str, Any]:
        action = self._actions.get(str(action_id or ""))
        if action is None:
            raise DataCleanError(f"unknown cleanup action: {action_id}", 404)
        return action

    def _action_descriptor(self, action: Mapping[str, Any]) -> Dict[str, Any]:
        available = True
        reason = ""
        checker = action.get("available")
        if callable(checker):
            try:
                outcome = checker()
                if isinstance(outcome, dict):
                    available = bool(outcome.get("available", True))
                    reason = str(outcome.get("reason") or "")
                elif outcome is not None:
                    available = bool(outcome)
            except Exception as exc:  # noqa: BLE001 - availability is data
                available = False
                reason = str(exc)
        return {
            "id": action["id"],
            "label": action["label"],
            "description": action["description"],
            "confirm": action["confirm"],
            "danger": bool(action["danger"]),
            "fields": action["fields"],
            "available": available,
            "reason": reason,
        }

    def list_actions(self) -> Dict[str, Any]:
        return {"ok": True, "actions": [self._action_descriptor(a) for a in self._actions.values()]}

    def preview_action(self, action_id: str, params: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
        action = self._action(action_id)
        descriptor = self._action_descriptor(action)
        if not descriptor["available"]:
            raise DataCleanError(descriptor["reason"] or "action unavailable", 409)
        fn = action.get("preview")
        if not callable(fn):
            raise DataCleanError("action has no preview", 400)
        try:
            preview = fn(dict(params or {}))
        except DataCleanError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise DataCleanError(f"preview failed: {exc}", 400) from exc
        return {"ok": True, "action": action["id"], "preview": preview}

    def apply_action(self, action_id: str, params: Optional[Mapping[str, Any]] = None,
                     confirm: Any = "") -> Dict[str, Any]:
        action = self._action(action_id)
        descriptor = self._action_descriptor(action)
        if not descriptor["available"]:
            raise DataCleanError(descriptor["reason"] or "action unavailable", 409)
        required = action.get("confirm") or ""
        if required and str(confirm) != required:
            raise DataCleanError(f'action requires confirm="{required}"', 400)
        fn = action.get("apply")
        if not callable(fn):
            raise DataCleanError("action is not runnable", 400)
        try:
            outcome = fn(dict(params or {}))
        except DataCleanError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise DataCleanError(f"action failed: {exc}", 500) from exc
        self._log("cleanup_action", repo=self.repo, action=action["id"],
                  params=dict(params or {}), outcome=outcome if isinstance(outcome, dict) else str(outcome))
        return {"ok": True, "action": action["id"], "result": outcome}

    # ── public API ────────────────────────────────────────────
    def overview(self) -> Dict[str, Any]:
        auto_purged = self.purge_expired()
        categories = []
        for category in self._categories:
            items = self._enumerate(category)
            categories.append({
                "id": category["id"],
                "label": category["label"],
                "description": category["description"],
                "root": str(category["root"]),
                "exists": Path(category["root"]).is_dir(),
                "kind": category["kind"],
                "soft": bool(category["soft"]),
                "permanent": bool(category["permanent"]),
                "items": items,
                "count": len(items),
                "bytes": sum(int(item["bytes"]) for item in items),
                "live": sum(1 for item in items if item["live"]),
            })
        bundles = self._trash_bundles()
        return {
            "ok": True,
            "repo": self.repo,
            "state_root": str(self.state_root),
            "trash_days": self.trash_days,
            "categories": categories,
            "trash": {
                "root": str(self.trash_root),
                "count": len(bundles),
                "bytes": sum(int(row["bytes"]) for row in bundles),
                "bundles": bundles,
            },
            "auto_purged": auto_purged,
            "actions": [self._action_descriptor(a) for a in self._actions.values()],
            "generated_at": _iso(_now(self.clock)),
        }

    def delete(
        self,
        category_id: str,
        item_ids: Iterable[str],
        *,
        mode: str = "soft",
        confirm: Any = "",
        reason: str = "",
    ) -> Dict[str, Any]:
        mode = str(mode or "soft").strip().lower()
        if mode not in ("soft", "permanent"):
            raise DataCleanError("mode must be 'soft' or 'permanent'", 400)
        if mode == "permanent" and str(confirm) != CONFIRM_PHRASE:
            raise DataCleanError('permanent deletion requires confirm="DELETE"', 400)
        if mode == "soft" and not (confirm is True or str(confirm) == CONFIRM_PHRASE):
            raise DataCleanError("deletion confirmation is required", 400)
        ids = [str(item).strip() for item in (item_ids or []) if str(item or "").strip()]
        if not ids:
            raise DataCleanError("at least one item must be selected", 400)
        category = self._category(category_id)
        if mode == "soft" and not category.get("soft", True):
            raise DataCleanError("this category cannot be moved to trash", 400)
        if mode == "permanent" and not category.get("permanent", True):
            raise DataCleanError("this category cannot be permanently deleted", 400)
        resolved: List[tuple[str, Path, int, int]] = []
        live: List[str] = []
        missing: List[str] = []
        for item_id in ids:
            path = self._item_path(category, item_id)
            if not path.exists() and not path.is_symlink():
                missing.append(item_id)
                continue
            meta = _item_metadata(path) if path.is_dir() else {"status": "file", "live": False}
            if meta["live"]:
                live.append(item_id)
                continue
            size, files = _tree_stats(path)
            resolved.append((item_id, path, size, files))
        if missing:
            raise DataCleanError("some selected items no longer exist", 404, items=missing)
        if live:
            raise DataCleanError("running items cannot be deleted", 409, items=live)
        if not resolved:
            raise DataCleanError("nothing to delete", 400)
        total_bytes = sum(entry[2] for entry in resolved)
        if mode == "permanent":
            for _, path, _, _ in resolved:
                self._remove_path(path)
            deleted = [{"id": item_id, "name": item_id, "bytes": size} for item_id, _, size, _ in resolved]
            self._log("permanent_delete", repo=self.repo, category=category_id,
                      items=[item_id for item_id, _, _, _ in resolved],
                      bytes=total_bytes, reason=str(reason or ""))
            return {"ok": True, "mode": "permanent", "deleted": deleted,
                    "count": len(deleted), "bytes": total_bytes,
                    "trash_id": None, "expires_at": None}
        now = _now(self.clock)
        expires = now + _dt.timedelta(days=self.trash_days)
        bundle_id = now.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
        bundle = self.trash_root / bundle_id
        bundle.mkdir(parents=True, exist_ok=False)
        moved: List[Dict[str, Any]] = []
        try:
            for index, (item_id, path, size, files) in enumerate(resolved):
                stored = f"{index:03d}-{item_id}"
                target = bundle / stored
                original = str(path.resolve(strict=False))
                shutil.move(str(path), str(target))
                moved.append({
                    "id": item_id, "name": item_id,
                    "original": original, "stored": stored,
                    "kind": "dir" if target.is_dir() else "file",
                    "bytes": size, "files": files,
                })
            manifest = {
                "trash_id": bundle_id,
                "repo": self.repo,
                "category": category_id,
                "created_at": _iso(now),
                "expires_at": _iso(expires),
                "expire_days": self.trash_days,
                "reason": str(reason or ""),
                "items": moved,
            }
            self._atomic_json(bundle / "manifest.json", manifest)
        except Exception as exc:  # noqa: BLE001 - roll back a partial bundle
            for item in moved:
                try:
                    original = Path(item["original"])
                    stored = bundle / item["stored"]
                    if stored.exists():
                        original.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(stored), str(original))
                except OSError:
                    continue
            self._remove_path(bundle)
            raise DataCleanError(f"soft delete failed and was rolled back: {exc}", 500) from exc
        self._log("soft_delete", repo=self.repo, category=category_id,
                  trash_id=bundle_id, items=[m["id"] for m in moved],
                  bytes=total_bytes, expires_at=_iso(expires), reason=str(reason or ""))
        return {
            "ok": True,
            "mode": "soft",
            "deleted": [{"id": m["id"], "name": m["name"], "bytes": m["bytes"]} for m in moved],
            "count": len(moved),
            "bytes": total_bytes,
            "trash_id": bundle_id,
            "expires_at": _iso(expires),
        }

    def list_trash(self) -> Dict[str, Any]:
        auto_purged = self.purge_expired()
        bundles = self._trash_bundles()
        return {
            "ok": True,
            "root": str(self.trash_root),
            "days": self.trash_days,
            "auto_purged": auto_purged,
            "bundles": bundles,
            "count": len(bundles),
            "bytes": sum(int(row["bytes"]) for row in bundles),
        }

    def restore(self, trash_id: str) -> Dict[str, Any]:
        manifest = self._bundle_manifest(trash_id)
        if manifest is None:
            raise DataCleanError("trash bundle not found", 404)
        bundle = self.trash_root / str(trash_id)
        restored: List[str] = []
        conflicts: List[Dict[str, str]] = []
        items = manifest.get("items") if isinstance(manifest.get("items"), list) else []
        allowed_roots = [Path(c["root"]).resolve(strict=False) for c in self._categories]
        for item in items:
            if not isinstance(item, dict):
                continue
            stored = bundle / str(item.get("stored") or "")
            original = Path(str(item.get("original") or ""))
            try:
                original_resolved = original.resolve(strict=False)
            except OSError as exc:
                conflicts.append({"path": str(original), "error": str(exc)})
                continue
            if not any(original_resolved == root or root in original_resolved.parents for root in allowed_roots):
                conflicts.append({"path": str(original), "error": "restore target is outside a managed root"})
                continue
            if not stored.exists():
                conflicts.append({"path": str(original), "error": "trash copy is missing"})
                continue
            if original.exists():
                conflicts.append({"path": str(original), "error": "target already exists"})
                continue
            try:
                original.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(stored), str(original))
                restored.append(str(original))
            except OSError as exc:
                conflicts.append({"path": str(original), "error": str(exc)})
        if restored and not conflicts:
            self._remove_path(bundle)
        elif restored:
            remaining = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                stored = bundle / str(item.get("stored") or "")
                if stored.exists():
                    remaining.append(item)
            if remaining:
                manifest["items"] = remaining
                self._atomic_json(bundle / "manifest.json", manifest)
            else:
                self._remove_path(bundle)
        self._log("restore", repo=self.repo, trash_id=str(trash_id),
                  restored=restored, conflicts=conflicts)
        return {"ok": not conflicts, "trash_id": str(trash_id),
                "restored": restored, "conflicts": conflicts}

    def purge(self, trash_id: str, *, confirm: Any = "") -> Dict[str, Any]:
        if str(confirm) != CONFIRM_PHRASE:
            raise DataCleanError('permanent purge requires confirm="DELETE"', 400)
        return self._purge_bundle(str(trash_id))


def serve_request(manager: DataCleanManager, method: str, path: str, payload: Optional[Mapping[str, Any]] = None) -> tuple[int, Dict[str, Any]]:
    """Small transport-neutral dispatcher used by the Python HTTP servers."""
    method = str(method or "GET").upper()
    route = str(path or "").split("?", 1)[0].rstrip("/")
    try:
        if method == "GET" and route in ("/api/data-clean", "/api/v3/data-clean", "/api/data-clean/overview", "/api/v3/data-clean/overview"):
            return 200, manager.overview()
        if method == "GET" and route in ("/api/data-clean/trash", "/api/v3/data-clean/trash"):
            return 200, manager.list_trash()
        if method == "GET" and route in ("/api/data-clean/actions", "/api/v3/data-clean/actions"):
            return 200, manager.list_actions()
        if method == "POST" and route in ("/api/data-clean/actions/preview", "/api/v3/data-clean/actions/preview"):
            body = dict(payload or {})
            return 200, manager.preview_action(str(body.get("action") or ""), body.get("params") or {})
        if method == "POST" and route in ("/api/data-clean/actions/apply", "/api/v3/data-clean/actions/apply"):
            body = dict(payload or {})
            return 200, manager.apply_action(str(body.get("action") or ""), body.get("params") or {}, body.get("confirm", ""))
        if method == "POST" and route in ("/api/data-clean/delete", "/api/v3/data-clean/delete"):
            body = dict(payload or {})
            return 200, manager.delete(
                str(body.get("category") or ""),
                body.get("items") or body.get("ids") or [],
                mode=str(body.get("mode") or "soft"),
                confirm=body.get("confirm", ""),
                reason=str(body.get("reason") or ""),
            )
        if method == "POST" and route in ("/api/data-clean/restore", "/api/v3/data-clean/restore"):
            body = dict(payload or {})
            return 200, manager.restore(str(body.get("trash_id") or body.get("id") or ""))
        if method == "POST" and route in ("/api/data-clean/purge", "/api/v3/data-clean/purge"):
            body = dict(payload or {})
            return 200, manager.purge(str(body.get("trash_id") or body.get("id") or ""),
                                      confirm=body.get("confirm", ""))
        return 404, {"ok": False, "error": "not_found"}
    except DataCleanError as exc:
        result = {"ok": False, "error": str(exc), **exc.details}
        return int(exc.status), result
    except OSError as exc:
        return 500, {"ok": False, "error": f"data clean failed: {exc}"}

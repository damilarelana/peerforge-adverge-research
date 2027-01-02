# adverge/references/discovered.py
"""Discovered sources on the curated shelf (PART 339 §339.11.2).

One shelf, two origins. A user-curated item and a source the research loop
found share every primitive — the same index, the same blobs, the same
extracts, the same lock — and differ only in `origin`. A second store would
mean two answers to "what did this run read", which is the duplication the
curated shelf exists to prevent.

This subclass adds the two operations the discovery path needs and nothing
else: `add_discovered` and `purge`. It inherits the lock, the atomic index
write, the capacity guard and the tag merge from `CuratedStore`, so the
concurrency and size invariants of PART 316 hold here by construction rather
than by a copy that can drift.
"""
import contextlib
import hashlib
import time
from pathlib import Path
from typing import Iterable, Optional

from .curated import CuratedStore, Record, ShelfError

RETENTION_DAYS = 90
DISCOVERED_PREFIX = "dsc-"


class DiscoveredShelf(CuratedStore):
    """The curated shelf, plus the discovery origin."""

    def add_discovered(self, *, url: str, title: str, text: str,
                       extractor: str = "html", kind: str = "link",
                       license: str = "unknown", retained_until: Optional[float] = None,
                       source_url: str = "", adapter: str = "",
                       record_id: str = "", tags: Optional[Iterable[str]] = None,
                       notes: str = "") -> Record:
        """Store text the research loop fetched, content-addressed by its bytes.

        The id is derived from the payload (`dsc-<sha[:16]>`), so two adapters
        that fetched the same page write one row. The blob and the extract use
        exactly the layout `add_file` uses, so `purge` and the context builder
        find them without a discovery-specific path convention.
        """
        payload = (text or "").encode()
        digest = hashlib.sha256(payload or (url or "").encode()).hexdigest()
        ref_id = DISCOVERED_PREFIX + digest[:16]
        note = notes or ("%s · %s" % (adapter, record_id)).strip(" ·")
        with self._locked():
            data = self._load()
            items = data["items"]
            existing = items.get(ref_id)
            if existing:
                existing["tags"] = self._merge_tags(existing.get("tags", []), tags or [])
                if note:
                    existing["notes"] = note
                existing["version"] = int(existing.get("version", 1)) + 1
                self._save(data)
                return Record(**existing)
            self._guard_capacity(items, len(payload))
            text_path = ""
            if payload:
                blob = self.root / "blobs" / digest
                if not blob.exists():
                    blob.write_bytes(payload)
                target = self.root / "extracted" / ("%s.txt" % ref_id)
                target.write_text(text, encoding="utf-8")
                text_path = str(target.relative_to(self.root))
            record = Record(
                id=ref_id, kind=kind or "link", title=title or url or ref_id,
                origin="discovered", sha256=digest, bytes=len(payload),
                mime="text/plain", added_at=time.time(),
                status="ready" if payload else "attachment_only",
                extractor=extractor if payload else "none",
                text_path=text_path, url=url or "",
                source_url=source_url or url or "",
                license=license or "unknown",
                retained_until=retained_until,
                tags=self._merge_tags([], tags or []), notes=note, version=1)
            items[ref_id] = record.as_dict()
            self._save(data)
            return record

    def purge(self, ref_id: str) -> Record:
        """Remove the blob, the extract and the snapshot; keep the tombstone.

        The row survives with `status: "purged"` and `purged_at`, because a
        report that cited this id must still resolve to something that says
        what happened. Deleting the row would make a citation dangle.

        PART 472: the bytes are deleted through the store's refcounted delete,
        so a blob a curated file also names survives. A discovered plain-text
        source and an uploaded text file with the same bytes are one digest and
        one blob; purging the discovery must not destroy the upload.
        """
        with self._locked():
            data = self._load()
            item = data["items"].get(ref_id)
            if not item:
                raise ShelfError("unknown item: %s" % ref_id)
            self._delete_bytes(item, data["items"])
            # Legacy snapshots written before PART 472 were keyed by the body
            # digest; the refcounted delete above already removed an unshared
            # one. These two candidates cover a row whose `snapshot_path` was
            # never recorded (an older discovery record).
            digest = str(item.get("sha256", ""))
            if digest and not self._blob_sharers(data["items"], digest, exclude=ref_id):
                for relative in ("snapshots/%s.json" % digest[:16],
                                 "snapshots/%s.txt" % digest[:16]):
                    with contextlib.suppress(FileNotFoundError):
                        (self.root / relative).unlink()
            item["status"] = "purged"
            item["purged_at"] = time.time()
            item["version"] = int(item.get("version", 1)) + 1
            self._save(data)
            return Record(**item)


def discovered_shelf_from_config(config: dict) -> DiscoveredShelf:
    """Build the shelf from the root config's `references` block.

    Same root and same limits as `curated.shelf_from_config`, so a user's
    curated items and the loop's discovered items share one directory.
    """
    from .curated import shelf_root_for
    block = (config or {}).get("references", {}) or {}
    # A relative shelf dir that does not exist beside the caller resolves
    # under the XDG state root, exactly as the curated shelf does. Writing the
    # fetched snippets into a user repository dirtied the tree and blocked
    # sequential AC chains that require a clean baseline.
    return DiscoveredShelf(shelf_root_for(config), block)

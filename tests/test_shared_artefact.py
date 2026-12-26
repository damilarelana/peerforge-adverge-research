"""PART 393: one shared artefact, built once and fetched by every tree."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import shared_artefact


def test_the_artefact_is_deterministic_and_complete(tmp_path: Path):
    first = shared_artefact.build(tmp_path / "a", shared_artefact.ROOT, "9.10.32")
    second = shared_artefact.build(tmp_path / "b", shared_artefact.ROOT, "9.10.32")
    assert first["sha256"] == second["sha256"], "the same inputs must hash alike"
    assert Path(first["archive"]).is_file()
    assert Path(first["sidecar"]).read_text().startswith(first["sha256"])
    manifest = json.loads(Path(first["manifest_file"]).read_text())
    assert set(manifest["files"]) == set(shared_artefact.FILES)
    assert manifest["version"] == "9.10.32"


def test_check_names_drift_and_fetch_restores_the_manifest(tmp_path: Path):
    built = shared_artefact.build(tmp_path / "out", shared_artefact.ROOT, "9.10.32")
    dest = tmp_path / "dest"
    shared_artefact.fetch(Path(built["archive"]), dest, built["sha256"])
    assert shared_artefact.verify(dest, built["manifest"]) == []
    target = dest / "config/local_model_policy.json"
    target.write_text("{}\n", encoding="utf-8")
    assert shared_artefact.verify(dest, built["manifest"]) == [
        "drift:config/local_model_policy.json"]
    with pytest.raises(ValueError):
        shared_artefact.fetch(Path(built["archive"]), dest, "0" * 64)
    shared_artefact.fetch(Path(built["archive"]), dest, built["sha256"])
    assert shared_artefact.verify(dest, built["manifest"]) == []


def test_the_archive_refuses_a_path_traversal(tmp_path: Path):
    import tarfile

    bad = tmp_path / "bad.tar.gz"
    payload = tmp_path / "evil.txt"
    payload.write_text("x")
    with tarfile.open(bad, "w:gz") as handle:
        handle.add(payload, arcname="../evil.txt")
    with pytest.raises(ValueError):
        shared_artefact.fetch(bad, tmp_path / "dest")


def test_the_free_pool_snapshot_names_the_shared_providers():
    data = json.loads((shared_artefact.ROOT / "config/free_model_pools.json")
                      .read_text(encoding="utf-8"))
    providers = data["providers"]
    assert "token-harbour" in providers and "openrouter" in providers
    assert "mimo-v2.6-flash:free" in providers["token-harbour"]
    policy = json.loads((shared_artefact.ROOT /
                         "config/local_model_policy.json").read_text())
    assert set(providers) == set(policy["providers"])


def _keypair(tmp_path: Path):
    import base64

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import (Encoding,
                                                              NoEncryption,
                                                              PrivateFormat,
                                                              PublicFormat)
    key = Ed25519PrivateKey.generate()
    private = tmp_path / "signing.key"
    public = tmp_path / "signing.pub"
    private.write_bytes(base64.b64encode(key.private_bytes(
        Encoding.Raw, PrivateFormat.Raw, NoEncryption())))
    public.write_text(base64.b64encode(key.public_key().public_bytes(
        Encoding.Raw, PublicFormat.Raw)).decode())
    return private, public


def test_build_signs_and_fetch_refuses_a_tampered_archive(tmp_path: Path):
    private, public = _keypair(tmp_path)
    built = shared_artefact.build(tmp_path / "out", shared_artefact.ROOT,
                                  "9.10.32", private)
    signature = Path(built["signature"])
    assert signature.is_file()
    dest = tmp_path / "dest"
    shared_artefact.fetch(Path(built["archive"]), dest, built["sha256"],
                          signature, public)
    assert shared_artefact.verify(dest, built["manifest"]) == []
    tampered = tmp_path / "tampered.tar.gz"
    tampered.write_bytes(Path(built["archive"]).read_bytes() + b"x")
    with pytest.raises(ValueError):
        shared_artefact.verify_signature(tampered, signature, public)


def test_a_registry_resolves_the_archive_and_its_signature(tmp_path: Path):
    private, public = _keypair(tmp_path)
    out = tmp_path / "out"
    built = shared_artefact.build(out, shared_artefact.ROOT, "9.10.32", private)
    registry = shared_artefact.write_registry(out, built)
    entry = shared_artefact.read_registry(registry, "9.10.32")
    assert entry["sha256"] == built["sha256"]
    assert Path(entry["archive_path"]).is_file()
    assert Path(entry["signature_path"]).is_file()
    dest = tmp_path / "dest"
    shared_artefact.fetch(Path(entry["archive_path"]), dest,
                          str(entry["sha256"]),
                          Path(entry["signature_path"]), public)
    assert shared_artefact.verify(dest, built["manifest"]) == []


def test_key_rotation_and_revocation_are_recorded(tmp_path: Path):
    keys = tmp_path / "keys.json"
    first = tmp_path / "first.key"
    second = tmp_path / "second.key"
    assert shared_artefact.main(["keygen", "--id", "k1",
                                 "--private-out", str(first),
                                 "--keys", str(keys)]) == 0
    built = shared_artefact.build(tmp_path / "out1", shared_artefact.ROOT,
                                  "9.10.32", first, "k1")
    assert shared_artefact.verify_with_keys(
        Path(built["archive"]), Path(built["signature"]), keys) == "k1"
    shared_artefact.revoke_key(keys, "k1")
    with pytest.raises(ValueError):
        shared_artefact.verify_with_keys(
            Path(built["archive"]), Path(built["signature"]), keys)
    assert shared_artefact.main(["keygen", "--id", "k2",
                                 "--private-out", str(second),
                                 "--keys", str(keys)]) == 0
    built2 = shared_artefact.build(tmp_path / "out2", shared_artefact.ROOT,
                                   "9.10.32", second, "k2")
    assert shared_artefact.verify_with_keys(
        Path(built2["archive"]), Path(built2["signature"]), keys) == "k2"
    tampered = tmp_path / "tampered.tar.gz"
    tampered.write_bytes(Path(built2["archive"]).read_bytes() + b"x")
    with pytest.raises(ValueError):
        shared_artefact.verify_with_keys(
            tampered, Path(built2["signature"]), keys)


def test_an_expired_key_is_refused_and_keys_check_reports_it(tmp_path: Path):
    keys = tmp_path / "keys.json"
    private = tmp_path / "expired.key"
    assert shared_artefact.main(["keygen", "--id", "old",
                                 "--private-out", str(private),
                                 "--keys", str(keys)]) == 0
    built = shared_artefact.build(tmp_path / "out", shared_artefact.ROOT,
                                  "9.10.32", private, "old")
    document = json.loads(keys.read_text())
    document["keys"][0]["not_after"] = "2000-01-01"
    keys.write_text(json.dumps(document))
    with pytest.raises(ValueError):
        shared_artefact.verify_with_keys(
            Path(built["archive"]), Path(built["signature"]), keys)
    assert shared_artefact.main(["keys", "check", "--keys", str(keys)]) == 1


def test_rotation_signs_with_the_new_key_and_expires_the_old_one(tmp_path: Path):
    keys = tmp_path / "keys.json"
    old_private = tmp_path / "old.key"
    assert shared_artefact.main(["keygen", "--id", "old",
                                 "--private-out", str(old_private),
                                 "--keys", str(keys)]) == 0
    result = shared_artefact.rotate(
        keys, "new", tmp_path / "new.key", tmp_path / "out",
        shared_artefact.ROOT, "9.10.32", days=30, grace_days=7)
    assert result["retired"] == [{"key_id": "old",
                                  "not_after": result["retired"][0]["not_after"]}]
    document = json.loads(keys.read_text())
    rows = {row["key_id"]: row for row in document["keys"]}
    assert rows["new"]["status"] == "active"
    assert rows["new"]["not_after"]
    assert rows["old"]["not_after"]
    assert rows["old"]["not_after"] < rows["new"]["not_after"]
    # The new archive verifies against the registry, and it selects the new key.
    assert shared_artefact.verify_with_keys(
        Path(result["archive"]), Path(result["signature"]), keys) == "new"


def test_rotation_cli_is_a_single_command(tmp_path: Path):
    keys = tmp_path / "keys.json"
    old_private = tmp_path / "old.key"
    assert shared_artefact.main(["keygen", "--id", "old",
                                 "--private-out", str(old_private),
                                 "--keys", str(keys)]) == 0
    assert shared_artefact.main([
        "rotate", "--id", "new", "--private-out", str(tmp_path / "new.key"),
        "--keys", str(keys), "--out", str(tmp_path / "out"),
        "--days", "30", "--grace-days", "3"]) == 0
    document = json.loads(keys.read_text())
    assert {row["key_id"] for row in document["keys"]} == {"old", "new"}


def test_consumers_reports_a_sibling_that_has_not_fetched(tmp_path: Path):
    parent = tmp_path / "apps"
    good = parent / "good"
    stale = parent / "stale"
    for repo in (good, stale):
        for relative in shared_artefact.FILES:
            target = repo / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((shared_artefact.ROOT / relative).read_bytes())
    manifest = shared_artefact.manifest_for(shared_artefact.ROOT, "9.10.32")
    for repo in (good, stale):
        (repo / "config/shared_manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True))
    (stale / "config/local_model_policy.json").write_text("{}\n")
    rows = {row["repo"]: row for row in shared_artefact.consumers(parent)}
    assert rows["good"]["matches_current"] is True
    assert rows["stale"]["matches_current"] is False
    assert "config/local_model_policy.json" in rows["stale"]["stale_files"]

"""RES-05: 10,000 identical failures are one bug, not 10,000 rows.

The migration account's instrument was a record that said *where* a difference was
and that could be *grouped*: hundreds of thousands of near-identical records became
a handful of bug classes. This tree counted failures and could not group them.

The properties pinned here are the ones that make grouping mean anything:

* a fingerprint is derived only from fields the record carries — an absent field is
  `unfingerprintable` with a reason, never a wildcard;
* two failures that differ only in *which task* produced them are one class;
* a claim fingerprint uses the source **family**, not the source id: grouping by
  the full id gives every claim its own class and the triage becomes a list of one;
* a class of one is reported, not collapsed;
* a run whose every failure is unique says so through `classes == failures`.
"""
from __future__ import annotations

import json

from adverge.retrieval import fingerprints as F


def _trace(**over):
    row = {"verdict": "empty", "adapter": "pubmed", "round": 1, "ts": 100}
    row.update(over)
    return row


def test_a_trace_fingerprint_names_the_round_the_adapter_and_the_verdict():
    derived = F.fingerprint("trace", _trace())
    assert derived == {"fingerprint": "round1:pubmed:empty", "reason": ""}
    # the same adapter failing differently in another round is another class
    assert F.fingerprint("trace", _trace(round=2))["fingerprint"] == "round2:pubmed:empty"
    assert F.fingerprint("trace", _trace(verdict="error"))["fingerprint"] == \
        "round1:pubmed:error"


def test_two_failures_differing_only_in_their_task_are_one_class():
    rows = [_trace(ts=1), _trace(ts=2), _trace(ts=3)]
    report = F.triage("trace", rows, lambda row, index: "task-%d" % index)
    assert report["classes"] == 1
    assert report["groups"][0]["count"] == 3
    assert report["groups"][0]["tasks"] == ["task-0", "task-1", "task-2"]


def test_a_row_without_the_required_field_is_unfingerprintable_with_a_reason():
    report = F.triage("trace", [_trace(), {"verdict": "error"}])
    assert report["unfingerprintable"] == 1
    assert report["unfingerprintable_reasons"] == {"missing:adapter": 1}
    assert report["classes"] == 1


def test_an_unknown_kind_is_refused():
    assert F.fingerprint("nonsense", _trace())["reason"] == "unknown_kind:nonsense"


def test_a_provider_failure_with_no_span_still_fingerprints():
    """E2: a failure with no span is placed by its stage, not guessed."""
    derived = F.fingerprint("claim", {"verification_status": "unverified",
                                      "span_basis": "", "source_id": "pmid:9"})
    assert derived["fingerprint"] == "claim:unverified:span_unknown:pmid"


def test_claim_fingerprints_group_by_source_family_not_by_source():
    rows = [{"verification_status": "unverified", "span_basis": "sanitized_html",
             "source_id": "pmid:1"},
            {"verification_status": "unverified", "span_basis": "sanitized_html",
             "source_id": "pmid:2"},
            {"verification_status": "unverified", "span_basis": "source_text",
             "source_id": "pmid:3"}]
    report = F.triage("claim", F.load_claim_failures({"claim_source_map": rows}))
    assert report["classes"] == 2
    assert report["groups"][0]["fingerprint"] == \
        "claim:unverified:sanitized_html:pmid"
    assert report["groups"][0]["count"] == 2


def test_a_unique_fingerprint_per_run_is_reported_not_collapsed():
    """E3: if nothing groups, `classes == failures` says so."""
    rows = [_trace(adapter="a%d" % index) for index in range(5)]
    report = F.triage("trace", rows)
    assert report["failures"] == 5
    assert report["classes"] == 5
    assert all(group["count"] == 1 for group in report["groups"])


def test_the_groups_are_ordered_by_count_then_fingerprint():
    rows = ([_trace()] * 3 + [_trace(adapter="openalex")] * 1
            + [_trace(adapter="crossref")] * 1)
    report = F.triage("trace", rows)
    assert [group["count"] for group in report["groups"]] == [3, 1, 1]
    assert [group["fingerprint"] for group in report["groups"][1:]] == [
        "round1:crossref:empty", "round1:openalex:empty"]


def test_the_trace_loader_keeps_failures_and_drops_successes():
    rows = [{"verdict": "ok"}, {"verdict": "ready"}, {"verdict": "empty"},
            {"verdict": "error"}, {"verdict": ""}, {}]
    kept = F.load_trace_failures(rows)
    assert [row.get("verdict") for row in kept] == ["empty", "error", "", None]
    # every one of these lacks an adapter, and the last two lack a verdict too:
    # all four are visible to the triage with a reason, none is silently dropped.
    report = F.triage("trace", kept)
    assert report["unfingerprintable"] == 4
    assert report["unfingerprintable_reasons"] == {"missing:adapter": 2,
                                                   "missing:verdict": 2}
    assert report["classes"] == 0


def test_the_claim_loader_keeps_everything_but_grounded():
    document = {"claim_source_map": [
        {"verification_status": "grounded"},
        {"verification_status": "contradicted"},
        {"verification_status": "unverified"}]}
    assert len(F.load_claim_failures(document)) == 2
    assert F.load_claim_failures({}) == []


def test_the_cli_triages_a_synthetic_corpus(tmp_path):
    import subprocess
    import sys

    root = tmp_path / "tasks"
    for index in range(3):
        task = root / ("t%d" % index)
        task.mkdir(parents=True)
        (task / "retrieval_trace.jsonl").write_text("\n".join(json.dumps(row) for row in [
            {"verdict": "empty", "adapter": "pubmed", "round": 1, "ts": index},
            {"verdict": "ok", "adapter": "crossref", "round": 1, "ts": index},
        ]) + "\n", encoding="utf-8")
def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


    project = _repo_root(1)
    proc = subprocess.run([sys.executable, str(project / "development" / "code" / "scripts" / "failure_triage.py"),
                           "--root", str(root), "--json"],
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-400:]
    report = json.loads(proc.stdout)
    assert report["failures"] == 3
    assert report["classes"] == 1
    assert report["groups"][0]["fingerprint"] == "round1:pubmed:empty"
    assert len(report["groups"][0]["tasks"]) == 3


def test_the_cli_says_so_when_there_is_nothing_to_triage(tmp_path):
    import subprocess
    import sys

    (tmp_path / "empty-task").mkdir()
    project = _repo_root(1)
    proc = subprocess.run([sys.executable, str(project / "development" / "code" / "scripts" / "failure_triage.py"),
                           "--root", str(tmp_path)],
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 1
    assert "no trace failure recorded" in proc.stdout

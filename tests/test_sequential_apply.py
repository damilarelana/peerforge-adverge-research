"""PART 374 T-SEQ-53 (apply) and the console's apply route.

`seq apply` is the only way a chain's winner reaches the operator's branch. The
five preconditions are checked before any ref moves, the default action is
`git merge --ff-only`, the `--merge` opt-in is `git merge --no-ff` (a merge
commit whose first parent is the previous operator head, verified to contain the
winner), and the record lands in `tasks/<id>/seq/apply.json`.
These tests build a real temporary git repository (never the operator's) and
use a real `git` subprocess; no network.

They also cover the console route `POST /api/v3/research/apply`, which reuses
the same module: a 200 with the applied commit, and a 4xx with the named
`E_SEQ_*` code for a refusal.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

def _repo_root(fallback_depth: int):
    """The checkout root from the design/ + development/ markers."""
    _Path = __import__("pathlib").Path
    _file = _Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]


ROOT = _repo_root(1)
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "development" / "code" / "gui" / "backend"))

from adverge.pipeline import apply as apply_mod  # noqa: E402
from adverge.retrieval import cli  # noqa: E402

import ask_routes  # noqa: E402

TASK_ID = "task-1"
BRANCH = "seq/task-1"


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(["git", *args], cwd=str(repo), capture_output=True,
                          text=True, timeout=60)
    if check:
        assert proc.returncode == 0, (args, proc.stderr)
    return proc


def _rev(repo: Path, ref: str) -> str:
    return _git(repo, "rev-parse", ref).stdout.strip()


def _parents(repo: Path, ref: str = "HEAD") -> list[str]:
    """The parents of `ref`, first parent first."""
    out = _git(repo, "rev-list", "--parents", "-n", "1", ref).stdout.split()
    return out[1:]


def _commit_count(repo: Path, ref: str = "HEAD") -> int:
    return int(_git(repo, "rev-list", "--count", ref).stdout.strip())


def _contains(repo: Path, ancestor: str, descendant: str = "HEAD") -> bool:
    return _git(repo, "merge-base", "--is-ancestor", ancestor, descendant,
                check=False).returncode == 0


@pytest.fixture()
def repo(tmp_path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "seq-tests@example.invalid")
    _git(root, "config", "user.name", "SEQ Tests")
    # The chain's records live under tasks/, which the real tree gitignores; a
    # dirty-task-dir would otherwise make every apply refuse E_SEQ_DIRTY_TREE.
    (root / ".gitignore").write_text("tasks/\n", encoding="utf-8")
    (root / "base.txt").write_text("base\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "base")
    return root


def _record(repo: Path, *, operator_head: str, winner_commit: str | None,
            status: str = "completed", settings: dict | None = None,
            task_id: str = TASK_ID) -> Path:
    task_dir = repo / "tasks" / task_id
    (task_dir / "seq").mkdir(parents=True, exist_ok=True)
    (task_dir / "seq.json").write_text(json.dumps({
        "schema_version": 1,
        "task_id": task_id,
        "mode": "swarm_sequential",
        "sequence": ["hermes", "omp"],
        "sequence_length": 2,
        "pool_size": 6,
        "operator_head": operator_head,
        "branch": "seq/%s" % task_id,
        "settings": settings or {},
    }, indent=2), encoding="utf-8")
    (task_dir / "result.json").write_text(json.dumps({
        "task_id": task_id,
        "mode": "swarm_sequential",
        "status": status,
        "promoted": ({"step": 1, "agent": "hermes", "ref": "git:%s" % winner_commit,
                    "commit": winner_commit} if winner_commit else None),
        "steps": [{"n": 1, "agent": "hermes", "decision": "accepted",
                   "commit": winner_commit}],
        "spawned_harnesses": ["hermes"],
        "skipped_harnesses": [],
    }, indent=2), encoding="utf-8")
    return task_dir


def _chain_branch(repo: Path, *, task_id: str = TASK_ID) -> str:
    """Create `seq/<id>` with one commit on top of the current branch; return tip."""
    base = _rev(repo, "HEAD")
    _git(repo, "checkout", "-q", "-b", "seq/%s" % task_id, base)
    (repo / "work.txt").write_text("step one\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "seq: step 1 hermes")
    tip = _rev(repo, "HEAD")
    _git(repo, "checkout", "-q", "main")
    return tip


@pytest.fixture()
def chain(repo, tmp_path) -> dict:
    base = _rev(repo, "HEAD")
    tip = _chain_branch(repo)
    task_dir = _record(repo, operator_head=base, winner_commit=tip)
    return {"repo": repo, "tasks": repo / "tasks", "base": base, "tip": tip,
            "task_dir": task_dir}


# ── the five preconditions + fast-forward ───────────────────────────────────


def test_apply_fast_forwards_and_records_the_action(chain):
    repo, base, tip = chain["repo"], chain["base"], chain["tip"]
    result = apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=chain["tasks"])

    assert result["applied"] is True
    assert result["apply_method"] == "fast-forward"
    assert result["apply_previous_head"] == base
    assert result["apply_commit"] == tip
    assert result["operator_branch"] == "main"
    assert result["kept_branch"] is True
    assert _rev(repo, "HEAD") == tip
    assert (repo / "work.txt").read_text() == "step one\n"
    assert _rev(repo, BRANCH) == tip  # kept by default

    record = json.loads((chain["task_dir"] / "seq" / "apply.json").read_text())
    assert record["schema_version"] == 1
    assert record["task_id"] == TASK_ID
    assert record["apply_method"] == "fast-forward"
    assert record["apply_previous_head"] == base
    assert record["apply_commit"] == tip
    assert record["operator_branch"] == "main"
    assert record["kept_branch"] is True
    assert isinstance(record["applied_at"], float)
    # §6.12: the run record carries `applied_commit`, null until apply.
    run = json.loads((chain["task_dir"] / "result.json").read_text())
    assert run["applied_commit"] == tip


def test_apply_default_stays_fast_forward_and_creates_no_merge_commit(chain):
    """The default is unchanged: no `--merge`, no merge commit."""
    repo, base, tip = chain["repo"], chain["base"], chain["tip"]
    result = apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=chain["tasks"])

    assert result["apply_method"] == "fast-forward"
    assert _rev(repo, "HEAD") == tip
    assert _parents(repo) == [base]  # one parent: a plain fast-forward
    assert _commit_count(repo) == _commit_count(repo, base) + 1


# ── `--merge`: the explicit opt-in for a merge commit (§6.8.1) ─────────────


def test_apply_merge_creates_a_merge_commit_whose_first_parent_is_the_old_head(
        chain):
    repo, base, tip = chain["repo"], chain["base"], chain["tip"]
    result = apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=chain["tasks"],
                             merge=True)

    assert result["applied"] is True
    assert result["apply_method"] == "merge"
    applied = _rev(repo, "HEAD")
    assert applied != tip
    assert result["apply_commit"] == applied
    # First parent = the old operator head, second parent = the winner commit.
    assert _parents(repo) == [base, tip]
    assert _contains(repo, tip, applied)
    # The merged tree contains the winner's change.
    assert (repo / "work.txt").read_text() == "step one\n"
    assert _contains(repo, tip)  # winner reachable from the merge result
    # Kept by default; the chain branch still names the winner.
    assert result["kept_branch"] is True
    assert _rev(repo, BRANCH) == tip

    record = json.loads((chain["task_dir"] / "seq" / "apply.json").read_text())
    assert record["schema_version"] == 1
    assert record["apply_method"] == "merge"
    assert record["apply_previous_head"] == base
    assert record["apply_commit"] == applied
    assert record["operator_branch"] == "main"
    assert record["kept_branch"] is True
    run = json.loads((chain["task_dir"] / "result.json").read_text())
    assert run["applied_commit"] == applied


def test_apply_merge_refuses_a_moved_operator_head(chain):
    repo, base = chain["repo"], chain["base"]
    (repo / "operator.txt").write_text("operator commit\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "operator commit on main")
    moved = _rev(repo, "HEAD")

    with pytest.raises(apply_mod.ApplyRefusal) as exc:
        apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=chain["tasks"],
                        merge=True)
    assert exc.value.code == "E_SEQ_APPLY_HEAD_MOVED"
    assert base in exc.value.detail and moved in exc.value.detail
    assert "git merge seq/task-1" in exc.value.detail
    # Nothing moved and no merge commit was created.
    assert _rev(repo, "HEAD") == moved
    assert _parents(repo, moved) == [base]
    assert _rev(repo, BRANCH) == chain["tip"]
    assert not (chain["task_dir"] / "seq" / "apply.json").exists()


def test_apply_merge_refuses_a_moved_chain_tip(repo):
    base = _rev(repo, "HEAD")
    original_tip = _chain_branch(repo)
    task_dir = _record(repo, operator_head=base, winner_commit=original_tip)
    _git(repo, "checkout", "-q", BRANCH)
    (repo / "late.txt").write_text("late\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "someone moved the chain branch")
    moved_tip = _rev(repo, "HEAD")
    _git(repo, "checkout", "-q", "main")

    with pytest.raises(apply_mod.ApplyRefusal) as exc:
        apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=repo / "tasks",
                        merge=True)
    assert exc.value.code == "E_SEQ_GIT_VIOLATION"
    assert original_tip in exc.value.detail and moved_tip in exc.value.detail
    assert _rev(repo, "HEAD") == base  # the operator branch did not move
    assert _rev(repo, BRANCH) == moved_tip
    assert not (task_dir / "seq" / "apply.json").exists()


def test_apply_merge_delete_branch_removes_refs_only_after_containment(repo):
    base = _rev(repo, "HEAD")
    tip = _chain_branch(repo)
    _git(repo, "update-ref", "refs/seq/task-1/step-1", tip)
    task_dir = _record(repo, operator_head=base, winner_commit=tip)

    result = apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=repo / "tasks",
                             keep_branch=False, merge=True)
    applied = _rev(repo, "HEAD")
    # The result was verified to contain the winner before the refs went away.
    assert _contains(repo, tip, applied)
    assert result["kept_branch"] is False
    assert result["apply_commit"] == applied
    assert _parents(repo) == [base, tip]
    # After the apply, the winner is reachable only from the merge commit: the
    # chain refs were deleted only because containment had already been proven.
    assert _git(repo, "rev-parse", "--verify", "--quiet", BRANCH,
                check=False).returncode != 0
    refs = _git(repo, "for-each-ref", "--format=%(refname)",
                "refs/seq/task-1/").stdout.split()
    assert refs == []
    record = json.loads((task_dir / "seq" / "apply.json").read_text())
    assert record["apply_method"] == "merge"
    assert record["kept_branch"] is False


def test_apply_merge_keeps_the_branch_when_the_result_loses_the_winner(repo):
    """Containment is checked before success and before `--delete-branch`.

    A real `post-merge` hook rewrites the operator branch after git merges, so
    the command's result no longer contains the winner. The apply must fail and
    the chain branch and retention refs must survive.
    """
    base = _rev(repo, "HEAD")
    tip = _chain_branch(repo)
    _git(repo, "update-ref", "refs/seq/task-1/step-1", tip)
    task_dir = _record(repo, operator_head=base, winner_commit=tip)
    hook = repo / ".git" / "hooks" / "post-merge"
    hook.write_text(
        "#!/bin/sh\n"
        "git reset --hard %s\n"
        "git -c user.name=hook -c user.email=hook@example.invalid "
        "commit --allow-empty -qm 'hook moved the branch'\n" % base,
        encoding="utf-8")
    hook.chmod(0o755)

    with pytest.raises(apply_mod.ApplyError) as exc:
        apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=repo / "tasks",
                        keep_branch=False, merge=True)
    assert "does not contain the recorded winner" in str(exc.value)
    # The chain branch and the retention ref were not deleted.
    assert _rev(repo, BRANCH) == tip
    assert _rev(repo, "refs/seq/task-1/step-1") == tip
    assert not _contains(repo, tip)
    assert not (task_dir / "seq" / "apply.json").exists()


def test_apply_delete_branch_removes_the_branch_and_retention_refs(repo):
    base = _rev(repo, "HEAD")
    tip = _chain_branch(repo)
    _git(repo, "update-ref", "refs/seq/task-1/step-1", tip)
    task_dir = _record(repo, operator_head=base, winner_commit=tip)

    result = apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=repo / "tasks",
                             keep_branch=False)
    assert result["kept_branch"] is False
    assert _rev(repo, "HEAD") == tip
    assert _git(repo, "rev-parse", "--verify", "--quiet", BRANCH,
                check=False).returncode != 0
    refs = _git(repo, "for-each-ref", "--format=%(refname)",
                "refs/seq/task-1/").stdout.split()
    assert refs == []
    record = json.loads((task_dir / "seq" / "apply.json").read_text())
    assert record["kept_branch"] is False


def test_apply_keep_branch_keeps_the_branch_and_retention_refs(repo):
    base = _rev(repo, "HEAD")
    tip = _chain_branch(repo)
    _git(repo, "update-ref", "refs/seq/task-1/step-1", tip)
    _record(repo, operator_head=base, winner_commit=tip)
    apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=repo / "tasks")
    assert _rev(repo, BRANCH) == tip
    assert _rev(repo, "refs/seq/task-1/step-1") == tip


# ── refusals: nothing moves, the branch survives ────────────────────────────


def _assert_refused(chain, code: str):
    repo, base = chain["repo"], chain["base"]
    with pytest.raises(apply_mod.ApplyRefusal) as exc:
        apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=chain["tasks"])
    assert exc.value.code == code
    # Nothing moved and the chain branch is intact.
    assert _rev(repo, "HEAD") == base
    assert _rev(repo, BRANCH) == chain["tip"]
    assert not (chain["task_dir"] / "seq" / "apply.json").exists()
    return exc.value


def test_apply_refuses_a_dirty_tree(chain):
    (chain["repo"] / "dirty.txt").write_text("operator edit\n", encoding="utf-8")
    refusal = _assert_refused(chain, "E_SEQ_DIRTY_TREE")
    assert "not clean" in refusal.detail


def test_apply_refuses_a_moved_head(chain):
    repo = chain["repo"]
    (repo / "operator.txt").write_text("operator commit\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "operator commit on main")
    moved = _rev(repo, "HEAD")
    with pytest.raises(apply_mod.ApplyRefusal) as exc:
        apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=chain["tasks"])
    assert exc.value.code == "E_SEQ_APPLY_HEAD_MOVED"
    # The refusal names the launch base, the current head and the manual command.
    assert chain["base"] in exc.value.detail
    assert moved in exc.value.detail
    assert "git merge seq/task-1" in exc.value.detail
    assert _rev(repo, "HEAD") == moved
    assert _rev(repo, BRANCH) == chain["tip"]


def test_apply_refuses_a_detached_head(chain):
    repo = chain["repo"]
    _git(repo, "checkout", "-q", "--detach", chain["base"])
    with pytest.raises(apply_mod.ApplyRefusal) as exc:
        apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=chain["tasks"])
    assert exc.value.code == "E_SEQ_APPLY_HEAD_MOVED"
    assert "detached" in exc.value.detail
    assert _rev(repo, "HEAD") == chain["base"]


def test_apply_refuses_a_moved_chain_tip(repo):
    base = _rev(repo, "HEAD")
    original_tip = _chain_branch(repo)
    task_dir = _record(repo, operator_head=base, winner_commit=original_tip)
    _git(repo, "checkout", "-q", BRANCH)
    (repo / "late.txt").write_text("late\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "someone moved the chain branch")
    moved_tip = _rev(repo, "HEAD")
    _git(repo, "checkout", "-q", "main")
    assert moved_tip != original_tip
    with pytest.raises(apply_mod.ApplyRefusal) as exc:
        apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=repo / "tasks")
    assert exc.value.code == "E_SEQ_GIT_VIOLATION"
    assert original_tip in exc.value.detail and moved_tip in exc.value.detail
    assert _rev(repo, "HEAD") == base
    assert not (task_dir / "seq" / "apply.json").exists()


def test_apply_refuses_when_the_operator_is_on_the_chain_branch(repo):
    base = _rev(repo, "HEAD")
    tip = _chain_branch(repo)
    # A operator_head of the branch tip is the only way to reach precondition 4
    # with precondition 3 satisfied: the tree is on seq/<id> at the launch base.
    _record(repo, operator_head=tip, winner_commit=tip)
    _git(repo, "checkout", "-q", BRANCH)
    with pytest.raises(apply_mod.ApplyRefusal) as exc:
        apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=repo / "tasks")
    assert exc.value.code == "E_SEQ_GIT_VIOLATION"
    assert "chain branch" in exc.value.detail
    assert _rev(repo, "HEAD") == tip


def test_apply_refuses_with_nothing_to_apply(repo):
    tasks = repo / "tasks"
    (tasks / TASK_ID).mkdir(parents=True)
    with pytest.raises(apply_mod.ApplyRefusal) as exc:
        apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=tasks)
    assert exc.value.code == "E_SEQ_NOTHING_TO_APPLY"


@pytest.mark.parametrize("status,winner", [
    ("no_improvement", "tip"),
    ("skipped", "tip"),
    ("aborted", "tip"),
    ("completed", None),
])
def test_apply_refuses_a_run_with_no_applicable_winner(repo, status, winner):
    base = _rev(repo, "HEAD")
    tip = _chain_branch(repo)
    _record(repo, operator_head=base,
            winner_commit=(tip if winner else None), status=status)
    with pytest.raises(apply_mod.ApplyRefusal) as exc:
        apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=repo / "tasks")
    assert exc.value.code == "E_SEQ_NOTHING_TO_APPLY"


def test_apply_requires_a_clean_tree_only_when_configured(repo):
    base = _rev(repo, "HEAD")
    tip = _chain_branch(repo)
    _record(repo, operator_head=base, winner_commit=tip,
            settings={"apply_requires_clean_tree": False})
    (repo / "untracked.txt").write_text("x\n", encoding="utf-8")
    result = apply_mod.apply(TASK_ID, repo_root=repo, tasks_dir=repo / "tasks")
    assert result["applied"] is True and _rev(repo, "HEAD") == tip


# ── the CLI verb ────────────────────────────────────────────────────────────


def test_cli_apply_exits_0_and_prints_the_payload(chain, monkeypatch, capsys):
    monkeypatch.setattr(cli, "tasks_root", lambda: chain["tasks"])
    monkeypatch.chdir(chain["repo"])
    code = cli.main(["apply", TASK_ID, "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["applied"] is True
    assert payload["apply_commit"] == chain["tip"]
    assert _rev(chain["repo"], "HEAD") == chain["tip"]


def test_cli_apply_delete_branch_flag(chain, monkeypatch, capsys):
    monkeypatch.setattr(cli, "tasks_root", lambda: chain["tasks"])
    monkeypatch.chdir(chain["repo"])
    code = cli.main(["apply", TASK_ID, "--delete-branch", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["kept_branch"] is False
    assert _rev(chain["repo"], "HEAD") == chain["tip"]
    assert _git(chain["repo"], "rev-parse", "--verify", "--quiet", BRANCH,
                check=False).returncode != 0


def test_cli_apply_merge_flag(chain, monkeypatch, capsys):
    monkeypatch.setattr(cli, "tasks_root", lambda: chain["tasks"])
    monkeypatch.chdir(chain["repo"])
    code = cli.main(["apply", TASK_ID, "--merge", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["apply_method"] == "merge"
    applied = _rev(chain["repo"], "HEAD")
    assert payload["apply_commit"] == applied
    assert _parents(chain["repo"]) == [chain["base"], chain["tip"]]


def test_cli_apply_merge_help_mentions_the_opt_in(capsys):
    parser = cli.build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["apply", "--help"])
    help_text = capsys.readouterr().out
    assert "--merge" in help_text
    assert "git merge --no-ff" in help_text


def test_cli_apply_refusal_exits_2_with_the_named_code(chain, monkeypatch, capsys):
    (chain["repo"] / "dirty.txt").write_text("x\n", encoding="utf-8")
    monkeypatch.setattr(cli, "tasks_root", lambda: chain["tasks"])
    monkeypatch.chdir(chain["repo"])
    code = cli.main(["apply", TASK_ID, "--json"])
    assert code == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["applied"] is False
    assert payload["error"]["code"] == "E_SEQ_DIRTY_TREE"
    assert _rev(chain["repo"], "HEAD") == chain["base"]


# ── the console route (POST /api/v3/research/apply) ────────────────────────


def test_apply_route_registered():
    assert "research/apply" in ask_routes.ROUTES_EXTENSION
    route = ask_routes.ROUTES_EXTENSION["research/apply"]
    assert route["method"] == "POST"
    assert route["path"] == "/api/v3/research/apply"
    assert route["handler"] is ask_routes.h_research_apply


def test_apply_route_fast_forwards(chain, monkeypatch):
    monkeypatch.setattr(ask_routes, "_tasks_dir", lambda: chain["tasks"])
    monkeypatch.chdir(chain["repo"])
    status, reply = ask_routes.h_research_apply({"task_id": TASK_ID})
    assert status == 200, reply
    payload = reply["payload"]
    assert payload["applied"] is True
    assert payload["commit"] == chain["tip"]
    assert payload["branch_deleted"] is False
    assert payload["operator_branch"] == "main"
    assert "fast-forwarded main to %s" % chain["tip"] in payload["message"]
    assert _rev(chain["repo"], "HEAD") == chain["tip"]
    assert (chain["task_dir"] / "seq" / "apply.json").is_file()


def test_apply_route_refusal_is_a_4xx_with_the_code(chain, monkeypatch):
    (chain["repo"] / "dirty.txt").write_text("x\n", encoding="utf-8")
    monkeypatch.setattr(ask_routes, "_tasks_dir", lambda: chain["tasks"])
    monkeypatch.chdir(chain["repo"])
    status, reply = ask_routes.h_research_apply({"task_id": TASK_ID})
    assert status == 409
    payload = reply["payload"]
    assert payload["applied"] is False
    assert payload["error"]["code"] == "E_SEQ_DIRTY_TREE"
    assert _rev(chain["repo"], "HEAD") == chain["base"]


def test_apply_route_refuses_a_malformed_body(chain, monkeypatch):
    monkeypatch.setattr(ask_routes, "_tasks_dir", lambda: chain["tasks"])
    status, reply = ask_routes.h_research_apply({"task_id": "../escape"})
    assert status == 400
    assert "task_id" in reply["fields"]
    status, reply = ask_routes.h_research_apply({"task_id": TASK_ID,
                                                 "delete_branch": "yes"})
    assert status == 400
    assert "delete_branch" in reply["fields"]


def test_apply_route_delete_branch(chain, monkeypatch):
    monkeypatch.setattr(ask_routes, "_tasks_dir", lambda: chain["tasks"])
    monkeypatch.chdir(chain["repo"])
    status, reply = ask_routes.h_research_apply({"task_id": TASK_ID,
                                                 "delete_branch": True})
    assert status == 200, reply
    assert reply["payload"]["branch_deleted"] is True
    assert _rev(chain["repo"], "HEAD") == chain["tip"]
    assert _git(chain["repo"], "rev-parse", "--verify", "--quiet", BRANCH,
                check=False).returncode != 0

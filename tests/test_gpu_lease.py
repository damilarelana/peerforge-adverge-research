"""The cross-process GPU lease (PART 391, corrected by PART 392)."""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import gpu_lease


def test_classify_url_separates_heavy_local_and_cloud():
    assert gpu_lease.classify_url("http://127.0.0.1:47831/v1") == "heavy"
    assert gpu_lease.classify_url("http://localhost:47831") == "heavy"
    assert gpu_lease.classify_url("http://strata:47831/v1") == "heavy"
    # The two tuned engines hold the whole card (local-llm briefs): Strata on
    # 8080 and Magnitude on 10100 are both heavy.
    assert gpu_lease.classify_url("http://127.0.0.1:8080/v1") == "heavy"
    assert gpu_lease.classify_url("http://127.0.0.1:10100/inference/v1") == "heavy"
    for url in ("http://127.0.0.1:11434", "http://localhost:8000/v1",
                "http://127.0.0.1:8081/v1"):
        assert gpu_lease.classify_url(url) == "local"
    assert gpu_lease.classify_url("https://api.deepseek.com/v1") is None


def test_a_remote_host_on_a_local_port_takes_no_lease():
    """The old rule leased any URL whose port was 8000/8080/11434."""
    for url in ("http://example.com:8000/v1",
                "https://api.together.xyz:8080/v1",
                "http://10.0.0.5:11434/v1"):
        assert gpu_lease.classify_url(url) is None, url


def test_a_dotted_strata_name_is_remote_not_heavy():
    """The old rule leased any host whose name contained "strata"."""
    assert gpu_lease.classify_url("https://strata.example.com/v1") is None
    assert gpu_lease.classify_url("https://api.strata-cloud.dev/v1") is None


def test_the_environment_allowlists_name_an_explicit_host(monkeypatch):
    monkeypatch.setenv("PEERFORGE_GPU_LEASE_LOCAL_HOSTS", "gpu-box.lan, other.lan")
    monkeypatch.setenv("PEERFORGE_GPU_LEASE_HEAVY_HOSTS", "strata-box.lan")
    assert gpu_lease.classify_url("http://gpu-box.lan:9999") == "local"
    assert gpu_lease.classify_url("http://other.lan") == "local"
    assert gpu_lease.classify_url("http://strata-box.lan:47831") == "heavy"
    # The built-in classes still hold with an allowlist set.
    assert gpu_lease.classify_url("http://localhost:11434") == "local"
    assert gpu_lease.classify_url("https://api.deepseek.com/v1") is None


def test_a_heavy_lease_excludes_a_local_caller(tmp_path: Path):
    path = tmp_path / "gpu.lock"
    ctx = mp.get_context("fork")
    ready = ctx.Event()
    release = ctx.Event()

    def holder():
        with gpu_lease.acquire("heavy", 5, path):
            ready.set()
            release.wait(10)

    process = ctx.Process(target=holder)
    process.start()
    try:
        assert ready.wait(5)
        with pytest.raises(gpu_lease.LeaseTimeout):
            gpu_lease.acquire("local", 0.2, path)
    finally:
        release.set()
        process.join(5)
        if process.is_alive():
            process.terminate()
    with gpu_lease.acquire("local", 1, path):
        pass


def test_local_callers_share_the_lease(tmp_path: Path):
    path = tmp_path / "gpu.lock"
    ctx = mp.get_context("fork")
    ready = ctx.Event()
    release = ctx.Event()

    def holder():
        with gpu_lease.acquire("local", 5, path):
            ready.set()
            release.wait(10)

    process = ctx.Process(target=holder)
    process.start()
    try:
        assert ready.wait(5)
        with gpu_lease.acquire("local", 0.5, path):
            pass
    finally:
        release.set()
        process.join(5)
        if process.is_alive():
            process.terminate()


def test_for_url_is_null_for_cloud_and_leased_for_local(tmp_path: Path):
    path = tmp_path / "gpu.lock"
    with gpu_lease.for_url("https://api.deepseek.com/v1", path=path):
        assert not path.exists()
    with gpu_lease.for_url("http://127.0.0.1:11434", timeout=1, path=path):
        assert path.exists()


def test_status_reports_a_free_lock_and_an_unknown_mode_is_refused(tmp_path: Path):
    path = tmp_path / "gpu.lock"
    info = gpu_lease.status(path)
    assert info["held"] is False and info["available"] is True
    assert info["loopback_hosts"]
    with pytest.raises(ValueError):
        gpu_lease.Lease("turbo", 0.1, path)


def test_wrap_argv_keeps_every_element_and_names_the_mode(tmp_path: Path):
    argv = ["/bin/echo", "a b", "--flag"]
    wrapped = gpu_lease.wrap_argv(argv, "local", timeout=3)
    assert wrapped[0] == sys.executable
    assert wrapped[1] == str(Path(gpu_lease.__file__).resolve())
    assert wrapped[2] == "run"
    assert "--mode" in wrapped and "local" in wrapped
    assert wrapped[wrapped.index("--") + 1:] == argv
    with pytest.raises(ValueError):
        gpu_lease.wrap_argv([], "local")
    with pytest.raises(ValueError):
        gpu_lease.wrap_argv(["true"], "turbo")


def test_the_lease_is_derived_from_a_named_local_base_url():
    assert gpu_lease.lease_mode_for(
        {"api_base": "http://127.0.0.1:11434/v1"}) == "local"
    assert gpu_lease.lease_mode_for(
        {"api_base": "http://strata:47831/v1"}) == "heavy"
    assert gpu_lease.lease_mode_for(
        {"api_base": "https://api.deepseek.com/v1"}) == ""
    # An explicit declaration wins over the endpoint.
    assert gpu_lease.lease_mode_for(
        {"gpu_lease": "heavy", "api_base": "http://127.0.0.1:11434"}) == "heavy"
    with pytest.raises(ValueError):
        gpu_lease.lease_mode_for({"gpu_lease": "cloud"})


def test_wrap_for_agent_is_opt_in():
    agent = {"gpu_lease": "heavy"}
    wrapped, mode = gpu_lease.wrap_for_agent(agent, ["true"], timeout=5)
    assert mode == "heavy"
    assert wrapped[wrapped.index("--") + 1:] == ["true"]
    plain, mode = gpu_lease.wrap_for_agent({}, ["true"], timeout=5)
    assert plain == ["true"] and mode == ""
    with pytest.raises(ValueError):
        gpu_lease.wrap_for_agent({"gpu_lease": "cloud"}, ["true"], timeout=5)


def test_the_cli_wrapper_blocks_while_a_heavy_lease_is_held(tmp_path: Path):
    path = tmp_path / "gpu.lock"
    marker = tmp_path / "ran"
    ctx = mp.get_context("fork")
    ready = ctx.Event()
    release = ctx.Event()

    def holder():
        with gpu_lease.acquire("heavy", 5, path):
            ready.set()
            release.wait(10)

    process = ctx.Process(target=holder)
    process.start()
    writer = [sys.executable, "-c",
              "open(%r, 'w').write('x')" % str(marker)]
    try:
        assert ready.wait(5)
        blocked = subprocess.run(
            gpu_lease.wrap_argv(writer, "local", timeout=0.3, path=path),
            capture_output=True, text=True, timeout=10)
        assert blocked.returncode == gpu_lease.TIMEOUT_EXIT, blocked.stderr
        assert not marker.exists()
    finally:
        release.set()
        process.join(5)
        if process.is_alive():
            process.terminate()
    allowed = subprocess.run(
        gpu_lease.wrap_argv(writer, "local", timeout=5, path=path),
        capture_output=True, text=True, timeout=10)
    assert allowed.returncode == 0, allowed.stderr
    assert marker.exists()


def test_the_environment_path_override_needs_the_trusted_switch(
        tmp_path: Path, monkeypatch):
    target = tmp_path / "other.lock"
    monkeypatch.setenv("PEERFORGE_GPU_LEASE", str(target))
    monkeypatch.delenv("PEERFORGE_GPU_LEASE_ALLOW_ENV", raising=False)
    assert gpu_lease.lease_path() == gpu_lease.DEFAULT_PATH.expanduser()
    monkeypatch.setenv("PEERFORGE_GPU_LEASE_ALLOW_ENV", "1")
    assert gpu_lease.lease_path() == target
    assert gpu_lease.describe()["env_override_ignored"] is False


def test_a_discovered_host_file_is_an_authoritative_allowlist(
        tmp_path: Path, monkeypatch):
    hosts = tmp_path / "hosts.json"
    hosts.write_text(json.dumps({"hosts": {"gpu-box.lan": "local",
                                           "strata-box.lan": "heavy"}}))
    monkeypatch.setenv("PEERFORGE_GPU_HOSTS", str(hosts))
    assert gpu_lease.classify_url("http://gpu-box.lan:9999") == "local"
    assert gpu_lease.classify_url("http://strata-box.lan:1234") == "heavy"
    assert gpu_lease.load_hosts() == {"gpu-box.lan": "local",
                                     "strata-box.lan": "heavy"}


def test_discover_probes_an_endpoint_and_proposes_its_host():
    import http.server
    import threading

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'{"data":[{"id":"m"}]}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            return

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        proposals = gpu_lease.discover(["http://127.0.0.1:%d/v1" % port],
                                       timeout=2)
        assert proposals and proposals[0]["host"] == "127.0.0.1"
        assert proposals[0]["mode"] == "local"
    finally:
        server.shutdown()
        server.server_close()


def _hold(mode, path, ready, release):
    with gpu_lease.acquire(mode, 5, path):
        ready.set()
        release.wait(10)


def test_the_directory_fallback_shares_local_and_excludes_heavy(
        tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PEERFORGE_GPU_LEASE_BACKEND", "directory")
    path = tmp_path / "gpu.lock"
    assert gpu_lease.describe(path)["backend"] == "directory"
    ctx = mp.get_context("fork")
    ready, release = ctx.Event(), ctx.Event()
    process = ctx.Process(target=_hold, args=("local", path, ready, release))
    process.start()
    try:
        assert ready.wait(5)
        # Two local callers share the fallback lock.
        with gpu_lease.acquire("local", 1, path):
            pass
    finally:
        release.set()
        process.join(5)
        if process.is_alive():
            process.terminate()
    ready, release = ctx.Event(), ctx.Event()
    process = ctx.Process(target=_hold, args=("heavy", path, ready, release))
    process.start()
    try:
        assert ready.wait(5)
        with pytest.raises(gpu_lease.LeaseTimeout):
            gpu_lease.acquire("local", 0.2, path)
    finally:
        release.set()
        process.join(5)
        if process.is_alive():
            process.terminate()
    with gpu_lease.acquire("local", 1, path):
        pass


def test_a_dead_pid_holder_is_reaped_before_the_age_limit(
        tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PEERFORGE_GPU_LEASE_BACKEND", "directory")
    path = tmp_path / "gpu.lock"
    base = path.with_name(path.name + ".rw")
    (base / "readers").mkdir(parents=True)
    (base / "readers" / "dead-1").write_text("999999", encoding="utf-8")
    with gpu_lease.acquire("heavy", 1, path):
        pass
    assert not (base / "readers" / "dead-1").exists()


def test_a_live_pid_holder_is_not_reaped(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PEERFORGE_GPU_LEASE_BACKEND", "directory")
    path = tmp_path / "gpu.lock"
    base = path.with_name(path.name + ".rw")
    (base / "readers").mkdir(parents=True)
    live = base / "writer"
    live.write_text(str(os.getpid()), encoding="utf-8")
    try:
        with pytest.raises(gpu_lease.LeaseTimeout):
            gpu_lease.acquire("local", 0.2, path)
    finally:
        live.unlink(missing_ok=True)
    with gpu_lease.acquire("local", 1, path):
        pass


def test_an_endpoint_hidden_in_the_command_or_env_is_still_leased():
    assert gpu_lease.lease_mode_for(
        {"command": "runner --base-url http://127.0.0.1:11434/v1"}) == "local"
    assert gpu_lease.lease_mode_for(
        {"exec": ["runner", "--host", "localhost:8000"]}) == "local"
    assert gpu_lease.lease_mode_for(
        {"env": {"OPENAI_BASE_URL": "http://strata:47831/v1"}}) == "heavy"
    assert gpu_lease.lease_mode_for(
        {"command": "runner --base-url https://api.deepseek.com/v1"}) == ""
    # An explicit declaration still wins over a scanned endpoint.
    assert gpu_lease.lease_mode_for(
        {"gpu_lease": "local",
         "command": "runner --base-url http://strata:47831/v1"}) == "local"


def test_discover_scans_a_bounded_cidr_and_reads_records(tmp_path: Path):
    import http.server
    import threading

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'{"data":[{"id":"m"}]}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            return

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        proposals = gpu_lease.discover(
            [], timeout=2, cidr="127.0.0.1/32", ports=[port])
        assert any(row.get("host") == "127.0.0.1" for row in proposals)
    finally:
        server.shutdown()
        server.server_close()
    records = tmp_path / "records.json"
    records.write_text(json.dumps({
        "providers": [{"base_url": "http://127.0.0.1:11434/v1"},
                      {"base_url": "https://api.deepseek.com/v1"}]}))
    urls = gpu_lease._urls_from_records(records)
    assert urls == ["http://127.0.0.1:11434/v1", "https://api.deepseek.com/v1"]


def test_a_discovery_plan_can_auto_write_the_allowlist(tmp_path: Path,
                                                       monkeypatch):
    import http.server
    import threading

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'{"data":[{"id":"m"}]}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            return

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    hosts = tmp_path / "hosts.json"
    monkeypatch.setenv("PEERFORGE_GPU_HOSTS", str(hosts))
    plan = tmp_path / "plan.json"
    try:
        port = server.server_address[1]
        plan.write_text(json.dumps({
            "urls": ["http://127.0.0.1:%d/v1" % port],
            "auto_write": True}))
        assert gpu_lease.main(["discover", "--plan", str(plan)]) == 0
        assert gpu_lease.load_hosts(hosts) == {"127.0.0.1": "local"}
    finally:
        server.shutdown()
        server.server_close()

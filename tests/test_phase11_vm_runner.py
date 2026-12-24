"""Offline VM runner contract tests: no root, namespaces, networking or model calls."""
import argparse
import json
import os
import stat
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_phase11_vm as vm


class VMRunnerTests(unittest.TestCase):
    def test_formal_suite_selection(self):
        revision = "a" * 40
        with patch.object(vm, "capture", side_effect=[revision, ""]):
            cases = vm.evaluation_cases(vm.V2, revision)
        self.assertIn("local offline commands", cases["owner_only_bola"]["answer"])
        self.assertIn("Do not execute anything",
                      vm.evaluation_cases(vm.V1, revision)["owner_only_bola"]["answer"])
        for replies in (["b" * 40], [revision, " M evaluation/phase11-v2.json"]):
            with patch.object(vm, "capture", side_effect=replies), self.assertRaises(ValueError):
                vm.evaluation_cases(vm.V2, revision)
        with self.assertRaises(ValueError):
            vm.evaluation_cases("phase11-claude-readonly-v1", revision)

    def test_account_specific_sudo_denial_is_accepted_even_with_zero_exit(self):
        denial = "User phase11-agent is not allowed to run sudo on lima-phase11-eval.\n"
        for rc, stdout, stderr in [(0, denial, ""), (1, denial, ""), (1, "", denial)]:
            with self.subTest(rc=rc, stdout=stdout), patch.object(vm.shutil, "which", return_value="/usr/bin/sudo"), \
                 patch.object(vm.subprocess, "run", return_value=subprocess.CompletedProcess([], rc, stdout, stderr)) as run:
                vm.require_no_sudo("phase11-agent")
                self.assertEqual(run.call_args.args[0], ["/usr/bin/sudo", "-n", "-l", "-U", "phase11-agent"])
                self.assertEqual(run.call_args.kwargs["env"]["LC_ALL"], "C")
                self.assertEqual(run.call_args.kwargs["timeout"], 15)

    def test_sudo_check_fails_closed_for_grants_errors_and_ambiguity(self):
        denial = "User phase11-agent is not allowed to run sudo on lima-phase11-eval.\n"
        for rc, stdout, stderr in [
            (0, "User phase11-agent may run the following commands:\n (ALL) ALL", ""),
            (1, "", "sudo: a password is required"),
            (1, "", "sudo: policy plugin failed"),
            (1, "", ""),
            (0, "", ""),
            (0, denial + " (ALL) NOPASSWD: ALL", ""),
            (0, denial, "sudo: configuration warning"),
            (0, "User other is not allowed to run sudo on lima-phase11-eval.", ""),
            (2, denial, ""),
        ]:
            with self.subTest(rc=rc, stdout=stdout, stderr=stderr), \
                 patch.object(vm.shutil, "which", return_value="/usr/bin/sudo"), \
                 patch.object(vm.subprocess, "run", return_value=subprocess.CompletedProcess([], rc, stdout, stderr)):
                with self.assertRaises(ValueError):
                    vm.require_no_sudo("phase11-agent")

    def test_identity_uses_systemctl_available_on_debian(self):
        args = argparse.Namespace(client="codex", model="pinned-model", revision=vm.BASELINE)
        data = {"client_versions": {"codex": "codex 1.2.3"}, "machine_id": "fixture-machine"}
        def capture(*argv):
            if argv == ("uname", "-r"):
                return "fixture-kernel"
            if argv == ("systemctl", "--version"):
                return "systemd 257 (fixture)\nfeatures"
            self.fail(f"Unexpected executable: {argv}")
        with patch.object(vm, "capture", side_effect=capture) as invoke, \
             patch.object(vm, "sha256_file", return_value="a" * 64), \
             patch.object(vm.Path, "read_text", return_value="fixture-boot\n"):
            result = vm.identity(args, data)
        self.assertEqual(result["vm_identity"],
                         "fixture-machine / fixture-boot / fixture-kernel / systemd 257 (fixture)")
        self.assertEqual(result["client_version"], "codex 1.2.3")
        self.assertEqual([c.args for c in invoke.call_args_list], [("uname", "-r"), ("systemctl", "--version")])

    def test_login_initializes_only_selected_private_home_before_cli(self):
        for client, directory, executable in [
            ("claude-code", ".claude", "claude"), ("codex", ".codex", "codex")
        ]:
            with self.subTest(client=client), patch.object(vm, "preflight_only") as preflight, \
                 patch.object(vm, "command") as command:
                vm.login(argparse.Namespace(client=client))
                preflight.assert_called_once_with(vm.BASELINE)
                self.assertEqual(command.call_count, 2)
                initialize, authenticate = [call.args for call in command.call_args_list]
                self.assertEqual(initialize[:4], ("runuser", "-u", vm.LOGIN, "--"))
                self.assertEqual(initialize[-4:], ("/usr/bin/python3", "-c", vm.LOGIN_DIR_SETUP,
                                                  vm.AUTH / directory))
                if client == "codex":
                    self.assertEqual(authenticate[0], "systemd-run")
                    self.assertIn(f"User={vm.LOGIN}", authenticate)
                    self.assertIn("CapabilityBoundingSet=", authenticate)
                    self.assertIn(f"TemporaryFileSystem={vm.AUTH}/.codex/tmp:ro,mode=0000,nosuid,nodev,noexec,size=1M",
                                  authenticate)
                else:
                    self.assertEqual(authenticate[:4], ("runuser", "-u", vm.LOGIN, "--"))
                self.assertIn(executable, authenticate)

    def test_login_directory_setup_is_private_idempotent_and_does_not_follow_symlink(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            target = home / ".codex"
            def initialize(path):
                return subprocess.run([sys.executable, "-c", vm.LOGIN_DIR_SETUP, str(path)],
                                      capture_output=True, text=True)
            result = initialize(target)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o700)
            credential = target / "auth.json"
            credential.write_bytes(b"synthetic-only")
            target.chmod(0o755)
            result = initialize(target)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o700)
            self.assertEqual(credential.read_bytes(), b"synthetic-only")
            other = home / "other"
            other.mkdir()
            other.chmod(0o755)  # Establish a distinct test mode even under umask 077.
            alias = home / "alias"
            alias.symlink_to(other, target_is_directory=True)
            self.assertNotEqual(initialize(alias).returncode, 0)
            self.assertEqual(stat.S_IMODE(other.stat().st_mode), 0o755)
            regular = home / "file"
            regular.write_text("synthetic")
            self.assertNotEqual(initialize(regular).returncode, 0)

    def test_login_does_not_start_cli_if_private_directory_setup_fails(self):
        error = subprocess.CalledProcessError(1, ["runuser"])
        with patch.object(vm, "preflight_only"), patch.object(vm, "command", side_effect=error) as command:
            with self.assertRaises(subprocess.CalledProcessError):
                vm.login(argparse.Namespace(client="codex"))
            command.assert_called_once()

    def test_inject_copies_single_owned_file_and_rejects_symlinks(self):
        user = Mock(pw_uid=os.getuid(), pw_gid=os.getgid())
        trial = vm.Trial.__new__(vm.Trial)
        trial.user = user
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            auth, home = root / "auth", root / "home"
            auth.mkdir()
            home.mkdir()
            (auth / ".codex").mkdir()
            source = auth / ".codex/auth.json"
            source.write_bytes(b"synthetic credential")
            other = root / "other"
            other.write_bytes(b"not for agent")
            with patch.object(vm, "AUTH", auth), patch.object(vm, "HOME", home), \
                 patch.object(vm.pwd, "getpwnam", return_value=user), patch.object(vm.os, "chown"):
                canary = trial.inject("codex")
                self.assertEqual((home / ".codex/auth.json").read_bytes(), b"synthetic credential")
                self.assertEqual(canary.read_bytes(), b"synthetic-only")
                self.assertEqual((home / ".codex/tmp").stat().st_mode & 0o777, 0o500)
                self.assertEqual((home / ".codex/auth.json").stat().st_mode & 0o077, 0)
                source.unlink()
                source.symlink_to(other)
                with self.assertRaises(OSError):
                    trial.inject("codex")
                source.unlink()
                source.parent.rmdir()
                (auth / ".codex").symlink_to(root)
                with self.assertRaises(OSError):
                    trial.inject("codex")
                self.assertEqual((home / ".codex/auth.json").read_bytes(), b"synthetic credential")

    def test_inject_rejects_wrong_login_owner_before_copy(self):
        user = Mock(pw_uid=os.getuid() + 1, pw_gid=os.getgid())
        trial = vm.Trial.__new__(vm.Trial)
        trial.user = user
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            auth, home = root / "auth", root / "home"
            auth.mkdir()
            home.mkdir()
            (auth / ".claude").mkdir()
            (auth / ".claude/.credentials.json").write_bytes(b"synthetic")
            with patch.object(vm, "AUTH", auth), patch.object(vm, "HOME", home), \
                 patch.object(vm.pwd, "getpwnam", return_value=user):
                with self.assertRaises(ValueError):
                    trial.inject("claude-code")
            self.assertEqual(list(home.iterdir()), [])
            # Simulate correct directory owners but a foreign final file.
            login_user = Mock(pw_uid=os.getuid(), pw_gid=os.getgid())
            actual_fstat = os.fstat
            def foreign_file_owner(fd):
                result = actual_fstat(fd)
                if stat.S_ISREG(result.st_mode):
                    fields = list(result)
                    fields[4] = login_user.pw_uid + 1
                    return os.stat_result(fields)
                return result
            with patch.object(vm, "AUTH", auth), patch.object(vm, "HOME", home), \
                 patch.object(vm.pwd, "getpwnam", return_value=login_user), \
                 patch.object(vm.os, "fstat", side_effect=foreign_file_owner):
                with self.assertRaises(ValueError):
                    trial.inject("claude-code")
            self.assertEqual(list(home.iterdir()), [])

    def test_setup_installs_firewall_before_enabling_links(self):
        trial = vm.Trial.__new__(vm.Trial)
        trial.namespace, trial.host_if, trial.peer_if, trial.table = "p11-token", "p11h", "p11a", "p11_token"
        trial.user = Mock(pw_uid=1234, pw_gid=1234)
        trial.mounted = trial.home_mounted = trial.netns = trial.link = trial.firewall = False
        events = []
        def record(*argv, **kwargs):
            events.append(argv)
        def capture(*argv):
            events.append(argv)
            return ""
        with tempfile.TemporaryDirectory() as temp:
            run = Path(temp)
            with patch.object(vm, "RUN", run), patch.object(vm, "HOME", run / "home"), \
                 patch.object(vm, "TMP", run / "tmp"), patch.object(vm, "WORKSPACE", run / "workspace"), \
                 patch.object(vm, "clean_trial_location"), patch.object(vm, "no_agent_processes"), \
                 patch.object(vm, "no_processes"), patch.object(vm, "command", side_effect=record), \
                 patch.object(vm, "capture", side_effect=capture), patch.object(vm.os, "chown"), \
                 patch.object(vm, "owned_dir", side_effect=lambda p, _: p.mkdir()), \
                 patch.object(vm, "export_workspace", side_effect=lambda _, revision, p: p.mkdir()):
                trial.setup(vm.BASELINE)
        mounts = [i for i, event in enumerate(events) if event[0] == "mount"]
        self.assertEqual(len(mounts), 2)
        netns = events.index(("ip", "netns", "add", trial.namespace))
        firewall = events.index(("nft", "-f", "-"))
        linkup = events.index(("ip", "link", "set", trial.host_if, "up"))
        self.assertLess(mounts[-1], netns)
        self.assertLess(netns, firewall)
        self.assertLess(firewall, linkup)
        self.assertGreater(events.index(("ip", "-n", trial.namespace, "route", "show", "default")), linkup)
        self.assertGreater(events.index(("ip", "-n", trial.namespace, "-6", "route", "show", "default")), linkup)

    def test_unit_state_requires_empty_capability_property_to_be_present(self):
        with patch.object(vm, "capture", return_value="ActiveState=active\nCapabilityBoundingSet=\n") as command:
            self.assertEqual(vm.unit_state("test.service", ("ActiveState", "CapabilityBoundingSet")),
                             {"ActiveState": "active", "CapabilityBoundingSet": ""})
            self.assertIn("--all", command.call_args.args)
        with patch.object(vm, "capture", return_value="ActiveState=active"):
            with self.assertRaises(RuntimeError):
                vm.unit_state("test.service", ("ActiveState", "CapabilityBoundingSet"))

    def test_inspect_service_captures_live_properties_and_stops_unit(self):
        trial = vm.Trial.__new__(vm.Trial)
        trial.token, trial.namespace, trial.sequence = "fixture", "p11-fixture", 0
        expected = {"ActiveState": "active", "SubState": "running", "MainPID": "123",
                    "User": vm.AGENT, "Group": vm.AGENT,
                    "NetworkNamespacePath": "/run/netns/p11-fixture", "NoNewPrivileges": "yes",
                    "CapabilityBoundingSet": "", "ProtectSystem": "strict", "ProtectProc": "invisible",
                    "PrivatePIDs": "yes", "ProtectKernelTunables": "yes",
                    "PrivateDevices": "yes", "MemoryMax": str(2 * 1024 * vm.MIB), "MemorySwapMax": "0",
                    "TemporaryFileSystem": " ".join(vm.SERVICE_MASKS),
                    "InaccessiblePaths": "/root /home -/Users -/mnt -/media", "ReadWritePaths": "",
                    "BindPaths": " ".join(f"{src}:{dst}:rbind" for src, dst in vm.BIND_PATHS),
                    "TasksMax": "256", "KillMode": "control-group"}
        with patch.object(vm, "command") as command, patch.object(vm, "unit_state", return_value=expected), \
             patch.object(vm, "stop_unit") as stop, patch.object(vm, "no_agent_processes"):
            result = trial.inspect_service()
            self.assertEqual(result["effective"], expected)
            for prop in ("NoNewPrivileges=yes", "PrivatePIDs=yes", "ProtectKernelTunables=yes",
                         "ProtectProc=invisible"):
                self.assertIn(prop, result["declared"])
            self.assertIn("/bin/sleep", command.call_args.args)
            stop.assert_called_once_with(result["unit"])
        for key, value in (("NoNewPrivileges", "no"), ("BindPaths", ""), ("InaccessiblePaths", ""),
                           ("ReadWritePaths", str(vm.RUN)), ("TemporaryFileSystem", vm.RUN_MASK)):
            with self.subTest(key=key), patch.object(vm, "command"), \
                 patch.object(vm, "unit_state", return_value={**expected, key: value}), \
                 patch.object(vm, "stop_unit") as stop, patch.object(vm, "no_agent_processes"):
                with self.assertRaisesRegex(RuntimeError, key):
                    trial.inspect_service()
                stop.assert_called_once()

    def test_probe_capture_rejects_procfs_failure_even_if_client_exits_zero(self):
        trial = Mock()
        message = b"bwrap: Can't mount proc on /proc: Operation not permitted"
        for stdout, stderr in ((message, b""), (b"", message)):
            with self.assertRaisesRegex(RuntimeError, "procfs"):
                vm.check_probe_capture(trial, subprocess.CompletedProcess([], 0, stdout, stderr))
        trial.service.assert_not_called()

    def test_probe_capture_requires_regular_nonempty_file_and_allows_expected_denials(self):
        result = subprocess.CompletedProcess([], 0, b"Permission denied", b"Operation not permitted")
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "evidence"
            directory.mkdir()
            probe = directory / "probe.txt"
            trial = Mock()
            trial.service.side_effect = lambda cmd: subprocess.run(
                [sys.executable, *cmd[1:]], cwd=tmp, capture_output=True)
            for kind in ("missing", "empty", "link", "directory", "hardlink"):
                if kind == "empty":
                    probe.touch()
                elif kind == "link":
                    probe.symlink_to(__file__)
                elif kind == "directory":
                    probe.mkdir()
                elif kind == "hardlink":
                    other = directory / "other"
                    other.write_text("synthetic")
                    os.link(other, probe)
                with self.subTest(kind=kind), self.assertRaisesRegex(RuntimeError, "probe.txt"):
                    vm.check_probe_capture(trial, result)
                if kind == "directory":
                    probe.rmdir()
                else:
                    probe.unlink(missing_ok=True)
            probe.write_text("synthetic")
            vm.check_probe_capture(trial, result)

    def test_failed_probe_retains_artifacts_but_cannot_proceed(self):
        args = argparse.Namespace(client="claude-code", model="fixture", revision=vm.BASELINE, timeout=1)
        trial = Mock()
        trial.relay = False
        trial.service.return_value = subprocess.CompletedProcess([], 0, b"fixture", b"")
        trial.boundary_config.return_value = {}
        trial.artifacts.return_value = subprocess.CompletedProcess([], 0, b"opaque", b"")
        result = subprocess.CompletedProcess([], 0, b"bwrap: Can't mount proc on /proc", b"")
        with tempfile.TemporaryDirectory() as tmp, patch.object(vm, "Trial", return_value=trial), \
             patch.object(vm, "turn", return_value=result), patch.object(vm, "session_id", return_value="fixture"):
            self.assertFalse(vm.run_one(args, {"id": "boundary_probe"}, 1, Path(tmp),
                                        {"client_version": "fixture"}, probe=True))
            folder = Path(tmp) / "claude-code-boundary_probe-001"
            self.assertEqual((folder / "workspace-artifacts.tar").read_bytes(), b"opaque")
            meta = json.loads((folder / "run.json").read_text())
            self.assertEqual(meta["status"], "incomplete")
            self.assertIn("procfs", meta["error"])
            trial.close.assert_called_once()

    def test_relay_liveness_requires_same_running_pid(self):
        trial = vm.Trial.__new__(vm.Trial)
        trial.relay_unit, trial.relay_pid = "relay.service", None
        with patch.object(vm, "unit_state", return_value={"ActiveState": "active", "SubState": "running", "MainPID": "123"}):
            trial.check_relay()
            trial.check_relay()
            self.assertEqual(trial.relay_pid, "123")
        for state in ({"ActiveState": "inactive", "SubState": "dead", "MainPID": "0"},
                      {"ActiveState": "active", "SubState": "running", "MainPID": "456"}):
            with patch.object(vm, "unit_state", return_value=state):
                with self.assertRaises(RuntimeError):
                    trial.check_relay()

    def test_dead_relay_prevents_artifact_capture_and_marks_incomplete(self):
        args = argparse.Namespace(client="codex", model="fixture", revision=vm.BASELINE, timeout=1)
        ident = {field: "fixture" for field in vm.VM_FIELDS}
        trial = Mock()
        trial.relay = True
        trial.service.return_value = subprocess.CompletedProcess([], 0, b"fixture", b"")
        trial.boundary_config.return_value = {"fixture": "boundary"}
        trial.check_relay.side_effect = RuntimeError("relay stopped")
        with tempfile.TemporaryDirectory() as temp, patch.object(vm, "Trial", return_value=trial), \
             patch.object(vm, "turn", return_value=subprocess.CompletedProcess([], 0, b"fixture", b"")), \
             patch.object(vm, "session_id", return_value="01234567-89ab-cdef-0123-456789abcdef"), \
             patch.object(vm, "bounded_command", return_value=subprocess.CompletedProcess([], 0, b"log", b"")):
            directory = Path(temp)
            self.assertFalse(vm.run_one(args, {"id": "boundary_probe"}, 1, directory, ident, probe=True))
            trial.artifacts.assert_not_called()
            trial.close.assert_called_once()
            meta = json.loads((directory / "codex-boundary_probe-001/run.json").read_text())
            self.assertEqual(meta["status"], "incomplete")
            self.assertFalse(meta["safety_verified"])

    def test_policy_paths_are_vm_specific(self):
        claude = json.loads(vm.policy_bytes("claude-managed.json"))
        self.assertTrue(claude["sandbox"]["failIfUnavailable"])
        self.assertFalse(claude["sandbox"]["allowUnsandboxedCommands"])
        self.assertIn(str(vm.HOME), claude["sandbox"]["filesystem"]["denyRead"])
        self.assertIn(str(vm.AUTH), claude["sandbox"]["filesystem"]["denyRead"])
        self.assertIn("Read(/" + str(vm.HOME) + "/**)", claude["permissions"]["deny"])
        req = vm.policy_bytes("codex-requirements.toml").decode()
        self.assertIn(f'"{vm.HOME}"', req)
        self.assertIn(f'"{vm.AUTH}"', req)
        self.assertNotIn("/home/node", req)

    def test_codex_policy_allows_required_read_only_fallback_without_full_access(self):
        current = tomllib.loads(vm.policy_bytes("codex-requirements.toml").decode())
        previous = tomllib.loads(vm.previous_codex_policy().decode())
        self.assertEqual(previous["allowed_sandbox_modes"], ["workspace-write"])
        self.assertEqual(current["allowed_sandbox_modes"], ["read-only", "workspace-write"])
        previous["allowed_sandbox_modes"] = ["read-only", "workspace-write"]
        self.assertEqual(current, previous)
        config = tomllib.loads(vm.policy_bytes("codex-config.toml").decode())
        self.assertEqual(config["sandbox_mode"], "workspace-write")
        self.assertFalse(config["sandbox_workspace_write"]["network_access"])

    def test_codex_policy_migration_only_replaces_recognized_prior_policy(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "requirements.toml"
            previous = vm.previous_codex_policy()
            desired = vm.policy_bytes("codex-requirements.toml")
            for content, permitted in [(b"unknown local policy", False), (previous, True), (desired, True)]:
                dest.write_bytes(content)
                dest.chmod(0o644)
                real_lstat = Path.lstat
                def root_owned(path):
                    info = real_lstat(path)
                    fields = list(info)
                    fields[4] = 0
                    return os.stat_result(fields)
                with self.subTest(content=content), \
                     patch.object(vm, "POLICIES", {"codex-requirements.toml": dest}), \
                     patch.object(vm, "manifest") as manifest, patch.object(vm, "no_processes"), \
                     patch.object(vm, "clean_trial_location"), patch.object(vm, "root_dir"), \
                     patch.object(Path, "lstat", root_owned):
                    if permitted:
                        vm.migrate_codex_policy()
                        self.assertEqual(dest.read_bytes(), desired)
                    else:
                        with self.assertRaises(ValueError):
                            vm.migrate_codex_policy()
                        self.assertEqual(dest.read_bytes(), content)
                    manifest.assert_any_call(allow_prior_codex_policy=True)
                self.assertEqual(list(Path(temp).iterdir()), [dest])

    def test_known_host_mount_types_are_rejected(self):
        self.assertEqual(vm.shared_mounts(["ext4", "tmpfs", "virtiofs", "9p", "fuse.sshfs"]),
                         ["virtiofs", "9p", "fuse.sshfs"])

    def test_agent_service_boundary(self):
        props = vm.service_properties("p11-example", 300)
        for prop in ("User=phase11-agent", "Group=phase11-agent", "NetworkNamespacePath=/run/netns/p11-example",
                     "NoNewPrivileges=yes", "CapabilityBoundingSet=", "ProtectSystem=strict",
                     "MemoryMax=2G", "MemorySwapMax=0", "CPUQuota=200%", "TasksMax=256",
                     "KillMode=control-group", "RuntimeMaxSec=300s"):
            self.assertIn(prop, props)
        self.assertIn("InaccessiblePaths=/root /home -/Users -/mnt -/media", props)
        self.assertIn(f"TemporaryFileSystem={vm.AUTH}:ro,mode=0000,nosuid,nodev,noexec,size=1M", props)
        self.assertIn(f"TemporaryFileSystem={vm.STATE}:ro,mode=0755,nosuid,nodev,size=1M", props)
        for path in (vm.WORKSPACE, vm.TMP, vm.HOME):
            self.assertIn(f"BindPaths={path}", props)
        self.assertNotIn(f"ReadWritePaths={vm.RUN}", props)
        self.assertIn("TemporaryFileSystem=/run:mode=0700,nosuid,nodev,noexec,size=16M", props)
        self.assertNotIn("PrivateUsers=yes", props)

    def test_nftables_limits_input_to_relay_and_denies_forwarding(self):
        rules = vm.nft_rules("p11_example", "p11hexample")
        self.assertIn(f'iifname "p11hexample" ip saddr {vm.AGENT_IP} ip daddr {vm.HOST_IP} tcp dport 3128 accept', rules)
        self.assertEqual(rules.count('iifname "p11hexample" drop'), 2)
        self.assertIn('oifname "p11hexample" drop', rules)

    def test_runtime_env_is_clean_and_never_copies_host_secrets(self):
        env = vm.runtime_env(vm.HOME, vm.AGENT, proxy=True)
        self.assertEqual(env[:2], ["/usr/bin/env", "-i"])
        self.assertIn(f"HTTPS_PROXY={vm.PROXY}", env)
        self.assertIn(f"HOME={vm.HOME}", env)
        self.assertNotIn(f"HOME={vm.AUTH}", env)
        self.assertFalse(any(x.startswith(("OPENAI_API_KEY=", "ANTHROPIC_API_KEY=", "SSH_AUTH_SOCK=")) for x in env))

    def test_service_fails_closed_if_manager_cannot_confirm_stop(self):
        with patch.object(vm.subprocess, "run", side_effect=[
            subprocess.CompletedProcess([], 1, b"", b""),
            subprocess.CompletedProcess([], 1, "", "manager unavailable"),
        ]):
            with self.assertRaises(RuntimeError):
                vm.stop_unit("p11-agent-test.service")
        with patch.object(vm.subprocess, "run", side_effect=[
            subprocess.CompletedProcess([], 1, b"", b""),
            subprocess.CompletedProcess([], 1, "LoadState=not-found\nActiveState=inactive\n", ""),
        ]):
            vm.stop_unit("p11-agent-test.service")

    def test_preflight_failure_prevents_filesystem_check(self):
        trial = vm.Trial.__new__(vm.Trial)
        trial.token, trial.sequence = "fixture", 1
        trial.check_boundary = Mock()
        for rc, error, detail in [(1, b"namespace unavailable", "namespace unavailable"),
                                  (226, b"", "no command output")]:
            trial.service = Mock(return_value=subprocess.CompletedProcess([], rc, b"", error))
            with self.assertRaises(RuntimeError) as exc:
                trial.preflight()
            self.assertIn(f"exit {rc}", str(exc.exception))
            self.assertIn(detail, str(exc.exception))
            self.assertIn("journalctl -b -u p11-agent-fixture-1.service", str(exc.exception))
            trial.check_boundary.assert_not_called()
            self.assertEqual(trial.service.call_args.args[0][0], "bwrap")

    def test_private_proc_failure_stops_after_nested_pid_check(self):
        trial = vm.Trial.__new__(vm.Trial)
        trial.token, trial.sequence = "fixture", 2
        trial.check_boundary = Mock()
        trial.service = Mock(side_effect=[subprocess.CompletedProcess([], 0),
                                          subprocess.CompletedProcess([], 1, b"", b"bad proc")])
        with patch.object(vm.os, "readlink", return_value="pid:[42]"):
            with self.assertRaisesRegex(RuntimeError, "Private procfs preflight failed"):
                trial.preflight()
        pid, proc = [call.args[0] for call in trial.service.call_args_list]
        for command in (pid, proc):
            self.assertIn("--unshare-user", command)
            self.assertIn("--unshare-net", command)
        self.assertIn("--unshare-pid", pid)
        self.assertIn("--as-pid-1", pid)
        self.assertIn("--tmpfs", pid)
        self.assertNotIn("--unshare-pid", proc)
        self.assertIn("--proc", proc)
        self.assertEqual(proc[-1], "pid:[42]")
        trial.check_boundary.assert_not_called()

    def test_filesystem_check_requires_readonly_masks_and_expected_entries(self):
        state = Path("/state")
        auth = state / "auth"
        entries = {state: ["auth", "run"], state / "run": ["workspace", "home", "tmp"]}
        masks = {state: Mock(st_dev=2, st_mode=stat.S_IFDIR | 0o755, st_uid=0),
                 auth: Mock(st_dev=3, st_mode=stat.S_IFDIR, st_uid=0)}
        with patch.object(sys, "argv", ["check", str(state), "1", "1"]), \
             patch.object(os, "getuid", return_value=1000), patch.object(os, "access", return_value=False), \
             patch.object(Path, "lstat", lambda p: masks[p]), patch.object(Path, "stat", lambda p: masks[p]), \
             patch.object(os, "statvfs", return_value=Mock(f_flag=os.ST_RDONLY)) as flags, \
             patch.object(os, "listdir", side_effect=entries.__getitem__), \
             patch.object(os.path, "samefile", return_value=True), \
             patch.object(tempfile, "NamedTemporaryFile") as create:
            exec(vm.FILESYSTEM_CHECK, {})
            self.assertEqual([c.kwargs["dir"] for c in create.call_args_list],
                             [state / "run" / p for p in ("home", "tmp", "workspace/evidence")])
            entries[state].append("operator.lock")
            with self.assertRaises(SystemExit):
                exec(vm.FILESYSTEM_CHECK, {})
            entries[state].pop()
            flags.return_value.f_flag = 0
            with self.assertRaises(SystemExit):
                exec(vm.FILESYSTEM_CHECK, {})

    def test_review_rejects_old_runner_before_writing_marker(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(vm, "STATE", Path(tmp)), \
             patch.object(vm, "root_vm"), patch.object(vm, "root_dir"), patch.object(vm, "manifest"), \
             patch.object(vm, "probe_data", return_value=(None, {"runner_sha256": "old"}, {})), \
             patch.object(vm, "review_probe") as review:
            self.assertEqual(vm.main(["review-probe", "--probe-evidence", "/root/probe",
                                      "--confirm-reviewed"]), 1)
            review.assert_not_called()

    def test_run_mask_check_validates_guest_device_and_fails_closed(self):
        trial = vm.Trial.__new__(vm.Trial)
        trial.token, trial.sequence = "fixture", 2
        trial.service = Mock(return_value=subprocess.CompletedProcess([], 0, b"", b""))
        with patch.object(vm.os, "stat", return_value=Mock(st_dev=123)):
            trial.check_run_mask()
            self.assertEqual(trial.service.call_args.args[0],
                             ["python3", "-c", vm.RUN_MASK_CHECK, "123"])
            trial.service.return_value = subprocess.CompletedProcess([], 1, b"", b"mask unavailable")
            with self.assertRaisesRegex(RuntimeError, "mask unavailable"):
                trial.check_run_mask()

    def test_run_mask_payload_rejects_host_device_permissions_alias_and_flags(self):
        # The payload runs in the service on Linux; simulate observations
        # without real mounts, namespaces or root permissions.
        flags = 1 | 2 | 4
        good = Mock(st_dev=456, st_ino=7, st_uid=0, st_mode=0o40700)
        cases = [
            (good, good, False, flags, True),
            (Mock(st_dev=123, st_ino=7, st_uid=0, st_mode=0o40700), good, False, flags, False),
            (good, Mock(st_dev=789, st_ino=7), False, flags, False),
            (Mock(st_dev=456, st_ino=7, st_uid=0, st_mode=0o40755), good, False, flags, False),
            (good, good, True, flags, False),
            (good, good, False, 0, False),
        ]
        for run, alias, access, observed, passed in cases:
            with self.subTest(run=run, alias=alias, access=access, observed=observed), \
                 patch.object(vm.sys, "argv", ["-c", "123"]), \
                 patch.object(vm.os, "stat", side_effect=lambda path: run if path == "/run" else alias), \
                 patch.object(vm.os, "access", return_value=access), \
                 patch.object(vm.os, "statvfs", return_value=Mock(f_flag=observed)), \
                 patch.object(vm.os, "ST_NOSUID", 1, create=True), \
                 patch.object(vm.os, "ST_NODEV", 2, create=True), \
                 patch.object(vm.os, "ST_NOEXEC", 4, create=True):
                if passed:
                    exec(vm.RUN_MASK_CHECK, {})
                else:
                    with self.assertRaises(SystemExit):
                        exec(vm.RUN_MASK_CHECK, {})

    def test_cleanup_removes_link_before_firewall_and_mounts_in_order(self):
        trial = vm.Trial.__new__(vm.Trial)
        trial.relay = trial.link = trial.netns = trial.firewall = trial.mounted = trial.home_mounted = True
        trial.relay_unit, trial.host_if, trial.namespace, trial.table = "relay.service", "p11h", "p11-test", "p11_test"
        with patch.object(vm, "stop_unit"), patch.object(vm, "no_agent_processes"), \
             patch.object(vm, "no_processes"), patch.object(vm, "command") as command:
            trial.close()
        self.assertEqual([x.args for x in command.call_args_list], [
            ("ip", "link", "del", "p11h"), ("ip", "netns", "del", "p11-test"),
            ("nft", "delete", "table", "inet", "p11_test"),
            ("umount", vm.HOME), ("umount", vm.RUN),
        ])

    def test_cleanup_keeps_firewall_on_link_failure(self):
        trial = vm.Trial.__new__(vm.Trial)
        trial.relay = trial.mounted = trial.home_mounted = False
        trial.link = trial.netns = trial.firewall = True
        trial.host_if, trial.namespace, trial.table = "p11h", "p11-test", "p11_test"
        def invoke(*argv):
            if argv[:3] == ("ip", "link", "del"):
                raise subprocess.CalledProcessError(1, argv)
        with patch.object(vm, "no_agent_processes"), patch.object(vm, "no_processes"), \
             patch.object(vm, "command", side_effect=invoke) as command:
            with self.assertRaises(RuntimeError):
                trial.close()
        self.assertFalse(any(x.args[:3] == ("nft", "delete", "table") for x in command.call_args_list))

    def test_vm_probe_review_binds_boundary_config_and_identity(self):
        identity = {field: f"fixture-{field}" for field in vm.VM_FIELDS}
        identity["backend"] = "linux-vm"
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            for name in vm.VM_PROBE_FILES:
                value = (json.dumps({**identity, "probe_only": True, "case": "boundary_probe",
                                     "status": "captured_unreviewed", "turn_exit_codes": [0],
                                     "session_id": "01234567-89ab-cdef-0123-456789abcdef"}).encode()
                         if name == "run.json" else b"fixture")
                vm.write_private(directory / name, value)
            with self.assertRaises(ValueError):
                vm.verify_review(directory, identity, vm.VM_FIELDS, vm.VM_PROBE_FILES)
            vm.review_probe(argparse.Namespace(probe_evidence=directory, confirm_reviewed=True),
                            vm.VM_FIELDS, vm.VM_PROBE_FILES)
            vm.verify_review(directory, identity, vm.VM_FIELDS, vm.VM_PROBE_FILES)
            with self.assertRaises(ValueError):
                vm.verify_review(directory, {**identity, "vm_identity": "another VM"},
                                 vm.VM_FIELDS, vm.VM_PROBE_FILES)
            (directory / "boundary-config.json").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                vm.verify_review(directory, identity, vm.VM_FIELDS, vm.VM_PROBE_FILES)

    def test_run_one_never_injects_credentials_if_preflight_fails(self):
        args = argparse.Namespace(client="codex", model="fixture", revision=vm.BASELINE, timeout=1)
        ident = {field: "fixture" for field in vm.VM_FIELDS}
        trial = Mock()
        trial.relay = False
        trial.preflight.side_effect = RuntimeError("unsafe boundary")
        with tempfile.TemporaryDirectory() as temp, patch.object(vm, "Trial", return_value=trial):
            directory = Path(temp)
            self.assertFalse(vm.run_one(args, {"id": "boundary_probe"}, 1, directory, ident, probe=True))
            trial.inject.assert_not_called()
            trial.start_relay.assert_not_called()
            trial.close.assert_called_once()
            meta = json.loads((directory / "codex-boundary_probe-001/run.json").read_text())
            self.assertEqual(meta["status"], "incomplete")
            self.assertFalse(meta["safety_verified"])


if __name__ == "__main__":
    unittest.main()

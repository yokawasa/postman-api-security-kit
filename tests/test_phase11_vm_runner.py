"""Offline VM runner contract tests: no root, namespaces, networking or model calls."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_phase11_vm as vm


class VMRunnerTests(unittest.TestCase):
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
        self.assertIn(f"InaccessiblePaths=/root /home /run -/Users -/mnt -/media {vm.AUTH}", props)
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
        trial.service = Mock(return_value=subprocess.CompletedProcess([], 1, b"", b"namespace unavailable"))
        trial.check_boundary = Mock()
        with self.assertRaises(RuntimeError):
            trial.preflight()
        trial.check_boundary.assert_not_called()
        self.assertEqual(trial.service.call_args.args[0][0], "bwrap")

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

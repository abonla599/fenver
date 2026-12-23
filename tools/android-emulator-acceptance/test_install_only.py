"""Host negative controls only; never contacts ADB or a physical device."""
import unittest
from unittest.mock import patch
import install_only as m

class InstallOnlyTests(unittest.TestCase):
    def test_host_gate(self):
        env = {"GITHUB_ACTIONS":"true", "RUNNER_ENVIRONMENT":"github-hosted",
               "RUNNER_OS":"Linux", "GITHUB_REPOSITORY":m.REPO,
               "GITHUB_REF":m.BRANCH, "GITHUB_EVENT_NAME":"push"}
        m.require_host(env)
        for key, value in (("RUNNER_ENVIRONMENT","self-hosted"), ("GITHUB_REF","refs/heads/main"),
                           ("GITHUB_REPOSITORY","other/repo"), ("GITHUB_EVENT_NAME","workflow_dispatch"),
                           ("GH_TOKEN","not-allowed"), ("GITHUB_TOKEN","not-allowed")):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                m.require_host({**env,key:value})

    def test_sole_device(self):
        for output, allowed in ((b"List of devices attached\nemulator-5554 device product:sdk\n", True),
                               (b"List of devices attached\nemulator-5554 offline\n", False),
                               (b"List of devices attached\nphysical device\n", False),
                               (b"List of devices attached\nemulator-5554 device\nphysical device\n",False)):
            with patch.object(m, "command", return_value=output):
                if allowed: self.assertEqual("emulator-5554", m.sole_device())
                else:
                    with self.assertRaises(AssertionError): m.sole_device()

    def test_egress_must_be_first_for_both_families_same_boot_root(self):
        def run(cmd):
            return {"id -u":"0", "cat /proc/sys/kernel/random/boot_id":"good",
                    "iptables -S OUTPUT": "-P OUTPUT ACCEPT\n"+m.RULE,
                    "ip6tables -S OUTPUT": "-P OUTPUT ACCEPT\n"+m.RULE,
                    "iptables -C OUTPUT ! -o lo -j DROP": "",
                    "ip6tables -C OUTPUT ! -o lo -j DROP": ""}[cmd]
        with patch.object(m,"sole_device",return_value="emulator-5554"), patch.object(m,"shell",side_effect=lambda _,cmd:run(cmd)):
            m.require_isolation("emulator-5554","good")
        for field,bad in (("id -u","2000"),("cat /proc/sys/kernel/random/boot_id","changed"),
                          ("iptables -S OUTPUT","-P OUTPUT ACCEPT\n-A OUTPUT -j ACCEPT\n"+m.RULE),
                          ("ip6tables -S OUTPUT","-P OUTPUT ACCEPT"),
                          ("iptables -S OUTPUT","-P OUTPUT ACCEPT\n-A OUTPUT -o lo -j DROP")):
            with patch.object(m,"sole_device",return_value="emulator-5554"), patch.object(m,"shell",side_effect=lambda _,cmd:bad if cmd==field else run(cmd)), self.assertRaises(AssertionError):
                m.require_isolation("emulator-5554","good")

    def test_metadata_rejects_wrong_version_not_stopped_wrong_uid(self):
        text = """    userId=10123
    versionCode=76 minSdk=24 targetSdk=35
    versionName=0.41.0
    firstInstallTime=2026-12-23 00:00:00
    User 0: ceDataInode=123 installed=true hidden=false stopped=true notLaunched=true
"""
        self.assertEqual(10123, m.metadata(text,76,"0.41.0")["uid"])
        for old,new in (("versionCode=76","versionCode=77"),("0.41.0","0.42.0"),
                        ("stopped=true","stopped=false"),("installed=true","installed=false"),
                        ("userId=10123","userId=0"),("firstInstallTime=2026-12-23 00:00:00","firstInstallTime=0")):
            with self.subTest(old=old), self.assertRaises(AssertionError):
                m.metadata(text.replace(old,new),76,"0.41.0")

    def test_running_or_previous_process_start_rejected(self):
        with patch.object(m,"shell",return_value="NAME\n"+m.PACKAGE+":service"), self.assertRaises(AssertionError):
            m.no_process("emulator-5554")
        with patch.object(m,"shell",return_value="NAME\ncom.android.systemui"), patch.object(m,"adb",return_value=m.PACKAGE.encode()), self.assertRaises(AssertionError):
            m.no_process("emulator-5554")
        with patch.object(m,"shell",return_value="NAME\ncom.android.systemui"), patch.object(m,"adb",return_value=b"--------- beginning of events\n"):
            m.no_process("emulator-5554")

    def test_canary_exact_bytes_owner_mode_context(self):
        context = "u:object_r:app_data_file:s0:c123,c256"
        def run(cmd):
            if "stat" in cmd: return "600:10123:10123"
            return context + " /synthetic"
        with patch.object(m,"shell",side_effect=lambda _,cmd:run(cmd)), patch.object(m,"adb",return_value=m.CANARY):
            self.assertEqual(len(m.CANARY),m.canary_metadata("emulator-5554",10123)["bytes"])
        with patch.object(m,"shell",side_effect=lambda _,cmd:run(cmd)), patch.object(m,"adb",return_value=b"wrong"), self.assertRaises(AssertionError):
            m.canary_metadata("emulator-5554",10123)
        for wrong in ("644:10123:10123","600:0:0"):
            with patch.object(m,"shell",side_effect=lambda _,cmd:wrong if "stat" in cmd else run(cmd)), self.assertRaises(AssertionError):
                m.canary_metadata("emulator-5554",10123)

if __name__ == "__main__":
    unittest.main()

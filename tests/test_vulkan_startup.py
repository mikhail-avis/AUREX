"""Owner-approved startup-only Vulkan helper contract; no model launch."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as S
from unittest.mock import Mock, patch
from aurex.inference.ownership import WindowsOwner, OwnershipError, check_helper, limit

class VulkanStartupTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.helper=self.root/"vulkaninfo.exe"
        self.helper.write_bytes(b"qualification fixture")
        self.digest=hashlib.sha256(self.helper.read_bytes()).hexdigest()
        self.model=self.root/"koboldcpp.exe";self.model.touch()
        self.console=self.root/"conhost.exe";self.console.touch()

    def test_exact_path_hash_and_substitution(self):
        with patch.dict(sys.modules,{"win32api":S(GetSystemDirectory=lambda:str(self.root))}),patch("aurex.inference.ownership.HELPER_SHA",self.digest):
            check_helper();check_helper(str(self.helper))
            other=self.root/"other";other.mkdir()
            fake=other/self.helper.name;fake.write_bytes(self.helper.read_bytes())
            with self.assertRaises(OwnershipError):check_helper(str(fake))
            self.helper.write_bytes(b"changed")
            with self.assertRaises(OwnershipError):check_helper()

    def test_boot_membership_cap_four_runtime_cap_three(self):
        o=object.__new__(WindowsOwner);o.assigned=True;o.job=Mock();o.booting=True
        api=Mock();api.QueryInformationJobObject.return_value=(1,2,3,4)
        with patch.dict(sys.modules,{"win32job":api}):
            self.assertEqual(o.members(),{1,2,3,4})
            api.QueryInformationJobObject.return_value=(1,2,3,4,5)
            with self.assertRaises(OwnershipError):o.members()
            o.booting=False;api.QueryInformationJobObject.return_value=(1,2,3,4)
            with self.assertRaises(OwnershipError):o.members()

    def inspect(self,images,boot=True,listener=101):
        o=object.__new__(WindowsOwner)
        o.spec=S(executable=self.model);o.booting=boot
        ids=set(images);o.members=Mock(return_value=ids);o._member=Mock(side_effect=lambda pid:pid in ids)
        rows={pid:S(pid=pid,info={"name":path.name},exe=lambda path=path:str(path)) for pid,path in images.items()}
        net=[S(pid=listener,laddr=S(ip="127.0.0.1",port=5017),status="LISTEN")]
        with patch.dict(sys.modules,{"win32api":S(GetSystemDirectory=lambda:str(self.root))}),patch("aurex.inference.ownership.HELPER_SHA",self.digest),patch("psutil.Process",side_effect=lambda pid:rows[pid]),patch("psutil.process_iter",return_value=list(rows.values())),patch("psutil.net_connections",return_value=net):
            value=o._inspect(ids)
        return value,getattr(o,"h",0)

    def test_helper_blocks_readiness_until_exit(self):
        images={100:self.model,101:self.model,200:self.console,300:self.helper}
        self.assertEqual(self.inspect(images),(None,1))
        del images[300]
        self.assertEqual(self.inspect(images),(101,0))
        self.assertEqual(self.inspect(images,boot=False),(101,0))

    def test_runtime_rejects_helper_even_below_cap(self):
        with self.assertRaises(OwnershipError):
            self.inspect({101:self.model,300:self.helper},boot=False)

    def test_duplicate_and_unknown_images_refused(self):
        with self.assertRaises(OwnershipError):
            self.inspect({101:self.model,200:self.console,300:self.helper,301:self.helper})
        fake=self.root/"unknown.exe";fake.touch()
        with self.assertRaises(OwnershipError):
            self.inspect({101:self.model,200:self.console,300:fake})
        other=self.root/"other";other.mkdir()
        substitute=other/self.helper.name;substitute.write_bytes(self.helper.read_bytes())
        with self.assertRaises(OwnershipError):
            self.inspect({101:self.model,200:self.console,300:substitute})

    def test_helper_cannot_serve_listener(self):
        with self.assertRaises(OwnershipError):
            self.inspect({101:self.model,300:self.helper},listener=300)

    def test_unsealed_owner_cannot_verify(self):
        o=object.__new__(WindowsOwner);o.lease=Mock();o.booting=True;o.assigned=True;o.job=Mock()
        o.members=Mock();o._inspect=Mock()
        with patch("aurex.inference.ownership.limit") as cap:
            with self.assertRaisesRegex(OwnershipError,"not sealed"):o.verify()
            cap.assert_not_called();o.members.assert_not_called()
            o.booting=False;cap.side_effect=OwnershipError("fixture")
            with self.assertRaises(OwnershipError):o.verify()
            o.members.assert_not_called()

    def owner(self):
        o=object.__new__(WindowsOwner)
        o.job=None;o.assigned=False;o.server_pid=None;o.booting=False
        o.spec=Mock();o.spec.executable=self.model;o.spec.model=self.model;o.spec.context=4096;o.spec.gpu_layers=20
        o.lease=Mock();o._launch=Mock();o._inspect=Mock(side_effect=[None,None,101])
        o.members=Mock(return_value={100,101,200});o.verify=Mock()
        return o

    def test_runtime_limit_restored_before_readiness(self):
        o=self.owner()
        with patch("aurex.inference.ownership.check_helper"),patch("aurex.inference.ownership.limit") as cap,patch("aurex.inference.ownership.time.sleep"):
            def launch(*args):
                self.assertTrue(o.booting)
                o.job="fixture"
            o._launch.side_effect=launch
            def verified():
                cap.assert_called_once_with("fixture",3,True)
                self.assertFalse(o.booting);self.assertEqual(o.server_pid,101)
            o.verify.side_effect=verified
            o.start(local_qualification=True)
            o.verify.assert_called_once()

    def test_failed_limit_transition_cannot_become_ready(self):
        o=self.owner()
        o._launch.side_effect=lambda *a:setattr(o,"job","fixture")
        with patch("aurex.inference.ownership.check_helper"),patch("aurex.inference.ownership.limit",side_effect=OwnershipError("fixture")),patch("aurex.inference.ownership.time.sleep"):
            with self.assertRaises(OwnershipError):o.start(local_qualification=True)
        self.assertTrue(o.booting);self.assertIsNone(o.server_pid);o.verify.assert_not_called()

    def test_changed_helper_blocks_before_lease_or_launch(self):
        o=self.owner()
        with patch("aurex.inference.ownership.check_helper",side_effect=OwnershipError("fixture")):
            with self.assertRaises(OwnershipError):o.start(local_qualification=True)
        o.lease.acquire.assert_not_called();o._launch.assert_not_called()

    def test_job_limit_readback_required(self):
        api=Mock()
        api.QueryInformationJobObject.side_effect=[{"BasicLimitInformation":{}},{"BasicLimitInformation":{"LimitFlags":8200,"ActiveProcessLimit":4}}]
        with patch.dict(sys.modules,{"win32job":api}):
            with self.assertRaisesRegex(OwnershipError,"limit unverified"):limit("fixture",3,True)

    def test_native_empty_job_startup_to_runtime_limit(self):
        if sys.platform!="win32":self.skipTest("Windows native job contract")
        import win32job as j
        job=j.CreateJobObject(None,"")
        try:
            limit(job,4,True);limit(job,4)
            limit(job,3,True);limit(job,3)
            with self.assertRaises(OwnershipError):limit(job,4)
            self.assertEqual(tuple(j.QueryInformationJobObject(job,j.JobObjectBasicProcessIdList)),())
        finally:job.Close()

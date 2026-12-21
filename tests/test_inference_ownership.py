import tempfile
import unittest
from pathlib import Path
from aurex.inference.ownership import Lease, OwnershipError

class OwnershipTests(unittest.TestCase):
  def test_exclusive_persistent_lease(self):
    with tempfile.TemporaryDirectory() as tmp:
      p=Path(tmp)/"lease"
      a=Lease(p);a.acquire()
      b=Lease(p)
      with self.assertRaises(OwnershipError): b.acquire()
      with self.assertRaises(OwnershipError): b.release()
      self.assertTrue(p.exists())
      a.release()
      b.acquire();b.release()
      self.assertFalse(p.exists())

  def test_lease_identity_change_fails_closed(self):
    with tempfile.TemporaryDirectory() as tmp:
      p=Path(tmp)/"lease";a=Lease(p);a.acquire()
      p.write_text("foreign")
      with self.assertRaises(OwnershipError): a.verify()
      with self.assertRaises(OwnershipError): a.release()
      self.assertEqual(p.read_text(),"foreign")


class ProtectedProcessTests(unittest.TestCase):
  def check(self,pid,record,*,returncode=0):
    import json
    from types import SimpleNamespace
    from unittest.mock import patch
    from aurex.inference.ownership import verified_secure_system
    completed=SimpleNamespace(returncode=returncode,stdout=json.dumps(record).encode("utf-8"))
    with patch("aurex.inference.ownership.sys.platform","win32"), patch(
      "aurex.inference.ownership.subprocess.run",return_value=completed
    ) as run:
      result=verified_secure_system(pid)
      self.assertEqual(run.call_count,1)
      self.assertFalse(run.call_args.kwargs["shell"])
      return result

  def record(self,pid=188):
    return {"process":{"Id":pid,"ProcessName":"Secure System","SessionId":0},
        "cim":{"ProcessId":pid,"Name":"Secure System","ExecutablePath":None,"SessionId":0}}

  def test_secure_system_requires_matching_current_identity(self):
    self.assertTrue(self.check(188,self.record()))
    self.assertTrue(self.check(192,self.record(192)))
    self.assertFalse(self.check(189,self.record()))

  def test_disagreement_or_user_process_is_not_exempt(self):
    for change in ({"Name":"koboldcpp.exe"},{"ExecutablePath":"foreign.exe"},{"SessionId":1},{"ProcessId":999}):
      with self.subTest(change=change):
        row=self.record();row["cim"].update(change)
        self.assertFalse(self.check(188,row))
    self.assertFalse(self.check(188,{}))
    self.assertFalse(self.check(188,self.record(),returncode=1))

  def test_invalid_pid_and_native_timeout_fail_closed(self):
    import subprocess
    from unittest.mock import patch
    from aurex.inference.ownership import verified_secure_system
    with patch("aurex.inference.ownership.sys.platform","win32"), patch(
      "aurex.inference.ownership.subprocess.run",
      side_effect=subprocess.TimeoutExpired("fixed probe",5)
    ) as run:
      self.assertFalse(verified_secure_system(True))
      self.assertFalse(verified_secure_system("188;whoami"))
      self.assertEqual(run.call_count,0)
      self.assertFalse(verified_secure_system(188))


class JobOwnershipTests(unittest.TestCase):
  def test_only_one_owned_loopback_listener(self):
    from types import SimpleNamespace as S
    from aurex.inference.ownership import owned_listener
    def row(pid,ip="127.0.0.1"):
      return S(pid=pid,laddr=S(ip=ip,port=5017))
    self.assertEqual(owned_listener([row(101)],{100,101}),101)
    for rows in ([row(999)],[row(101,"0.0.0.0")],[row(100),row(101)],[]):
      with self.assertRaises(OwnershipError): owned_listener(rows,{100,101})

  def test_assign_before_resume_and_no_handle_inheritance(self):
    import sys
    from unittest.mock import Mock,patch
    from aurex.inference.ownership import WindowsOwner
    wp=Mock();wj=Mock();api=Mock();event=[]
    wj.QueryInformationJobObject.return_value={"BasicLimitInformation":{"LimitFlags":0}}
    wp.CreateProcess.side_effect=lambda *a:(event.append("create") or (Mock(),Mock(),100,101))
    wj.AssignProcessToJobObject.side_effect=lambda *a:event.append("assign")
    wp.ResumeThread.side_effect=lambda *a:(event.append("resume") or 1)
    wj.IsProcessInJob.return_value=True
    owner=object.__new__(WindowsOwner);owner.job=None;owner.process=None;owner.assigned=False
    owner.spec=Mock();owner.spec.executable=Path("fixture.exe")
    with patch.dict(sys.modules,{"win32api":api,"win32process":wp,"win32job":wj}):
      owner._launch(["fixture.exe"],{})
    wj.CreateJobObject.assert_called_once_with(None,"")
    self.assertEqual(event,["create","assign","resume"])
    self.assertFalse(wp.CreateProcess.call_args.args[4])
    self.assertTrue(owner.assigned)

  def test_assignment_failure_never_resumes(self):
    import sys
    from unittest.mock import Mock,patch
    from aurex.inference.ownership import WindowsOwner
    wp=Mock();wj=Mock();api=Mock()
    wp.CreateProcess.return_value=(Mock(),Mock(),100,101)
    wj.QueryInformationJobObject.return_value={"BasicLimitInformation":{"LimitFlags":0}}
    wj.AssignProcessToJobObject.side_effect=OSError("fixture")
    owner=object.__new__(WindowsOwner);owner.job=None;owner.process=None;owner.assigned=False
    owner.spec=Mock();owner.spec.executable=Path("fixture.exe")
    with patch.dict(sys.modules,{"win32api":api,"win32process":wp,"win32job":wj}):
      with self.assertRaises(OwnershipError): owner._launch(["fixture.exe"],{})
    wp.ResumeThread.assert_not_called()
    api.TerminateProcess.assert_called_once()
    self.assertFalse(owner.assigned)


class LegacyLeaseRecoveryTests(unittest.TestCase):
  def test_archive_requires_restart_and_preserves_journal(self):
    from unittest.mock import patch
    from aurex import qualification as q
    from aurex.inference.recovery import Journal
    with tempfile.TemporaryDirectory() as tmp:
      root=Path(tmp)
      state=root/"workspace"/"state-aurex"/"inference"
      state.mkdir(parents=True)
      lease=state/"resident.lease";lease.write_bytes(b"a"*32)
      journal=state/"native-qualification.sqlite";Journal(journal)
      empty={"inspection_errors":0,"competitors":[],"listeners":[]}
      with patch.object(q,"ROOT",root),patch.object(q,"inventory",return_value=empty):
        with patch("psutil.boot_time",return_value=lease.stat().st_mtime-100):
          with self.assertRaises(RuntimeError): q.reconcile()
        self.assertTrue(lease.exists())
        with patch("psutil.boot_time",return_value=lease.stat().st_mtime+100):
          result=q.reconcile()
        self.assertEqual(result["status"],"lease_archived")
        self.assertEqual(Path(result["archive"]).read_bytes(),b"a"*32)
        self.assertFalse(lease.exists())
        self.assertEqual(Journal(journal).state()["phase"],"ready")

  def test_competitor_blocks_recovery(self):
    from unittest.mock import patch
    from aurex import qualification as q
    with patch.object(q,"inventory",return_value={"inspection_errors":0,"competitors":[{"pid":99}],"listeners":[]}):
      with self.assertRaises(RuntimeError): q.reconcile()


class NativeEmptyJobContractTests(unittest.TestCase):
  def test_native_anonymous_jobs_are_independent(self):
    import sys
    if sys.platform!="win32":
      self.skipTest("Windows Job Object contract")
    import win32job as j
    a=j.CreateJobObject(None,"")
    try:
      b=j.CreateJobObject(None,"")
      try:
        kind=j.JobObjectExtendedLimitInformation
        info=j.QueryInformationJobObject(a,kind)
        info["BasicLimitInformation"].update(LimitFlags=0x2008,ActiveProcessLimit=3)
        j.SetInformationJobObject(a,kind,info)
        got=j.QueryInformationJobObject(a,kind)["BasicLimitInformation"]
        other=j.QueryInformationJobObject(b,kind)["BasicLimitInformation"]
        self.assertEqual(got["LimitFlags"],0x2008)
        self.assertEqual(got["ActiveProcessLimit"],3)
        self.assertNotEqual(other["LimitFlags"],0x2008)
        self.assertEqual(tuple(j.QueryInformationJobObject(a,j.JobObjectBasicProcessIdList)),())
        self.assertEqual(tuple(j.QueryInformationJobObject(b,j.JobObjectBasicProcessIdList)),())
      finally: b.Close()
    finally: a.Close()

  def test_preparation_failure_never_creates_process(self):
    import sys
    from unittest.mock import Mock,patch
    from aurex.inference.ownership import WindowsOwner
    wp=Mock();wj=Mock();api=Mock()
    wj.CreateJobObject.side_effect=TypeError("fixture")
    owner=object.__new__(WindowsOwner)
    owner.job=owner.process=None;owner.assigned=False
    owner.lease=Mock();owner._inspect=Mock()
    with patch.dict(sys.modules,{"win32api":api,"win32process":wp,"win32job":wj}):
      with self.assertRaisesRegex(OwnershipError,"Job preparation failed"):
        owner._launch(["fixture.exe"],{})
    wp.CreateProcess.assert_not_called()
    owner._inspect.assert_called_once()
    owner.lease.release.assert_called_once()


class ExecutableIdentityTests(unittest.TestCase):
  def test_executable_identity_requires_same_file_not_name_or_content(self):
    from aurex.inference.ownership import same_image
    with tempfile.TemporaryDirectory() as tmp:
      root=Path(tmp);a=root/"koboldcpp.exe";a.write_bytes(b"fixture")
      folder=root/"other";folder.mkdir()
      other=folder/a.name;other.write_bytes(b"fixture")
      self.assertTrue(same_image(a,a))
      self.assertFalse(same_image(other,a))
      self.assertFalse(same_image(root/"missing.exe",a))


class ConsoleJobPolicyTests(unittest.TestCase):
  def test_only_authentic_console_and_bounded_model_group(self):
    from aurex.inference.ownership import job_images
    with tempfile.TemporaryDirectory() as tmp:
      root=Path(tmp);model=root/"koboldcpp.exe";model.touch()
      console=root/"conhost.exe";console.touch()
      folder=root/"other";folder.mkdir()
      fake=folder/"conhost.exe";fake.touch()
      self.assertEqual(job_images([model,console,model],model,console),(2,1))
      self.assertEqual(job_images([model],model,console),(1,0))
      for images in ([model,fake],[console],[model,model,model],
              [model,console,console],[model,root/"unknown.exe"]):
        with self.assertRaises(OwnershipError): job_images(images,model,console)

  def test_console_cannot_serve_model_listener(self):
    from types import SimpleNamespace as S
    from aurex.inference.ownership import owned_listener
    row=S(pid=200,laddr=S(ip="127.0.0.1",port=5017))
    with self.assertRaises(OwnershipError): owned_listener([row],{100,101})

  def test_system_directory_contract(self):
    import sys
    if sys.platform!="win32": self.skipTest("Windows native system path")
    import win32api
    from aurex.inference.ownership import same_image
    path=Path(win32api.GetSystemDirectory())/"conhost.exe"
    self.assertTrue(path.is_file())
    self.assertTrue(same_image(path,path))

  def test_inspection_rejects_console_listener(self):
    from unittest.mock import Mock,patch
    from types import SimpleNamespace as S
    from aurex.inference.ownership import WindowsOwner
    import sys
    with tempfile.TemporaryDirectory() as tmp:
      root=Path(tmp);model=root/"koboldcpp.exe";model.touch()
      console=root/"conhost.exe";console.touch()
      owner=object.__new__(WindowsOwner);owner.spec=S(executable=model)
      ids={100,101,200};owner.members=Mock(return_value=ids)
      owner._member=Mock(side_effect=lambda pid:pid in ids)
      rows={pid:S(pid=pid,info={"name":"fixture"},exe=lambda pid=pid:str(console if pid==200 else model)) for pid in ids}
      with patch("psutil.Process",side_effect=lambda pid:rows[pid]),patch("psutil.process_iter",return_value=list(rows.values())),patch("psutil.net_connections") as net,patch.dict(sys.modules,{"win32api":S(GetSystemDirectory=lambda:str(root))}):
        row=S(pid=101,laddr=S(ip="127.0.0.1",port=5017),status="LISTEN")
        net.return_value=[row]
        self.assertEqual(owner._inspect(ids),101)
        row.pid=200
        with self.assertRaises(OwnershipError): owner._inspect(ids)

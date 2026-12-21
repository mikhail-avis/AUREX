from dataclasses import dataclass
from pathlib import Path as P
Path=P
import hashlib
import json
import sys
import os
import re
import secrets
import subprocess as sp
subprocess=sp
import time
import uuid
from ..core import check_state_path
ck=check_state_path
from .kobold import PORT
class OwnershipError(RuntimeError):pass
E=OwnershipError
class Lease:
 def __init__(s,path):
  s.path=P(path).absolute()
  s.token=uuid.uuid4().hex
  s.held=False
  s.identity=None
 def acquire(s):
  if s.held:raise E("Lease already held")
  ck(s.path)
  s.path.parent.mkdir(parents=True,exist_ok=True)
  ck(s.path)
  try:
   with s.path.open("xb") as f:
    f.write(s.token.encode("ascii"));f.flush();os.fsync(f.fileno())
    st=os.fstat(f.fileno())
    s.identity=(st.st_dev,st.st_ino)
  except FileExistsError:
   raise E("Another or unresolved owner holds the lease") from None
  s.held=True
  s.verify()
 def verify(s):
  if not s.held:raise E("No owned lease")
  try:
   ck(s.path)
   with s.path.open("rb") as f:
    st=os.fstat(f.fileno())
    if(st.st_dev,st.st_ino)!=s.identity or f.read(65)!=s.token.encode("ascii"):
     raise E("Lease identity changed")
  except OSError:
   raise E("Lease inaccessible") from None
 def release(s):
  s.verify()
  s.path.unlink()
  s.held=False
ROOT=P(r"C:\AI\AUREX")
MODEL_NAME="ornith-1.5-9b-q4_k_m.gguf"
HEX=re.compile(r"[a-f0-9]{64}\Z")
COMPETITORS=re.compile(r"kobold|llama[-_]?server|llama[-_]?cli|ollama|lm[-_ ]?studio|llamafile|vllm|text-generation|textgen|oobabooga|localai|jan[-_. ]",re.I)
def verified_secure_system(pid):
 if sys.platform!="win32" or type(pid) is not int or not 0<pid<2**32:return False
 ps=P(os.environ.get("SystemRoot",r"C:\Windows"))/"System32"/"WindowsPowerShell"/"v1.0"/"powershell.exe"
 command=(
  "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); "
  "$ErrorActionPreference='Stop'; "
  f"$p=Get-Process -Id {pid} | Select-Object Id,ProcessName,SessionId; "
  f"$c=Get-CimInstance Win32_Process -Filter 'ProcessId = {pid}' | "
  "Select-Object ProcessId,Name,ExecutablePath,SessionId; "
  "@{process=$p;cim=$c} | ConvertTo-Json -Compress -Depth 3"
 )
 try:
  r=sp.run([str(ps),"-NoProfile","-NonInteractive","-Command",command],
   stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=8,shell=False,
   creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
  if r.returncode!=0 or len(r.stdout)>4096:return False
  data=json.loads(r.stdout.decode("utf-8-sig"))
  p,c=data["process"],data["cim"]
  return (type(p["Id"]) is int and p["Id"]==pid
   and type(c["ProcessId"]) is int and c["ProcessId"]==pid
   and p["ProcessName"]=="Secure System" and c["Name"]=="Secure System"
   and p["SessionId"]==0 and c["SessionId"]==0
   and c["ExecutablePath"] is None)
 except (OSError,sp.SubprocessError,ValueError,KeyError,TypeError):
  return False
def discover(roots):
 result={"executables":[],"models":[]}
 seen=0
 for root in roots:
  root=P(root).absolute()
  ck(root)
  if not root.is_dir() or not root.is_relative_to(ROOT):raise E("Discovery root outside AUREX")
  for folder,dirs,names in os.walk(root,followlinks=False):
   for name in list(dirs):
    p=P(folder)/name
    try:ck(p)
    except (OSError,ValueError,RuntimeError):dirs.remove(name)
    if name.lower() in (".venv",".git","workspace") and name in dirs:
     dirs.remove(name)
   for name in names:
    seen+=1
    if seen>10000:raise E("Discovery bound exceeded")
    p=P(folder)/name
    if name.lower()==MODEL_NAME or re.fullmatch(r"koboldcpp[\w.-]*\.exe",name,re.I):
     ck(p)
     result["models" if name.lower()==MODEL_NAME else "executables"].append(str(p))
 return {k:sorted(set(v)) for k,v in result.items()}
@dataclass(frozen=True)
class NativeSpec:
 executable:Path
 executable_sha256:str
 model:Path
 model_sha256:str
 context:int=4096
 gpu_layers:int=20
 def validate(s):
  if(type(s.context) is not int or not 1024<=s.context<=8192
   or type(s.gpu_layers) is not int or not 1<=s.gpu_layers<=99):
   raise E("Unqualified resource configuration")
  for x,d,k in ((s.executable,s.executable_sha256,"exe"),(s.model,s.model_sha256,"model")):
   if not P(x).is_absolute():raise E("Native asset path must be absolute")
   p=P(x).absolute()
   ck(p)
   if(not p.is_file() or not p.is_relative_to(ROOT) or not HEX.fullmatch(d)
    or k=="model" and p.name.lower()!=MODEL_NAME
    or k=="exe" and not re.fullmatch(r"koboldcpp[\w.-]*\.exe",p.name,re.I)):
    raise E("Unapproved native asset")
   if not hashed(p,d):raise E("Native asset hash mismatch")
def same_image(actual,expected):
 try:return os.path.samefile(actual,expected)
 except (OSError,ValueError,TypeError):return False
def job_images(images,exe,console):
 models=hosts=0
 for image in images:
  if same_image(image,exe):models+=1
  elif same_image(image,console):hosts+=1
  else:raise E("Unexpected job image: "+repr(image)[:120])
 if not 1<=models<=2 or hosts>1:raise E("Owned image counts invalid")
 return models,hosts
HELPER_SHA="d566ba4e0a6118cf7306a600ff88a5562478ffb5bf1dfa070ff5e96eebe3c7be"
def hashed(p,d):
 def key(s):return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns
 with p.open("rb") as f:
  a=key(os.fstat(f.fileno()));h=hashlib.file_digest(f,"sha256").hexdigest();b=key(os.fstat(f.fileno()))
 return h==d and a==b==key(p.stat())
def check_helper(x=None):
 import win32api as a
 p=P(a.GetSystemDirectory())/"vulkaninfo.exe"
 if x is not None and (P(x)!=p or not same_image(x,p)):raise E("Untrusted Vulkan helper")
 try:
  if p.is_symlink() or getattr(p.lstat(),"st_file_attributes",0)&1024 or not hashed(p,HELPER_SHA):raise E("Vulkan helper mismatch")
 except OSError:raise E("Vulkan helper unreadable") from None
def limit(job,n,write=False):
 import win32job as j
 k=j.JobObjectExtendedLimitInformation
 if write:
  i=j.QueryInformationJobObject(job,k)
  i["BasicLimitInformation"].update(LimitFlags=0x2008,ActiveProcessLimit=n)
  j.SetInformationJobObject(job,k,i)
 b=j.QueryInformationJobObject(job,k)["BasicLimitInformation"]
 if(b["LimitFlags"],b["ActiveProcessLimit"])!=(0x2008,n):raise E("Job limit unverified")
def owned_listener(rows,members):
 if len(rows)!=1 or rows[0].pid not in members or rows[0].laddr.ip!="127.0.0.1":
  raise E("Exclusive owned listener not established")
 return rows[0].pid
class WindowsOwner:
 booting=False
 def __init__(s,spec:NativeSpec):
  if os.name!="nt":raise E("Windows required")
  s.spec=spec
  s.lease=Lease(ROOT/"workspace"/"state-aurex"/"inference"/"resident.lease")
  s.session=s.lease.token
  s.job=s.process=s.key=s.server_pid=None
  s.assigned=False
 def _member(s,pid):
  import win32api as a,win32job as j
  h=a.OpenProcess(0x1000,False,pid)
  try:return j.IsProcessInJob(h,s.job)
  finally:h.Close()
 def members(self):
  import win32job as j
  if not self.assigned:raise E("No owned job")
  ids=set(j.QueryInformationJobObject(self.job,j.JobObjectBasicProcessIdList))
  if len(ids)>(4 if self.booting else 3):raise E("Unexpected job size")
  return ids
 def _inspect(s,expected=None):
  e=expected
  import psutil as ps
  exe=s.spec.executable
  try:
   ids=set();ms=set()
   if e is not None:
    import win32api
    ids=s.members()
    if ids!=e:return None
    ims={}
    for pid in ids:
     if not s._member(pid):raise E("Membership uncertain")
     ims[pid]=ps.Process(pid).exe()
    hs=[p for p,x in ims.items() if P(x).name.lower()=="vulkaninfo.exe"] if s.booting else []
    if len(hs)>1:raise E("Duplicate Vulkan helper")
    if hs:check_helper(ims.pop(hs[0]));s.h=1
    job_images(ims.values(),exe,P(win32api.GetSystemDirectory())/"conhost.exe")
    ms={pid for pid,image in ims.items() if same_image(image,exe)}
   for p in ps.process_iter(["pid","name"]):
    n=p.info.get("name") or ""
    if p.pid in ids:
     if not s._member(p.pid):raise E("Membership changed")
     continue
    if not n:
     if verified_secure_system(p.pid):continue
     raise E("Unknown process")
    if COMPETITORS.search(n):
     if e is not None and s._member(p.pid):return None
     raise E("Foreign inference process")
    if re.match(r"python|node",n,re.I):
     try:args=p.cmdline()
     except ps.NoSuchProcess:continue
     if any(COMPETITORS.search(a) for a in args[1:]):raise E("Foreign inference command")
   rows=[c for c in ps.net_connections(kind="tcp") if c.status==ps.CONN_LISTEN and c.laddr.port==PORT]
   if e is None:
    if rows:raise E("Reserved port occupied")
   elif s.members()!=ids:return None
   elif rows:
    pid=owned_listener(rows,ms)
    if not s._member(pid) or not same_image(ps.Process(pid).exe(),exe):
     raise E("Listener identity uncertain")
    return None if hs else pid
  except ps.NoSuchProcess:
   if e is not None and s.members()!=e:return None
   raise E("Process disappeared") from None
  except ps.Error:raise E("Process inspection uncertain") from None
 def verify(s):
  s.lease.verify()
  if s.booting or not s.assigned:raise E("Owned runtime not sealed")
  limit(s.job,3)
  ids=s.members()
  if not ids or s.server_pid is None or s._inspect(ids)!=s.server_pid:raise E("Owned listener changed")
 def _launch(s,argv,env):
  import win32api as a,win32job as j,win32process as p
  try:
   s.job=j.CreateJobObject(None,"")
   limit(s.job,4 if s.booting else 3,True)
  except Exception as exc:
   if s.job is not None:s.job.Close();s.job=None
   s._inspect();s.lease.release()
   raise E("Job preparation failed ("+type(exc).__name__+")") from None
  try:
   h,t,_,_=p.CreateProcess(str(s.spec.executable),sp.list2cmdline(argv),None,None,
    False,0x08000404,env,str(P(s.spec.executable).parent),p.STARTUPINFO())
  except Exception as exc:
   s.job.Close();s.job=None
   raise E("CreateProcess failed ("+type(exc).__name__+")") from None
  s.process=h
  try:
   j.AssignProcessToJobObject(s.job,h)
   s.assigned=True
   if not j.IsProcessInJob(h,s.job) or p.ResumeThread(t)!=1:raise E("Job assignment or resume uncertain")
  except Exception:
   if s.assigned:j.TerminateJobObject(s.job,1)
   else:a.TerminateProcess(h,1)
   raise E("Suspended launch failed") from None
  finally:t.Close()
 def start(s,*,local_qualification=False):
  if local_qualification is not True or s.job is not None:raise E("Local approval required")
  s.spec.validate();check_helper();s.lease.acquire();s._inspect();s.booting=True;s.h=0
  s.key=secrets.token_urlsafe(32)
  env={k:v for k,v in os.environ.items() if k.upper() in
   {"SYSTEMROOT","WINDIR","PATH","TEMP","TMP","LOCALAPPDATA","USERPROFILE","APPDATA","SYSTEMDRIVE"}}
  env["KCPP_PASSWORD"]=s.key
  argv=[str(s.spec.executable),"--model",str(s.spec.model),"--host","127.0.0.1","--port",str(PORT),
    "--usevulkan","--contextsize",str(s.spec.context),"--gpulayers",str(s.spec.gpu_layers),"--quiet"]
  s._launch(argv,env)
  deadline=time.monotonic()+180;report=0
  while time.monotonic()<deadline:
   s.lease.verify();ids=s.members()
   if not ids:raise E("Owned job exited before listener")
   pid=s._inspect(ids)
   if pid is not None:
    limit(s.job,3,True);s.booting=False;s.server_pid=pid;s.verify();return
   if time.monotonic()>=report:
    print(time.strftime("%H:%M:%S")+" AUREX startup: owned processes="+str(len(ids)),file=sys.stderr,flush=True)
    report=time.monotonic()+10
   time.sleep(.5)
  raise E("Owned listener startup timed out")
 def stop(s):
  import win32api as a,win32job as j,win32event as e
  s.lease.verify()
  if s.job is None or s.process is None:raise E("Missing owned handles")
  try:
   if s.assigned:
    j.TerminateJobObject(s.job,0)
    end=time.monotonic()+30
    while s.members():
     if time.monotonic()>=end:raise E("Job cleanup timeout")
     time.sleep(.25)
   elif e.WaitForSingleObject(s.process,0)!=0:a.TerminateProcess(s.process,1)
   if e.WaitForSingleObject(s.process,30000)!=0:raise E("Launcher cleanup timeout")
   end=time.monotonic()+10
   while True:
    try:s._inspect();break
    except E:
     if time.monotonic()>=end:raise
     time.sleep(.5)
   s.lease.release()
  finally:
   s.job.Close();s.process.Close()
   s.job=s.process=s.key=s.server_pid=None
   s.assigned=s.booting=False

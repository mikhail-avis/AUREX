"""Fixed synthetic browser qualification. No user-selected URL, script or profile."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

import win32api
import win32job

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aurex.core import Denied, check_state_path

ROOT = Path(r"C:\AI\AUREX\assets\playwright-1.66.1")
SHELL = "chromium-1260/chrome-headless-shell-win64/chrome-headless-shell.exe"
TREE = "50ecc2e58ea97966a604098203d4b75388af40555c95d2824fa2f6e988c73575"
TIMEOUT = 16
MAX_MEMORY = 1024**3
MAX_PROCESSES = 16
_PHASES = ("driver", "launch", "version", "contexts", "anonymous", "login",
           "isolation", "blocked", "closing", "verified")


def _verify():
    check_state_path(ROOT)
    h = hashlib.sha256()
    paths = []
    for path in ROOT.rglob("*"):
        if len(paths) >= 694 or path.lstat().st_file_attributes & 1024:
            raise Denied("Unexpected runtime entry")
        paths.append(path)
    total = 0
    for path in sorted(paths):
        if path.is_dir():
            continue
        st = path.lstat()
        total += st.st_size
        if not path.is_file() or st.st_nlink != 1 or total > 1024**3:
            raise Denied("Invalid runtime file")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").digest()
        h.update(path.relative_to(ROOT).as_posix().encode()+b"\0"+digest)
    if len(paths) != 694 or h.hexdigest() != TREE:
        raise Denied("Runtime identity mismatch")


def _phase(name):
    Path("progress.tmp").write_text(name, encoding="ascii")
    # The parent may briefly hold the previous marker open on Windows.
    for attempt in range(6):
        try:
            os.replace("progress.tmp", "progress")
            return
        except PermissionError as exc:
            if getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == 5:
                raise
            time.sleep(0.02)


def _worker():
    # The parent assigns this process to its private Windows job before releasing stdin.
    if sys.stdin.buffer.read(1) != b"G" or not win32job.IsProcessInJob(win32api.GetCurrentProcess(), None):
        return 2
    _phase("driver")
    sys.path.insert(0, str(ROOT))
    from playwright.sync_api import sync_playwright, Error
    import httpx
    from aurex.browser_fixture import Site, ORIGIN

    site = Site()
    denied = []

    def route_only(route):
        req = route.request
        if req.method == "GET" and req.resource_type == "document":
            if req.url == ORIGIN+"/start":
                route.fulfill(content_type="text/html",
                              body='<a href="/inbox">Inbox</a>',
                              headers={"Content-Security-Policy": "default-src 'none'"})
                return
            if req.url == ORIGIN+"/inbox":
                cookie = req.header_value("cookie") or ""
                res = site.handle(httpx.Request("GET", req.url,
                    headers={"x-fixture": "alpha", "cookie": cookie}))
                route.fulfill(status=res.status_code, content_type="text/plain",
                              body="ok" if res.status_code == 200 else "denied")
                return
        if req.url == ORIGIN+"/forbidden":
            denied.append(True)
        route.abort("blockedbyclient")

    with sync_playwright() as api:
        _phase("launch")
        browser = api.chromium.launch(executable_path=str(ROOT/SHELL), headless=True,
            chromium_sandbox=True, timeout=8000, args=["--disable-background-networking",
                "--disable-component-update", "--disable-sync", "--no-first-run",
                "--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=http://127.0.0.1:9"])
        _phase("version")
        if browser.version != "161.0.8219.4":
            return 3
        _phase("contexts")
        def context():
            ctx = browser.new_context(accept_downloads=False, service_workers="block",
                                      java_script_enabled=False, permissions=[])
            ctx.set_default_timeout(2500)
            ctx.route("**/*", route_only)
            return ctx

        def inbox(ctx):
            page = ctx.new_page()
            page.goto(ORIGIN+"/start")
            page.locator("a").click()
            page.wait_for_url(ORIGIN+"/inbox")
            return page.locator("body").inner_text().strip()

        first, second = context(), context()
        _phase("anonymous")
        if first.cookies() or second.cookies() or inbox(first) != "denied":
            return 4
        _phase("login")
        # Use the offline transport so HTTPX binds the response to its request
        # before extracting the synthetic Set-Cookie header.
        with httpx.Client(transport=httpx.MockTransport(site.handle),
                          trust_env=False, follow_redirects=False, timeout=2) as client:
            response = client.post(ORIGIN+"/enroll", headers={"x-fixture": "alpha"})
        first.add_cookies([{"name": "fixture", "value": response.cookies["fixture"],
                            "url": ORIGIN+"/", "secure": True, "httpOnly": True,
                            "sameSite": "Strict"}])
        if inbox(first) != "ok":
            return 5
        _phase("isolation")
        if second.cookies() or inbox(second) != "denied" or site.calls != 4:
            return 6
        _phase("blocked")
        try:
            second.new_page().goto(ORIGIN+"/forbidden")
        except Error:
            if not denied:
                return 7
        else:
            return 8
        _phase("closing")
        first.close()
        second.close()
        # Keep the owned browser alive for the parent's interruption test.
        _phase("verified")
        sys.stdin.buffer.read(1)
    return 9


def _count(job):
    return win32job.QueryInformationJobObject(
        job, win32job.JobObjectBasicAccountingInformation)["ActiveProcesses"]


def _run(folder):
    job = win32job.CreateJobObject(None, "AurexFixture-"+uuid.uuid4().hex)
    if win32api.GetLastError() == 183:
        job.Close()
        raise Denied("Job identity conflict")
    info = win32job.JobObjectExtendedLimitInformation
    proc = None
    assigned = False
    phase = "starting"
    result = {}
    try:
        limits = win32job.QueryInformationJobObject(job, info)
        limits["BasicLimitInformation"]["LimitFlags"] = (
            win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE |
            win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS | win32job.JOB_OBJECT_LIMIT_JOB_MEMORY)
        limits["BasicLimitInformation"]["ActiveProcessLimit"] = MAX_PROCESSES
        limits["JobMemoryLimit"] = MAX_MEMORY
        win32job.SetInformationJobObject(job, info, limits)
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "COMSPEC", "PATH") if k in os.environ}
        for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP"):
            env[key] = str(folder)
        # Keep Chromium debug logs out of the pinned browser assets.
        env["CHROME_LOG_FILE"] = str(folder / "chromium-debug.log")
        start = time.monotonic()
        proc = subprocess.Popen([sys.executable, "-I", "-B", str(Path(__file__).resolve())],
            cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env=env, creationflags=subprocess.CREATE_NO_WINDOW)
        handle = win32api.OpenProcess(0x0101, False, proc.pid)
        try:
            win32job.AssignProcessToJobObject(job, handle)
            assigned = True
        finally:
            handle.Close()
        proc.stdin.write(b"G")
        proc.stdin.flush()
        marker = folder/"progress"
        while time.monotonic()-start < TIMEOUT:
            if marker.exists():
                try:
                    name = marker.read_text(encoding="ascii")
                except PermissionError:
                    continue
                if name in _PHASES:
                    phase = name
                    if name not in ("driver", "launch") and "startup_ms" not in result:
                        result["startup_ms"] = int((time.monotonic()-start)*1000)
            if phase == "verified" or proc.poll() is not None:
                break
            time.sleep(0.03)
        result.setdefault("startup_ms", 0)
        result["processes"] = _count(job)
        result["peak_bytes"] = win32job.QueryInformationJobObject(job, info)["PeakJobMemoryUsed"]
        result["interrupted"] = phase == "verified" and proc.poll() is None
    finally:
        try:
            if assigned:
                win32job.TerminateJobObject(job, 73)
            elif proc and proc.poll() is None:
                proc.kill()
            if proc:
                proc.stdin.close()
                proc.wait(timeout=3)
            until = time.monotonic()+2
            while _count(job) and time.monotonic() < until:
                time.sleep(0.02)
            result["remaining"] = _count(job)
        finally:
            job.Close()
    ok = phase == "verified"
    result.update(phase=phase, isolated=ok, authenticated=ok, blocked=ok)
    return result


def qualify():
    _verify()
    tmp = tempfile.TemporaryDirectory(prefix="aurex-headless-")
    folder = Path(tmp.name)
    try:
        result = _run(folder)
        if result["remaining"] != 0:
            raise Denied("Owned browser processes remain")
    finally:
        # Windows may retain file handles briefly after job termination.
        deadline = time.monotonic() + 5
        while True:
            try:
                tmp.cleanup()
                break
            except PermissionError as exc:
                if getattr(exc, "winerror", None) not in (5, 32, 33) or time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)
    result["removed"] = not folder.exists()
    return result


if __name__ == "__main__":
    sys.exit(_worker())

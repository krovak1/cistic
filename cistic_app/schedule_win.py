"""Plánované čištění a spouštění po přihlášení pro Windows (Plánovač úloh, klíč Run)."""
import os
import subprocess
import tempfile
import time
from xml.sax.saxutils import escape

from . import sysmgr_win, winutil

TASK = "Cistic - planovane cisteni"
RUN_NAME = "Cistic"
CALENDAR = {
    "daily": "<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>",
    "weekly": "<ScheduleByWeek><WeeksInterval>1</WeeksInterval><DaysOfWeek><{day} /></DaysOfWeek></ScheduleByWeek>",
    "monthly": "<ScheduleByMonth><DaysOfMonth><Day>1</Day></DaysOfMonth><Months>" + "".join(
        f"<{m} />" for m in ("January", "February", "March", "April", "May", "June", "July", "August", "September",
                             "October", "November", "December")) + "</Months></ScheduleByMonth>",
}
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def render(interval, command=None, args=None, user=None):
    """XML úlohy: běží bez práv správce, zmeškaný termín se dožene po zapnutí počítače."""
    if command is None:
        command, pre = winutil.self_command()
        args = subprocess.list2cmdline(pre + ["--scheduled"])
    user = user or "\\".join(x for x in (os.environ.get("USERDOMAIN"), os.environ.get("USERNAME")) if x)
    cal = CALENDAR.get(interval, CALENDAR["weekly"]).replace("{day}", DAYS[time.localtime().tm_wday])
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Čistič – plánované čištění</Description></RegistrationInfo>
  <Triggers><CalendarTrigger>
    <StartBoundary>{time.strftime('%Y-%m-%d')}T12:00:00</StartBoundary>
    <Enabled>true</Enabled>
    <RandomDelay>PT15M</RandomDelay>
    {cal}
  </CalendarTrigger></Triggers>
  <Principals><Principal id="Author">
    <UserId>{escape(user)}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel>
  </Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>PT1H</ExecutionTimeLimit>
    <Priority>8</Priority>
  </Settings>
  <Actions Context="Author"><Exec><Command>{escape(command)}</Command><Arguments>{escape(args or '')}</Arguments></Exec></Actions>
</Task>
"""


def _ctl(*args):
    exe = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32", "schtasks.exe")
    try:
        r = subprocess.run([exe, *args], capture_output=True, text=True, encoding="oem", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=30, creationflags=winutil.NO_WINDOW)
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    except Exception as e:
        return False, str(e)


def enable(interval):
    fd, p = tempfile.mkstemp(suffix=".xml")
    try:
        with os.fdopen(fd, "w", encoding="utf-16") as f:
            f.write(render(interval))
        return _ctl("/Create", "/F", "/TN", TASK, "/XML", p)
    finally:
        os.remove(p)


def disable():
    if not is_enabled():
        return True, ""
    return _ctl("/Delete", "/F", "/TN", TASK)


def is_enabled():
    return _ctl("/Query", "/TN", TASK)[0]


# ---------- spouštění po přihlášení ----------
def set_autostart(on):
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, sysmgr_win.CV + r"\Run", 0, winreg.KEY_SET_VALUE) as k:
        if on:
            exe, pre = winutil.self_command()
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, '"%s" %s' % (
                exe, subprocess.list2cmdline(pre + ["--minimized"])))
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError:
                pass
    if on:
        sysmgr_win._write_approved("hkcu", RUN_NAME, True)      # kdyby byl vypnutý ve Správci úloh


def autostart_enabled():
    return any(e["source"] == "hkcu" and e["file"] == RUN_NAME and e["enabled"] for e in sysmgr_win.list_autostart())

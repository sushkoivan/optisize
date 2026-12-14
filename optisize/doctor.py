"""Check what this machine can run:  python -m optisize.doctor   (or python optisize/doctor.py)

Prints one line per item: Python packages, Abaqus command and release, Inventor COM server, pywin32.
Exit code 0 if the hand-calc + fake-FEA path works (numpy, scipy, matplotlib); CAD/FEA items are reported only.
"""
import importlib
import os
import shutil
import subprocess
import sys


def _pkg(name):
    try:
        m = importlib.import_module(name)
        return True, getattr(m, "__version__", "ok")
    except Exception as e:  # noqa: BLE001
        return False, str(e).splitlines()[0]


def _abaqus():
    cmd = os.environ.get("ABAQUS_CMD") or shutil.which("abaqus")
    if not cmd and os.path.exists(r"C:\SIMULIA\Commands\abaqus.bat"):
        cmd = r"C:\SIMULIA\Commands\abaqus.bat"
    if not cmd:
        return False, "not found (set ABAQUS_CMD)"
    try:
        p = subprocess.run([cmd, "information=release"], capture_output=True, text=True, timeout=120)
        rel = next((l.strip() for l in (p.stdout + p.stderr).splitlines() if "Abaqus" in l and any(c.isdigit() for c in l)), "")
        return True, f"{cmd}  {rel}"
    except Exception as e:  # noqa: BLE001
        return False, f"{cmd}: {e}"


def _inventor():
    if sys.platform != "win32":
        return False, "Windows only"
    try:
        import winreg
        winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Inventor.Application\CLSID")
        return True, "COM server registered (Inventor.Application)"
    except Exception:  # noqa: BLE001
        return False, "Inventor.Application not registered"


def main():
    core = [("numpy",) + _pkg("numpy"), ("scipy",) + _pkg("scipy"), ("matplotlib",) + _pkg("matplotlib")]
    opt = [("pywin32",) + _pkg("win32com.client"), ("abaqus",) + _abaqus(), ("inventor",) + _inventor()]
    print(f"python      {sys.version.split()[0]}  {sys.executable}")
    for name, ok, info in core + opt:
        print(f"{name:<11} {'OK ' if ok else 'NO '} {info}")
    paths = ["fake FEA (always)"]
    if all(o for _, o, _ in core) and opt[1][1]:
        paths.append("Abaqus with native geometry (--cad none)")
    if all(o for _, o, _ in core) and opt[1][1] and opt[0][1] and opt[2][1]:
        paths.append("full loop: Inventor + Abaqus")
    print("can run:    " + "; ".join(paths))
    return 0 if all(o for _, o, _ in core) else 1


if __name__ == "__main__":
    sys.exit(main())

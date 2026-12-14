# PyInstaller-spec voor de Windows-versie van Schoonschip.
# Bouwen (op Windows):  pyinstaller packaging/windows/schoonschip.spec --noconfirm
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

WORTEL = Path(SPECPATH).resolve().parent.parent

datas = [(str(WORTEL / "web"), "web")]
datas += collect_data_files("tldextract")
datas += collect_data_files("mammoth")

a = Analysis(
    [str(WORTEL / "schoonschip.py")],
    pathex=[str(WORTEL)],
    datas=datas,
    hiddenimports=["core.analyse", "core.brieven", "core.mailbronnen", "core.wachtwoorden"],
    excludes=["tkinter", "matplotlib", "numpy", "PIL"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Schoonschip",
    icon=str(WORTEL / "packaging" / "windows" / "wapen.ico"),
    console=True,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Schoonschip")

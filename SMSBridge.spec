# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files

a = Analysis(
    ["main.py"],
    datas=collect_data_files("customtkinter") + [("assets", "assets")],
    hiddenimports=["pyodbc"],
    excludes=["matplotlib", "scipy", "pandas", "numpy"],
)
pyz = PYZ(a.pure, a.zipped_data)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="SMSBridge",
          console=False, icon="assets/icon.ico")
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas, name="SMSBridge")

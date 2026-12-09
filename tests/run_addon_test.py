"""Runs the whole addon (every file in the .toc, in order) in Lua 5.1 against a fake
WoW API, checks all features, and writes a sample SavedVariables file.

    pip install lupa
    python source/tests/run_addon_test.py
"""
import pathlib
import sys

from lupa.lua51 import LuaRuntime

root = pathlib.Path(__file__).resolve().parent.parent
addon = root / "addon" / "WaymarkTowardsForever"
files = [l.strip() for l in (addon / "WaymarkTowardsForever.toc").read_text(encoding="utf-8").splitlines()
         if l.strip() and not l.startswith("#")]
lua = LuaRuntime(unpack_returned_tuples=True)
g = lua.globals()
g.ADDON_FILES = lua.table_from([str(addon / f) for f in files])
lua.execute((root / "tests" / "harness.lua").read_text(encoding="utf-8"))
out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else root / "tests" / "WaymarkTowardsForever.lua")
out.write_text(g.SV_OUT, encoding="utf-8")
print(g.CHAT_OUT)
print("--- wrote", out)

#!/usr/bin/env python3
"""Make patcher/ibara_patcher.py, the one file players download, from patcher_src/.

    python3 scripts/build_patcher.py [--check]

It holds the sources, atlases and both patches of patcher_src/ in a base64 zip behind a small loader. Run it after any
change there (a new patch included); --check only says whether the committed file is current (tests/test_patcher.py).
"""
import ast
import base64
import io
import sys
import textwrap
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "patcher_src"
OUT = ROOT / "patcher" / "ibara_patcher.py"
MODULES = ("amm_decode", "apply_kuro_patch", "bg00_stream", "bl_hud", "bl_music", "bl_rank", "teresa_art")
FILES = ("bl_hud_atlas.json", "bl_rank_atlas.json", "bl_select_atlas.json", "bl_title_atlas.json", "teresa_atlas.json",
         "ibara_base.patch", "ibara_kuro.patch")
LOADER = '''#!/usr/bin/env python3
"""{doc}"""
# Made by scripts/build_patcher.py from patcher_src/ (https://github.com/calcification/ibara-complete); edit that.
# BUNDLE below is a zip of those sources, the patches and the art's coordinates. It holds no game data.
import sys

if sys.version_info < (3, 8):
    sys.exit("This patcher needs Python 3.8 or later (python.org).")


def load():
    import base64
    import io
    import types
    import zipfile
    from importlib.machinery import ModuleSpec
    z = zipfile.ZipFile(io.BytesIO(base64.b64decode(BUNDLE)))
    source = {{n[:-3]: z.read(n).decode() for n in z.namelist() if n.endswith(".py")}}
    data = types.ModuleType("patcher_data")
    data.DATA = {{n: z.read(n) for n in z.namelist() if not n.endswith(".py")}}
    sys.modules["patcher_data"] = data

    class Finder:
        @staticmethod
        def find_spec(name, path=None, target=None):
            return ModuleSpec(name, Finder) if name in source else None

        @staticmethod
        def create_module(spec):
            return None

        @staticmethod
        def exec_module(module):
            exec(compile(source[module.__name__], module.__name__ + ".py", "exec"), module.__dict__)

    sys.meta_path.insert(0, Finder)
    import apply_kuro_patch
    return apply_kuro_patch


def run():
    code = 1
    try:
        code = load().main(sys.argv[1:])
    except SystemExit as stop:
        if isinstance(stop.code, int):
            code = stop.code
        elif stop.code:
            print("\\n" + str(stop.code))
    except OSError as error:
        print("\\n" + str(error))
    if sys.platform == "win32" and sys.stdin and sys.stdin.isatty():
        input("Press Enter to close.")  # double-clicked, or files dropped on it: keep the window
    return code


BUNDLE = """
{bundle}
"""

if __name__ == "__main__":
    sys.exit(run())
'''


def build() -> str:
    blob = io.BytesIO()
    with zipfile.ZipFile(blob, "w") as z:
        for name in [m + ".py" for m in MODULES] + list(FILES):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))  # the same bytes on every run
            info.create_system = 3
            info.compress_type = zipfile.ZIP_STORED if name.endswith(".patch") else zipfile.ZIP_DEFLATED
            z.writestr(info, (SRC / name).read_bytes(), compresslevel=9)
    doc = ast.get_docstring(ast.parse((SRC / "apply_kuro_patch.py").read_text()), clean=False)
    return LOADER.format(doc=doc.rstrip(), bundle="\n".join(textwrap.wrap(base64.b64encode(blob.getvalue()).decode(), 116)))


def contents(text: str) -> dict:
    """The files in a built patcher's bundle (independent of the zlib version that packed them)."""
    b64 = text.split('BUNDLE = """\n', 1)[1].split('"""', 1)[0]
    z = zipfile.ZipFile(io.BytesIO(base64.b64decode(b64)))
    return {n: z.read(n) for n in z.namelist()}


def current() -> bool:
    if not OUT.exists():
        return False
    have, want = OUT.read_text(), build()
    return contents(have) == contents(want) and have.split("BUNDLE = ")[0] == want.split("BUNDLE = ")[0]


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(0 if current() else f"{OUT} is out of date: run scripts/build_patcher.py")
    OUT.write_text(build())
    print(f"{OUT}: {OUT.stat().st_size:,} bytes")

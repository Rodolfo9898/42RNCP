"""scripts/tests/include-style.py: the include style of the projects (scratch folders only)."""

import subprocess
import sys

from tests.paths import SCRIPTS

SCRIPT = SCRIPTS / "tests" / "include-style.py"


def put(root, path, text=""):
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)


def run(root):
    done = subprocess.run([sys.executable, "-I", str(SCRIPT), str(root)], capture_output=True, text=True, timeout=60)
    return done.returncode, done.stdout


def good_c(root, name="proj"):
    put(root, f"{name}/include/{name}.h", '#include "core/structs.h"\n')
    put(root, f"{name}/include/core/libs.h", "#include <stdlib.h>\n")
    put(root, f"{name}/include/core/defines.h", "#define X 1\n")
    put(root, f"{name}/include/core/enums.h", "enum e { A };\n")
    put(root, f"{name}/include/core/structs.h", '#include "libs.h"\n#include "defines.h"\n#include "enums.h"\n')
    put(root, f"{name}/sources/main.c", f'#include "../include/{name}.h"\n')


def test_a_project_that_follows_the_style_has_no_problem(tmp_path):
    good_c(tmp_path)
    code, out = run(tmp_path)
    assert code == 0 and "1 include/ folder(s) with a core/ under" in out and "0 problem(s)" in out


def test_a_main_header_that_lists_the_core_files_is_reported(tmp_path):
    good_c(tmp_path)
    put(tmp_path, "proj/include/proj.h", '#include "core/libs.h"\n#include "core/defines.h"\n#include "core/structs.h"\n')
    code, out = run(tmp_path)
    assert code == 1 and "proj/include/proj.h includes core/ as ['libs.h', 'defines.h', 'structs.h'], it must include only core/structs.h" in out


def test_a_structs_file_that_forgets_one_is_reported(tmp_path):
    good_c(tmp_path)
    put(tmp_path, "proj/include/core/structs.h", '#include "libs.h"\n#include "defines.h"\n')
    code, out = run(tmp_path)
    assert code == 1 and "structs.h does not include enums.h" in out


def test_a_source_that_reaches_into_core_is_reported_but_a_header_may(tmp_path):
    good_c(tmp_path)
    put(tmp_path, "proj/sources/util.c", '#include "../include/core/defines.h"\n')
    put(tmp_path, "proj/include/classes/Thing.hpp", '#include "../core/libs.h"\n')
    code, out = run(tmp_path)
    assert code == 1 and "proj/sources/util.c includes ../include/core/defines.h itself" in out and "Thing.hpp" not in out


def test_a_cpp_module_without_structs_includes_libs_first_then_the_rest(tmp_path):
    put(tmp_path, "cpp/ex00/include/main.hpp", '#include "core/libs.hpp"\n#include "core/defines.hpp"\n')
    put(tmp_path, "cpp/ex00/include/core/libs.hpp")
    put(tmp_path, "cpp/ex00/include/core/defines.hpp")
    assert run(tmp_path)[0] == 0
    put(tmp_path, "cpp/ex00/include/core/enums.hpp")
    code, out = run(tmp_path)
    assert code == 1 and "does not include core/enums.hpp" in out
    put(tmp_path, "cpp/ex00/include/main.hpp", '#include "core/defines.hpp"\n#include "core/libs.hpp"\n#include "core/enums.hpp"\n')
    code, out = run(tmp_path)
    assert code == 1 and "includes core/defines.hpp before core/libs" in out


def test_third_party_and_helper_folders_are_not_looked_at(tmp_path):
    good_c(tmp_path)
    put(tmp_path, "proj/libs/raylib/include/x.h", '#include "core/a.h"\n')
    put(tmp_path, "proj/libs/raylib/include/core/a.h")
    put(tmp_path, "proj/eval_helper/x/include/y.h")
    assert run(tmp_path)[0] == 0


def test_not_a_folder_is_an_error(tmp_path):
    code, _ = run(tmp_path / "missing")
    assert code == 1

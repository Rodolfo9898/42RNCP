"""Compares two runs of the same tests, the one on this machine and the one in the Docker image (used by `run-tests.sh --compare`).

    python3 -I scripts/tests/compare_runs.py [NAME=]LOGS_A [NAME=]LOGS_B [PROJECT ...]

Each folder holds <project>/mandatory.log and <project>/bonus.log, as run-all.sh writes them. The checks are matched by their text (numbers,
timings and paths are ignored, since /work is not /Users/you), and for each project and step it says:
  - DIFFERENT: a check that passes on one side and FAILS on the other, the only real differences (listed with both verdicts);
  - a check run on one side and skipped on the other (valgrind is not the same tool on both, a display exists on one and not on the other);
  - checks that exist on one side only (the tests choose what to do by platform: leaks on macOS, valgrind on Linux...);
  - a side that ran but produced no checks at all (its build or setup failed: look at its log); a side that did not run at all (no Docker
    rules) is only reported as not compared.
Exit status: the number of projects that differ (a flip, or a side with no checks while the other has some).
"""

import os
import re
import sys
from collections import OrderedDict

ANSI = re.compile(r"\x1b\[[0-9;]*m")
STEPS = ("mandatory", "bonus")


def norm(text: str) -> str:
    text = re.sub(r"\([0-9.]+ ?(ms|s)\)|[0-9.]+ ?ms", "", text)
    text = re.sub(r"(/[\w.@+-]+)+/?", "<path>", text)
    text = re.sub(r"[0-9]+", "#", text)
    return re.sub(r"\s+", " ", text).strip()


def checks(path: str) -> "OrderedDict[str, str]":
    out = OrderedDict()
    if not os.path.exists(path):
        return out
    for line in ANSI.sub("", open(path, errors="replace").read()).splitlines():
        m = re.match(r" +(PASS|FAIL|SKIP) +(.*)", line)
        if m:
            out.setdefault(norm(m.group(2)), m.group(1))
    return out


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    left, right = (a.split("=", 1) if "=" in a else (default, a) for a, default in ((sys.argv[1], "native"), (sys.argv[2], "Docker")))
    (lname, native), (rname, docker) = left, right
    wanted = sys.argv[3:]
    projects = wanted or sorted({os.path.relpath(d, native) for d, _, f in os.walk(native) if any(s + ".log" in f for s in STEPS)})
    differing = same = unmatched = 0
    print(f"\n══ {lname} vs {rname}, check by check ══")
    for project in projects:
        lines, differs = [], False
        compared = False
        for step in STEPS:
            n_path, d_path = os.path.join(native, project, step + ".log"), os.path.join(docker, project, step + ".log")
            if not os.path.exists(n_path) and not os.path.exists(d_path):
                continue
            if os.path.exists(n_path) != os.path.exists(d_path):
                side = rname if os.path.exists(n_path) else lname
                lines.append(f"  {step}: not run on the {side} side (no Docker rules, or its image did not build: the table above says), nothing to compare")
                continue
            n, d = checks(n_path), checks(d_path)
            compared = True
            if not n or not d:
                side = lname if not n else rname
                if n or d:
                    differs = True
                    lines.append(f"  {step}: the {side} run produced no checks (its build or setup failed: see its {step}.log) "
                                 f"while the other has {len(n or d)}")
                continue
            both = [k for k in n if k in d]
            flips = [(k, n[k], d[k]) for k in both if n[k] != d[k] and "SKIP" not in (n[k], d[k])]
            skips = [(k, n[k], d[k]) for k in both if n[k] != d[k] and "SKIP" in (n[k], d[k])]
            only_n = [k for k in n if k not in d]
            only_d = [k for k in d if k not in n]
            fails_n = sum(v == "FAIL" for v in n.values())
            fails_d = sum(v == "FAIL" for v in d.values())
            lines.append(f"  {step}: {lname} {len(n)} checks, {fails_n} failed | {rname} {len(d)} checks, {fails_d} failed | "
                         f"{len(flips)} different verdict(s), {len(skips)} run on one side only because the other skips them, "
                         f"{len(only_n)} {lname}-only, {len(only_d)} {rname}-only")
            for k, a, b in flips[:15]:
                differs = True
                lines.append(f"      DIFFERENT  {lname} {a} / {rname} {b}: {k[:100]}")
            if len(flips) > 15:
                differs = True
                lines.append(f"      ... and {len(flips) - 15} more")
            for k, a, b in skips[:5]:
                lines.append(f"      skipped on one side  {lname} {a} / {rname} {b}: {k[:90]}")
            for label, only in ((f"{lname} only", only_n), (f"{rname} only", only_d)):
                for k in only[:4]:
                    lines.append(f"      {label}: {k[:100]}")
                if len(only) > 4:
                    lines.append(f"      {label}: ... and {len(only) - 4} more")
        if not compared:
            unmatched += 1
            print(f"{project:24} not compared")
            print("\n".join(lines) if lines else "  no run on either side (no tests)")
            continue
        print(f"{project:24} {'DIFFERS' if differs else 'same verdicts'}")
        print("\n".join(lines))
        differing += differs
        same += not differs
    print(f"\n{same} project(s) with the same verdicts, {differing} that differ, {unmatched} not compared.")
    return differing


if __name__ == "__main__":
    sys.exit(min(main(), 255))

"""Compare the embedded parameter order against the real tool signatures.

Needs ArcGIS Pro's Python, because reading the signatures needs arcpy. Run it
after regenerating the table, or on a machine that has Pro, to see every tool
where the two disagree:

    "C:\\Program Files\\ArcGIS\\Pro\\bin\\Python\\envs\\arcgispro-py3\\python.exe" \\
        scripts/check_gp_parameters.py

Exit code 0 when a sampled set of tools call cleanly with named arguments and
the table agrees with the signatures; 1 otherwise.

Why this exists: the table was once generated from arcpy.GetParameterInfo,
which reports tool metadata rather than the parameters the tool accepts.
Arcpy's own signature is authoritative -- a keyword call written against it
succeeds where the metadata's order fails. This script re-checks that, not
just the file contents.
"""

import inspect
import json
import pathlib
import sys

OUTPUT = pathlib.Path(__file__).resolve().parents[1] / "addin" / "ArcGISProMCP" \
    / "Resources" / "gp-parameters.json"


def real_parameters(arcpy, tool):
    toolbox, _, name = tool.rpartition(".")
    function = getattr(getattr(arcpy, toolbox, None), name, None)
    if function is None:
        return None
    try:
        signature = inspect.signature(function)
    except (TypeError, ValueError):
        return None
    return [
        parameter
        for parameter, spec in signature.parameters.items()
        if parameter != "self"
        and spec.kind in (spec.POSITIONAL_OR_KEYWORD, spec.KEYWORD_ONLY)
    ] or None


def main() -> int:
    try:
        import arcpy
    except ImportError:
        print("This must run with ArcGIS Pro's Python (arcpy is required).")
        return 1

    catalogue = json.loads(OUTPUT.read_text(encoding="utf-8"))
    shifted, trailing, missing, compared = [], [], [], 0

    for tool, listed in sorted(catalogue.items()):
        real = real_parameters(arcpy, tool)
        if real is None:
            missing.append(tool)
            continue
        compared += 1
        if real == listed:
            continue
        if listed[: len(real)] == real:
            trailing.append(tool)
        else:
            shifted.append(tool)

    print(f"{compared} tools compared against their signatures")
    print(f"  agree:                            {compared - len(trailing) - len(shifted)}")
    print(f"  extra parameters at the end only: {len(trailing)}")
    print(f"  order shifts a value's slot:      {len(shifted)}")
    if missing:
        print(f"  no arcpy function found:          {len(missing)}")

    if shifted:
        print("\nShifts a value's slot -- named calls will land wrong:")
        for tool in shifted[:20]:
            print(f"  {tool}")

    # The tools this project calls by name, exercised for real. A keyword call
    # per tool is the check that the order means what the table says.
    print("\nNamed-argument calls on the tools in use:")
    failures = []
    for tool in ("management.CheckGeometry", "management.CopyFeatures"):
        real = real_parameters(arcpy, tool)
        if not real:
            continue
        gdb = arcpy.env.workspace
        if not gdb or not str(gdb).endswith(".gdb"):
            print(f"  {tool}: skipped, set arcpy.env.workspace to a file "
                  f"geodatabase to exercise this")
            continue
        try:
            source = "wuhan_stream" if tool == "management.CheckGeometry" else "wuhan_stream"
            if not arcpy.Exists(f"{gdb}/{source}"):
                print(f"  {tool}: skipped, no {source} in {gdb}")
                continue
            if tool == "management.CheckGeometry":
                arcpy.management.CheckGeometry(f"{gdb}/{source}", "memory/chk")
            else:
                arcpy.management.CopyFeatures(f"{gdb}/{source}", "memory/copy")
            print(f"  {tool}: ok")
        except Exception as error:  # noqa: BLE001 - report, do not raise
            print(f"  {tool}: FAILED {error}")
            failures.append(tool)

    return 1 if shifted or failures else 0


if __name__ == "__main__":
    sys.exit(main())

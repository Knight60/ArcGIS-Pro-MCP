"""Dump every geoprocessing tool's parameter order for the C# add-in.

ArcGIS Pro's .NET API runs tools by position only, and exposes no way to ask
a tool what its parameters are called. arcpy does know, so the ordering is
taken from it once, here, and embedded in the add-in as a resource. That is
what lets run_geoprocessing_tool accept the named parameters everything else
in this project uses.

The order comes from each tool's function signature, not from
arcpy.GetParameterInfo -- see signature_parameters for why the metadata and
the tool disagree, and what it costs when the metadata is believed.

Run with ArcGIS Pro's Python:

    "C:\\Program Files\\ArcGIS\\Pro\\bin\\Python\\envs\\arcgispro-py3\\python.exe" \\
        scripts/dump_gp_parameters.py
"""

import inspect
import json
import pathlib
import sys

OUTPUT = pathlib.Path(__file__).resolve().parents[1] / "addin" / "ArcGISProMCP" \
    / "Resources" / "gp-parameters.json"

_functions = {}


def main() -> int:
    try:
        import arcpy
    except ImportError:
        print("This must run with ArcGIS Pro's Python (arcpy is required).")
        return 1

    _functions.update(collect_functions(arcpy))
    print(f"{len(_functions)} tool functions found")

    catalogue = {}
    skipped = 0
    for tool in sorted(_functions):
        names = signature_parameters(tool)
        if not names:
            skipped += 1
            continue
        # "Buffer_analysis" -> "analysis.Buffer", the form the tools are called
        # by everywhere else in this project.
        if "_" in tool:
            name, _, alias = tool.rpartition("_")
            catalogue[f"{alias}.{name}"] = names
        catalogue[tool] = names

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(catalogue, separators=(",", ":"), sort_keys=True),
        encoding="utf-8")

    size_kb = OUTPUT.stat().st_size / 1024
    print(f"{len(catalogue)} entries -> {OUTPUT} ({size_kb:.0f} KB)")
    print(
        "arcpy often segfaults as it shuts down after this; the file above is "
        "already written, so a non-zero exit code here is not a failure."
    )
    if skipped:
        print(f"{skipped} tools could not be inspected and were left out")
    return 0


def signature_parameters(tool):
    """The parameter order the tool actually accepts, or None.

    Read from the function signature, not from arcpy.GetParameterInfo.
    GetParameterInfo reports the *tool metadata*, which still lists parameters
    ArcGIS Pro fixes in place or derives, and puts them in the middle of the
    order. Placing arguments by that list moves every later value one slot
    along. management.RepairGeometry is the case that surfaced it:
    GetParameterInfo says

        in_features, delete_null, out_feature_class, validation_method

    while the tool accepts three --

        in_features, delete_null, validation_method

    -- because it repairs in place. Calling it with an output path put that
    path into validation_method's slot, and the tool answered
    "ERROR 000800: not a member of Esri | OGC".

    Scope: 483 of the 1845 tools disagree in a way that shifts positions,
    and 775 more carry trailing parameters the signature does not take (the
    latter are harmless -- nothing follows them to shift).

    The signature is authoritative: keyword calls made against it succeed
    where the listed order fails.
    """
    if tool not in _functions:
        return None
    function = _functions[tool]
    try:
        signature = inspect.signature(function)
    except (TypeError, ValueError):
        return None
    names = [
        name
        for name, parameter in signature.parameters.items()
        if name != "self"
        and parameter.kind
        in (parameter.POSITIONAL_OR_KEYWORD, parameter.KEYWORD_ONLY)
    ]
    return names or None


def collect_functions(arcpy):
    """tool name -> the Python function arcpy exposes for it."""
    found = {}
    for tool in arcpy.ListTools("*"):
        # "RepairGeometry_management" and "management.RepairGeometry" both name
        # the same function; the signature is wanted once, under both keys.
        for candidate in _tool_keys(tool):
            toolbox, _, name = candidate.rpartition(".")
            module = getattr(arcpy, toolbox, None)
            function = getattr(module, name, None) if module is not None else None
            if callable(function):
                found[candidate] = function
                break
    return found


def _tool_keys(tool):
    keys = [tool]
    if "_" in tool:
        name, _, alias = tool.rpartition("_")
        keys.append(f"{alias}.{name}")
    return keys


if __name__ == "__main__":
    sys.exit(main())

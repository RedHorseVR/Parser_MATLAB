"""RoundTrip - the check. After the parser has written the flow code file, this reads that file back, writes the MATLAB its rows stand for, and compares it with the source the parser started from. Two comparisons, both made here, in this process, with no formatter and no other program:
  1. the lines: the export and the source, line by line.
  2. the tree: the library reads the export and the source, and the statements of both (each module, loop, if and call, in order) must be the same.
Not compared: blank lines (a flow code file does not carry them), the white space at the start and the end of a line (the export puts the indentation back from the structure) and how many spaces stand in front of a % comment that follows code.
There is no MATLAB formatter to bring both texts to one shape, so the source is compared as it is: the parser writes each row from a line of the source, so a perfect parse gives back every line.
An empty difference and an equal tree is a perfect round trip. The export is kept in memory; it is written to a file only when it differs (see parse_MATLAB.py)."""

import collections
import difflib
import re

import FlowFile
import FlowToMat
import MatTree

SPACES_BEFORE_COMMENT = re.compile(r"(?<=\S)\s*%")  #   the export writes two spaces in front of a % comment that follows code; the source may have one, or none (the same change is made in both texts)
Check = collections.namedtuple(
    "Check", "exported difference problem"
)  #   the export, the unified diff lines, and what went wrong ('' when nothing)


def squeeze(text):
    """The lines of a text for the comparison: no blank lines, no white space at either end."""
    return [SPACES_BEFORE_COMMENT.sub(" %", line.strip()) for line in text.split("\n") if line.strip()]


def difference(original, exported):
    """The unified diff between the two texts (blank lines and indentation left out); empty when they are the same."""
    return list(
        difflib.unified_diff(
            squeeze(original),
            squeeze(exported),
            "source",
            "from the flow file",
            lineterm="",
            n=2,
        )
    )


def tree_problem(source, exported):
    """'' when the library reads the same statements in both texts; otherwise what differs, in a sentence."""
    try:
        wanted = MatTree.shape(MatTree.parse(source))
        found = MatTree.shape(MatTree.parse(exported))
    except MatTree.SyntaxProblem as problem:
        return "the library cannot read the export: %s" % problem
    if wanted == found:
        return ""
    for number, (a, b) in enumerate(zip(wanted, found), 1):
        if a != b:
            return "the tree of the export differs from the tree of the source: statement %d is a %s in the source and a %s in the export" % (number, a, b)
    return "the tree of the export has %d statements, the source has %d" % (len(found), len(wanted))


def check(source, flow_path):
    """Read the flow file again, export it, and compare it with `source` (the text the parser started from, without VFlow's stamp line)."""
    exported = FlowToMat.export(FlowFile.read_rows(flow_path, notes=True))
    lines = difference(source, exported)
    problem = "" if lines else tree_problem(source, exported)
    return Check(exported, lines, problem)

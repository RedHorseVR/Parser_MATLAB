"""MatNormal - the text of a MATLAB file written one statement to a line, before anything reads it. The normalization gate of the parser: the text is brought to one shape here, once, and the walk, the flow file and the check all work from that shape.
A line is split where a statement, a part of a block or its closing `end` begins after other code on the same line:
  `a = 1; b = 2;`                        ->  `a = 1;` and `b = 2;`
  `if x, y = 1; else z = 3; end`          ->  `if x,` and `y = 1;` and `else` and `z = 3;` and `end`
  `for i = 1:3 disp(i); end`              ->  `for i = 1:3` and `disp(i);` and `end`
The tree says where each statement starts (MatTree), so a `;` inside a matrix `[1 2; 3 4]`, a `,` inside an argument list and a `'` that is a string or a transpose are never taken for a break. A comment stays at the end of the line it was on.
The split is checked before it is used: the characters that are not white space are the same before and after, in the same order, and the new text, read again, needs no further split. Otherwise the parser stops (NormalProblem). Nothing is added, nothing is taken away, no comment is moved off its code."""

import collections

import MatTree
from MatTree import CLAUSES, COMPOUND, END, ITEMS

Normal = collections.namedtuple("Normal", "text splits")  #   the normalized text, and how many lines were split into more lines
STATEMENT_HOLDERS = ("source_file", MatTree.BLOCK)  #   a named child of these starts a statement


class NormalProblem(Exception):
    """The split changed more than white space, or left a line that needs another split (a fault of the parser, never of the file)."""


def starts_a_piece(node):
    """True when `node` begins something that must have a line of its own: a statement, a part of a block (else, case, catch ...), an item of a class body, or the `end` that closes a block."""
    parent = node.parent
    if parent is None or node.type == MatTree.COMMENT:
        return False
    if node.type == END:
        return parent.type in COMPOUND
    if node.type in CLAUSES:
        return True
    if parent.type in STATEMENT_HOLDERS:
        return node.is_named
    return node.type in ITEMS.get(parent.type, ())


def cut_offsets(tree, data):
    """The byte offsets where a new line must begin: a piece starts on a line after other code."""
    found = set()
    for node in MatTree.MatTree.walk(tree.root, starts_a_piece):
        line_start = data.rfind(b"\n", 0, node.start_byte) + 1
        if data[line_start : node.start_byte].strip():
            found.add(node.start_byte)
    return sorted(found)


def split_text(data, cuts):
    """(the text with a line break at each cut and the indentation of its line, how many lines were split)."""
    out = []
    splits = 0
    position = 0
    index = 0
    for line in data.split(b"\n"):
        end = position + len(line)
        here = []
        while index < len(cuts) and cuts[index] <= end:
            here.append(cuts[index] - position)
            index += 1
        if here:
            indent = line[: len(line) - len(line.lstrip())]
            edges = [0] + here + [len(line)]
            pieces = [line[a:b].strip() for a, b in zip(edges, edges[1:])]
            out.append(indent + pieces[0])
            out.extend(indent + piece for piece in pieces[1:])
            splits += 1
        else:
            out.append(line)
        position = end + 1
    return b"\n".join(out).decode("utf-8"), splits


def normalize(text):
    """The Normal of a text (lines separated by \\n)."""
    data = text.encode("utf-8")
    cuts = cut_offsets(MatTree.parse(text), data)
    if not cuts:
        return Normal(text, 0)
    result, splits = split_text(data, cuts)
    if "".join(text.split()) != "".join(result.split()):
        raise NormalProblem("the split of lines changed more than white space")
    if cut_offsets(MatTree.parse(result), result.encode("utf-8")):
        raise NormalProblem("the text still holds more than one statement on a line after the split")
    return Normal(result, splits)

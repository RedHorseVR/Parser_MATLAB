"""MatToFlow - the tree of a MATLAB file (MatTree) and its comments (MatScan) as the rows of a flow code file. The parser's one pass: it walks the tree once and writes the rows. It writes no MATLAB and no commented copy of the source.
A row is a line of the source: the text of a row is the line as it stands in the source (white space at both ends off, a % comment cut off into the row's comment), never rebuilt from the tree. The tree decides only what a line IS (a header, an else, an end).
	function ... end, classdef ... end, properties, methods, events, enumeration, spmd     input(header) ... end(end)
	for, parfor, while                                                                       loop(header) ... lend(end)
	if / elseif / else                    branch(if a) path() ... path(elseif b) ... path(else) ... bend(end)
	switch / case / otherwise             branch(switch a) path(case 1) ... path(otherwise) ... bend(end)
	try / catch                           branch(try) path() ... path(catch err) ... bend(end)
	import, clear, tic, toc, hold on/off  event(...)
	disp, fprintf, display                output(...)
	a call, as a statement of its own, of a function this file declares        process(...)
	anything else on one line             set(the statement)      (an assignment, a command, a call of a library function, break, return)
	a comment on its own line             a set row with no text and the comment      a % comment after code: the comment of that row
	a %{ ... %} comment                   generic rows exactly as in the source (a box when it has several lines)
A function that has no `end` (MATLAB lets a function end at the next function or at the end of the file) is an input with an end row that holds nothing: the exporter writes nothing for it, so the round trip stays exact.
A statement over several lines that has no body (a matrix over many lines, a call whose arguments go on after `...`): a note line `;@beginvar`, one generic row for each of its lines exactly as in the source, a note line `;@endvar`. VFlow draws what is between them as one box. A statement over several lines of brackets that would pass 100 characters as one line is drawn as a branch per opening bracket, a row per element, a bend per closer.
Every line of the source lands in exactly one row, or is a blank line (not carried), or is a line of a box. A line that no statement of the tree places is a generic row and is counted in `flat`.
The text is first brought to one statement to a line (MatNormal). This is the walk of Parser_SCAD (ScadToFlow) with the tree of tree-sitter-matlab."""

import re

import FlowToMat
import MatTree
from FlowFile import BEGIN_VAR, END_VAR, NOTE, Row
from MatTree import MatTree as Nodes

FIRST_WORD = re.compile(r"([A-Za-z_]\w*)")
CALLS = ("function_call", "command")  #   the statements that can be a call of a function written on a line of its own
OUTPUT_NAMES = ("disp", "fprintf", "display")  #   the functions that put text out: a program's output
EVENT_NAMES = ("import", "clear", "tic", "toc", "hold")  #   Luis, 2026-12-12: these are events (import brings names in; clear, tic, toc, hold on and hold off set the stage). One table, to be adjusted later (a pin)
LIMIT = 100  #   characters: a statement over several lines of brackets that would be longer than this as one line is drawn as a nested structure (the width of the other parsers)
OPENERS_TEXT = "([{"
CLOSERS_TEXT = ")]}"
END = 10**9  #   a line number after every line of any file


class Walker:
    def __init__(self, scan, tree, progress=None):
        self.scan = scan
        self.tree = tree
        self.lines = scan.lines
        self.progress = progress  #   Progress.py: told the line of each statement as it is written (None: nobody is told)
        self.rows = []
        self.row_lines = []  #   the source line each row came from (parallel to rows)
        self.last = 0  #   the last line of the source that has been written
        self.flat = []  #   lines that no statement placed: generic rows
        self.boxed = []  #   (first, last) of each statement written as a box
        self.nested = []  #   (first, last) of each long statement drawn as a nested structure
        self.functions = tree.functions()
        self.at = self.side_items()

    def side_items(self):
        """first line -> (last line, kind) of every comment on its own lines."""
        found = {}
        for line in self.scan.standalone:
            found[line] = (line, "comment")
        for first, last in self.scan.blocks.items():
            found[first] = (last, "block")
        return found

    def first(self, node):
        return Nodes.first_line(node)

    def last_of(self, node):
        return Nodes.last_line(node)

    def code(self, line):
        return self.scan.code_of(line)

    def walk(self):
        """The rows of a file."""
        self.block(self.tree.nodes, END)
        return self.rows

    def add(self, kind, text, comment=None, line=0):
        self.rows.append(Row(kind, text, comment))
        self.row_lines.append(line)

    # ---- lines that are not statements ------------------------------------------------------------------
    def fill(self, before):
        """Write what stands in the source between the last written line and line `before`: comments, and any code line that no statement placed."""
        number = self.last + 1
        limit = min(before, len(self.lines) + 1)
        while number < limit:
            item = self.at.get(number)
            if item is not None:
                self.side(number, item)
            elif number in self.scan.inside:
                pass
            elif self.lines[number - 1].strip():
                self.stray(number)
            number = max(number, self.last) + 1

    def side(self, first, item):
        last, kind = item
        if kind == "comment":
            self.add("set", "", self.scan.standalone[first], first)
        else:
            self.lines_as(first, last, "generic")
        self.last = max(self.last, last)

    def stray(self, number):
        """A code line the tree did not place: a generic row, exactly as it is."""
        self.add("generic", self.code(number), self.scan.trailing.get(number), number)
        self.flat.append(number)
        self.last = number

    def lines_as(self, first, last, kind):
        """Lines first..last that stand as they are: one generic row for a single line, a box for several."""
        if first == last:
            self.add(kind, self.lines[first - 1].strip(), None, first)
        else:
            self.box(first, last)

    def box(self, first, last):
        """Several lines as one box: the begin mark, each line a generic row (the white space in front of the first line is left off, each four spaces inside become one tab, the export puts the indentation back from where the box stands), the end mark."""
        self.add(NOTE, BEGIN_VAR, None, first)
        base = self.lines[first - 1][: self.scan.indent(first)]
        for number in range(first, last + 1):
            line = self.lines[number - 1]
            line = line[len(base) :] if line.startswith(base) else line.lstrip()
            run = len(line) - len(line.lstrip(" "))
            self.add("generic", "\t" * (run // 4) + " " * (run % 4) + line[run:].rstrip(), None, number)
        self.add(NOTE, END_VAR, None, last)

    # ---- the pieces a statement is made of ----------------------------------------------------------------
    def opener(self, kind, first, header_last):
        """The header of a block, from line `first` to its last line: one row for the first line, each other line a generic row."""
        self.add(kind, self.code(first), self.scan.trailing.get(first), first)
        for number in range(first + 1, header_last + 1):
            self.add("generic", self.lines[number - 1].strip(), None, number)
        self.last = max(self.last, header_last)

    def closer(self, kind, line):
        """The row of the line that closes a block (`end`, with a comment after it)."""
        self.add(kind, self.code(line), self.scan.trailing.get(line), line)
        self.last = max(self.last, line)

    def kind_of(self, node, text):
        """output, event, process or set: from the first word of a call written on a line of its own."""
        word = FIRST_WORD.match(text)
        if node.type in CALLS and word:
            name = word.group(1)
            if name in OUTPUT_NAMES:
                return "output"
            if name in EVENT_NAMES:
                return "event"
            if name in self.functions:
                return "process"
        return "set"

    def simple(self, node):
        """A statement that is written as it stands: one row, or a box when it is over several lines."""
        first, last = self.first(node), self.last_of(node)
        if last == first:
            text = self.code(first)
            self.add(self.kind_of(node, text), text, self.scan.trailing.get(first), first)
        elif not self.nest(first, last):
            self.box(first, last)
            self.boxed.append((first, last))
        self.last = max(self.last, last)

    def plan(self, first, last):
        """[(role, line)] for the lines first..last of a statement written over several lines of brackets, where role is open (a line that ends with `(`, `[` or `{`), close (a line that starts with a closer and closes one level), plain, or side (a comment); None when the lines are not drawn that way: a line that opens or closes in the middle, two levels closed on one line, a quote or a `...` in the code."""
        found = []
        depth = 0
        number = first
        while number <= last:
            item = self.at.get(number)
            if item is not None:
                found.append(("side", number))
                number = item[0] + 1
                continue
            if number in self.scan.inside:
                number += 1
                continue
            text = self.code(number)
            number += 1
            if not text:
                continue
            if "'" in text or '"' in text or "..." in text:
                return None
            lowest, net = 0, 0
            for char in text:
                net += (char in OPENERS_TEXT) - (char in CLOSERS_TEXT)
                lowest = min(lowest, net)
            if net > 0 and text[-1] in OPENERS_TEXT and lowest == 0:
                role = "open"
            elif net == -1 and lowest == -1 and text[0] in CLOSERS_TEXT:
                role = "close"
            elif net == 0 and lowest == 0:
                role = "plain"
            else:
                return None
            depth += net
            if depth < 0:
                return None
            found.append((role, number - 1))
        if depth != 0 or not any(role == "open" for role, _ in found):
            return None
        return found

    def nest(self, first, last):
        """A statement over several lines of brackets that would be over LIMIT characters as one line (a long matrix): each line that ends with an opening bracket is a branch with an empty path, each line that starts with its closer is the bend, and every other line a row of its own between them; the comments go with the row they stand in front of. True when written; False (nothing written) when it is short or its lines are not shaped that way. A short statement stays a box."""
        lines = [self.code(number) for number in range(first, last + 1) if number not in self.scan.inside and number not in self.scan.comment_lines and self.lines[number - 1].strip()]
        if len(" ".join(lines)) <= LIMIT:
            return False
        found = self.plan(first, last)
        if found is None:
            return False
        for role, number in found:
            if role == "side":
                self.side(number, self.at[number])
            elif role == "open":
                self.add("branch", self.code(number), self.scan.trailing.get(number), number)
                self.add("path", "", None, number)
            elif role == "close":
                self.add("bend", self.code(number), self.scan.trailing.get(number), number)
            else:
                self.add("set", self.code(number), self.scan.trailing.get(number), number)
            self.last = max(self.last, number)
        self.nested.append((first, last))
        return True

    # ---- statements ---------------------------------------------------------------------------------------
    def block(self, nodes, bound):
        """The statements of a body, with the comments and stray lines between them. `bound` is the line that ends the body (END: the end of the file)."""
        for node in nodes:
            first = self.first(node)
            if first <= self.last:
                continue
            self.fill(first)
            if self.progress is not None:
                self.progress.reach(first)
            if first <= self.last:
                continue
            self.statement(node)
        self.fill(bound)

    def statement(self, node):
        first, last = self.first(node), self.last_of(node)
        if last == first:
            self.simple(node)
        elif node.type in MatTree.INPUTS:
            self.body_statement(node, "input", "end")
        elif node.type in MatTree.LOOPS:
            self.body_statement(node, "loop", "lend")
        elif node.type in MatTree.BRANCHES:
            self.chain(node)
        else:
            self.simple(node)

    def body_statement(self, node, opening, closing):
        """A function, a class part, a loop: the header, the statements, the `end`. Anything the flow file cannot show is a box."""
        first, header = self.first(node), Nodes.header_last(node)
        kids = Nodes.kids(node)
        close = Nodes.end_line(node)
        if any(self.first(kid) <= header for kid in kids):
            self.simple(node)
            return
        if close is None and node.type != "function_definition":
            self.simple(node)
            return
        self.opener(opening, first, header)
        if close is None:
            self.open_ended(kids)
        else:
            self.block(kids, close)
            self.closer(closing, close)

    def open_ended(self, kids):
        """The body of a function with no `end`: the statements, then an end row that holds nothing, on the last line of the last statement. The comments after it belong to what follows."""
        self.block(kids, self.last_of(kids[-1]) + 1 if kids else self.last + 1)
        self.add("end", "", None, self.last)

    def parts(self, node):
        """[(first line, last line of its header, statements)] for each part of an if, switch or try, and the line of the `end`; None when the chain is not written the way a flow file can show it."""
        close = Nodes.end_line(node)
        if close is None:
            return None
        found = []
        if node.type != "switch_statement":
            found.append((self.first(node), Nodes.header_last(node), Nodes.kids(node)))
        for clause in Nodes.clauses(node):
            found.append((self.first(clause), Nodes.header_last(clause), Nodes.kids(clause)))
        if node.type == "switch_statement":
            found.insert(0, (self.first(node), Nodes.header_last(node), []))
        for first, header, kids in found:
            if any(self.first(kid) <= header for kid in kids):
                return None
        return found, close

    def chain(self, node):
        """A branch: the header, an empty first path (not for a switch: its first `case` is the first path), each body, and between two bodies the path (the line that begins the next part); the `end` closes the branch."""
        found = self.parts(node)
        if found is None:
            self.simple(node)
            return
        parts, close = found
        switch = node.type == "switch_statement"
        self.opener("branch", parts[0][0], parts[0][1])
        if not switch:
            self.add("path", "", None, parts[0][0])
        for index, (first, header, kids) in enumerate(parts):
            bound = parts[index + 1][0] if index + 1 < len(parts) else close
            if index:
                self.opener("path", first, header)
            self.block(kids, bound)
        self.closer("bend", close)


def rows_of(scan, tree, progress=None):
    """(rows, walker) for a file."""
    walker = Walker(scan, tree, progress)
    rows = walker.walk()
    FlowToMat.export(rows)  #   rows that do not pair up are found here, loudly
    return rows, walker

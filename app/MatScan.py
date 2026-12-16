"""MatScan - what the tree does not decide, read from the comments of a MATLAB source: where they are.
The tree (MatTree) says what a statement IS and on which lines it stands. The text of every row is the line of the source, so the comments are taken from the comment nodes of the tree:
  trailing    a `%` comment after code on its line (the text after the `%`)
  standalone  a `%` comment on a line of its own (consecutive ones are one node for the grammar; each line is its own)
  blocks      a `%{ ... %}` comment that stands alone on its lines (first line -> last line)
  inside      the lines that continue such a block after its first line
The tree reads the strings, so a `%` in `fprintf('%d')` and the transpose mark in `a'` are never comments. A `...` continuation is code, not a comment.
Nothing here writes a row. Lines count from 1. A column is a character of the line."""

import re

import MatTree

NEWLINES = re.compile(r"\r\n|\r|\n")
OPEN_BLOCK = "%{"
CLOSE_BLOCK = "%}"


class ScanProblem(Exception):
    """A comment that cannot be drawn the way the flow file shows comments (a fault of the source, never silently changed)."""


class Scan:
    def __init__(self, text, tree):
        self.lines = NEWLINES.split(text)
        self.trailing = {}  #   line -> text after the % of a comment that follows code
        self.standalone = {}  #   line -> text after the % of a line that holds only a comment
        self.comment_col = {}  #   line -> column of the % of both kinds
        self.blocks = {}  #   first line -> last line of a %{ %} comment that stands alone on its lines
        self.inside = set()  #   the lines that continue a %{ %} comment after its first line
        for node in tree.comments():
            self.take(node)
        self.comment_lines = set(self.standalone)  #   the lines that hold nothing but comment
        for first, last in self.blocks.items():
            self.comment_lines.update(range(first, last + 1))

    def column(self, row, byte_column):
        """The character column of a byte column of a line."""
        return len(self.lines[row].encode("utf-8")[:byte_column].decode("utf-8"))

    def take(self, node):
        """One comment node: a block, or one or more `%` lines."""
        first, last = node.start_point[0], node.end_point[0]
        column = self.column(first, node.start_point[1])
        if first == last:
            self.line(first, column)
            return
        words = [line.strip() for line in self.lines[first : last + 1]]
        if words[0] == OPEN_BLOCK and words[-1] == CLOSE_BLOCK:
            if self.lines[first][:column].strip():
                raise ScanProblem("line %d: a %%{ comment must stand alone on its line" % (first + 1))
            self.blocks[first + 1] = last + 1
            self.inside.update(range(first + 2, last + 2))
            return
        for row in range(first, last + 1):
            if row != first and not self.lines[row].lstrip().startswith("%"):
                raise ScanProblem("line %d: this comment runs over lines that do not each begin with %%, so its lines cannot be told from code" % (first + 1))
            self.line(row, column if row == first else self.lines[row].index("%"))

    def line(self, row, column):
        """A `%` comment of one line."""
        number = row + 1
        text = self.lines[row]
        self.comment_col[number] = column
        body = text[column + 1 :].rstrip()
        if text[:column].strip():
            self.trailing[number] = body
        else:
            self.standalone[number] = body

    def code_of(self, line):
        """The line as code: its % comment cut off, white space at both ends removed."""
        text = self.lines[line - 1]
        cut = self.comment_col.get(line)
        if cut is not None and line in self.trailing:
            text = text[:cut]
        return text.strip()

    def indent(self, line):
        text = self.lines[line - 1]
        return len(text) - len(text.lstrip())


def scan_of(text):
    """(tree, scan) of a text."""
    tree = MatTree.parse(text)
    return tree, Scan(text, tree)

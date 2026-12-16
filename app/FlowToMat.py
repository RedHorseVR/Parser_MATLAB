"""FlowToMat - the rows of a flow code file as MATLAB. This is the check's half of the round trip: the parser writes the rows, this reads them back and writes the code they stand for.
Same tree of what is inside what as VFlow's Export (VFExport.code_text and VFCodeView.tree_items, as the exporter of Parser_Python has it):
	input / loop / branch     its line (the header), then what is inside one level in
	path                      an empty path writes nothing; any other path is the line that begins the next part (`elseif b`, `else`, `case 2`, `catch err`), written level with its branch
	end / lend / bend         its line (`end`), written level with what it closes; a closer that holds nothing (a function with no `end`) writes nothing
	generic                   the line exactly as it is (and its comment, after two spaces and %)
	any other row             its text, then two spaces and % and its comment; a row with no text is a comment line, or an empty line
	inline box                the rows between ;@begininline and ;@endinline are generic rows (the combine pass writes them so): the first word of a row's comment is the kind it had; the export writes each as the row it was
MATLAB has no braces and no second family of rows that must close each other.
When the parsers share a library this module moves into it, as it is."""

from FlowFile import BEGIN_INLINE, BEGIN_VAR, CLOSERS, COMPOUND, KINDS, LINEAR, NOTE, OPENERS, FlowError, Row

INDENT = "    "
COMMENT = "%"  #   what a comment begins with in MATLAB


class Exporter:
    def __init__(self):
        self.lines = []
        self.stack = []  #   [kind, depth of the line that opened it, index of the row, its text]
        self.depth = 0  #   the depth of the lines being written
        self.box = False  #   inside a begin and end mark: the generic rows are code, indented from where the box stands
        self.inline = False  #   inside an inline box: a generic row's comment starts with the kind it had

    def run(self, rows):
        for index, row in enumerate(rows):
            self.one(index, row)
        if self.stack:
            raise FlowError("the rows end with a %s that is never closed (row %d)" % (self.stack[-1][0], self.stack[-1][2] + 1))
        return "".join(line + "\n" for line in self.lines)

    def one(self, index, row):
        if row.kind == NOTE:
            self.box = row.text in (BEGIN_VAR, BEGIN_INLINE)
            self.inline = row.text == BEGIN_INLINE
        elif row.kind in OPENERS:
            self.put(self.depth, row)
            self.stack.append([row.kind, self.depth, index, row.text.strip()])
            self.depth += 1
        elif row.kind == "path":
            self.path(index, row)
        elif row.kind in CLOSERS:
            self.close(index, row)
        else:
            self.put(self.depth, row)

    def top(self, index, row, allowed):
        """The row that is open now, which must be one of `allowed`."""
        if not self.stack or self.stack[-1][0] not in allowed:
            raise FlowError("row %d: %s closes nothing" % (index + 1, row.kind))
        return self.stack[-1]

    def path(self, index, row):
        if not self.stack or self.stack[-1][0] not in ("branch", "loop"):
            raise FlowError("row %d: a path outside a branch or a loop" % (index + 1))
        opened = self.top(index, row, ("branch", "loop"))[1]
        if row.text.strip() or row.comment is not None:
            self.put(opened, row)
        self.depth = opened + 1

    def close(self, index, row):
        top = self.top(index, row, (CLOSERS[row.kind],))
        self.stack.pop()
        if row.text.strip() or row.comment is not None:
            self.put(top[1], row)
        self.depth = top[1]

    @staticmethod
    def was(row):
        """The row an inline box's generic row stands for (kind from the first word of its comment); None when the comment does not start with a linear kind."""
        word = (row.comment or "").split(" ", 1)[0]
        if word not in LINEAR:
            return None
        return Row(word, row.text, None if row.comment == word else row.comment[len(word) + 1 :])

    def put(self, depth, row):
        if row.kind == "generic" and self.inline and self.was(row) is not None:
            self.put(depth, self.was(row))
        elif row.kind == "generic" and self.box:
            level = len(row.text) - len(row.text.lstrip("\t"))  #   a tab in front of a row of a box is one level
            self.lines.append(INDENT * (depth + level) + row.text[level:] if row.text.strip() else "")
        elif row.kind == "generic":
            self.lines.append(row.text if row.comment is None else row.text + "  " + COMMENT + row.comment)
        elif not row.text and row.comment is None:
            self.lines.append("")
        elif not row.text:
            self.lines.append(INDENT * depth + COMMENT + row.comment)
        else:
            self.lines.append(INDENT * depth + row.text + ("" if row.comment is None else "  " + COMMENT + row.comment))


def export(rows):
    """The MATLAB text of the rows."""
    return Exporter().run(rows)

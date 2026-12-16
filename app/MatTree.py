"""MatTree - the tree of a MATLAB source, read by the Python library tree-sitter (MIT) with the grammar package tree-sitter-matlab (MIT) inside this program: a library call, no process, no file written.
Only Parser.parse is called, on the text it is given. The tree is only structure: where a function, a class, a loop, an if, a switch or a try begins and ends, and which statements stand inside it. Every node keeps its line and column. The text of every row is the line of the source (MatToFlow), never rebuilt from the tree.
This grammar also reads the comments (a node of type comment), so MatScan takes them from the tree: a `%` inside a string and the transpose mark `'` are never mistaken for a comment.
The library is imported when the first tree is asked for, so a computer that does not have it is asked to install it (Needs.py, Install.py) and does not get a traceback."""

COMMENT = "comment"
END = "end"
CLAUSES = ("elseif_clause", "else_clause", "case_clause", "otherwise_clause", "catch_clause")  #   the parts of an if, a switch and a try that begin with a word of their own
INPUTS = ("function_definition", "class_definition", "properties", "methods", "events", "enumeration", "spmd_statement")  #   a block that is drawn as an input and its end
LOOPS = ("for_statement", "while_statement")  #   parfor is a for_statement for this grammar
BRANCHES = ("if_statement", "switch_statement", "try_statement")
ITEMS = {  #   the items of a body that has no `block` node: the nodes that stand inside it
    "class_definition": ("properties", "methods", "events", "enumeration"),
    "properties": ("property",),
    "methods": ("function_definition", "function_signature"),
    "events": ("identifier",),
    "enumeration": ("enum",),
}
BLOCK = "block"
COMPOUND = INPUTS + LOOPS + BRANCHES


class SyntaxProblem(Exception):
    """The text is not MATLAB the library can read: the line and column where it first goes wrong, and the line."""


class Tree:
    """The statements of a text and where each stands. Lines count from 1."""

    def __init__(self, text, root):
        self.text = text
        self.root = root
        self.nodes = [node for node in root.children if node.is_named and node.type != COMMENT]  #   the statements of the file, in order

    def comments(self):
        """Every comment node of the tree, in the order of the text."""
        return MatTree.walk(self.root, MatTree.is_comment)

    def functions(self):
        """The names of the functions this file declares (a call of one of them is a process row)."""
        names = set()
        for node in MatTree.walk(self.root, MatTree.is_function):
            for child in node.children:
                if child.type == "identifier":
                    names.add(child.text.decode("utf-8"))
                    break
        return names


class MatTree:
    """The small helpers on nodes. Static, so there is nothing to build."""

    @staticmethod
    def is_comment(node):
        return node.type == COMMENT

    @staticmethod
    def is_function(node):
        return node.type == "function_definition"

    @staticmethod
    def is_error(node):
        return node.is_error or node.is_missing

    @staticmethod
    def is_code(node):
        """A named node that is not a comment."""
        return node.is_named and node.type != COMMENT

    @staticmethod
    def walk(node, wanted):
        """Every node under `node` (itself first) for which wanted(node) is true, in the order of the text."""
        found = []
        stack = [node]
        while stack:
            current = stack.pop()
            if wanted(current):
                found.append(current)
            stack.extend(reversed(current.children))
        return found

    @staticmethod
    def first_line(node):
        return node.start_point[0] + 1

    @staticmethod
    def last_line(node):
        """The last line the node holds text on. A node that ends at the start of a line ends on the line before."""
        row, column = node.end_point
        if column == 0 and row > node.start_point[0]:
            return row
        return row + 1

    @staticmethod
    def kids(node):
        """The statements and items inside a node (comments left out): the children of its block, or its items; empty when it has none."""
        for child in node.children:
            if child.type == BLOCK:
                return [item for item in child.children if item.is_named and item.type != COMMENT]
        wanted = ITEMS.get(node.type, ())
        return [child for child in node.children if child.type in wanted]

    @staticmethod
    def is_body_start(node, child):
        """True when `child` is where the body of `node` begins (its block, a clause, an item, or the end word)."""
        return child.type == BLOCK or child.type in CLAUSES or child.type == END or child.type in ITEMS.get(node.type, ())

    @staticmethod
    def header_last(node):
        """The last line of the header of a node: its first word and what belongs to it (the condition, the names of a function, the attributes) up to its body."""
        last = MatTree.first_line(node)
        for child in node.children:
            if MatTree.is_body_start(node, child):
                break
            if child.type != COMMENT and child.text.strip():  #   the line break the grammar keeps as a token is not part of the header
                last = max(last, MatTree.last_line(child))
        return last

    @staticmethod
    def end_line(node):
        """The line of the `end` word that closes a node; None when it has none (a function may end at the next function or at the end of the file)."""
        for child in node.children:
            if child.type == END:
                return MatTree.first_line(child)
        return None

    @staticmethod
    def clauses(node):
        return [child for child in node.children if child.type in CLAUSES]

    @staticmethod
    def first_error(root):
        """The first node the library could not read (an error or a missing piece); None when there is none."""
        found = MatTree.walk(root, MatTree.is_error)
        return found[0] if found else None

    @staticmethod
    def shape(tree):
        """The type of every node that is not a comment, in order: what a text says about its structure, whatever its spacing."""
        return [node.type for node in MatTree.walk(tree.root, MatTree.is_code)]


def parse(text):
    """The Tree of the text. SyntaxProblem when the library cannot read it; an empty text is an empty Tree."""
    import tree_sitter_matlab  #   here, after the check of what is installed
    from tree_sitter import Language, Parser

    root = Parser(Language(tree_sitter_matlab.language())).parse(text.encode("utf-8")).root_node
    if root.has_error:
        bad = MatTree.first_error(root)
        row, column = bad.start_point if bad is not None else (0, 0)
        lines = text.split("\n")
        line = lines[row] if row < len(lines) else ""
        raise SyntaxProblem("Syntax error at line %d, column %d: %s" % (row + 1, column + 1, line.strip()))
    return Tree(text, root)


def shape(tree):
    """The types of the nodes of a Tree that are not comments, in order."""
    return MatTree.shape(tree)

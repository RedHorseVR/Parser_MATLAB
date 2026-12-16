"""Tests of Parser_MATLAB_Zide: the rows the parser writes, the exporter, the round trip check, and the harness parts that do not depend on the language.
Run: python test_parser.py   (the libraries must be installed: pip install -r app_tree/requirements.txt)"""

import ast
import glob
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
APP = os.path.join(ROOT, "app")
SAMPLES = os.path.join(ROOT, "test_files")
sys.path.insert(0, APP)

import Combine  # noqa: E402
import Console  # noqa: E402
import EnvPanel  # noqa: E402
import FlowFile  # noqa: E402
import FlowToMat  # noqa: E402
import Install  # noqa: E402
import InstallPanel  # noqa: E402
import Language  # noqa: E402
import Needs  # noqa: E402
import OpenFile  # noqa: E402
import Progress  # noqa: E402
import RoundTrip  # noqa: E402
import MatNormal  # noqa: E402
import MatScan  # noqa: E402
import MatTree  # noqa: E402
import Stamp  # noqa: E402
import WindowPlace  # noqa: E402
import ProjectEnv  # noqa: E402
import parse_MATLAB  # noqa: E402
from FlowFile import Row  # noqa: E402



def rows(text):
    return parse_MATLAB.rows_of(MatNormal.normalize(text).text)[0]


def kinds(text):
    return [row.kind for row in rows(text)]


def pairs(text):
    return [(row.kind, row.text) for row in rows(text) if row.kind != FlowFile.NOTE]


def round_trip(text):
    """The Check of MATLAB text, through a real flow file (the text is normalized first, as the parser does)."""
    text = MatNormal.normalize(text).text
    folder = tempfile.mkdtemp()
    try:
        path = os.path.join(folder, "case.vfc")
        FlowFile.write_file(path, parse_MATLAB.rows_of(text)[0], "_case.m")
        return RoundTrip.check(text, path)
    finally:
        shutil.rmtree(folder)


FUNCTION = "function r = f(a)\n    r = a + 1;\nend\nx = f(2);\n"
IFS = "if a\n    b = 1;\nelseif c\n    b = 2;\nelse\n    b = 3;\nend\n"


class ScanTests(unittest.TestCase):
    def scan(self, text):
        return MatScan.scan_of(text)[1]

    def test_a_comment_after_code_is_the_comment_of_that_line(self):
        scan = self.scan("a = 1; % note\n")
        self.assertEqual(scan.trailing, {1: " note"})
        self.assertEqual(scan.code_of(1), "a = 1;")

    def test_a_percent_in_a_string_is_not_a_comment(self):
        scan = self.scan("fprintf('%d %s', a, b); % real\n")
        self.assertEqual(scan.trailing, {1: " real"})
        self.assertEqual(scan.code_of(1), "fprintf('%d %s', a, b);")

    def test_the_transpose_mark_is_not_a_string_and_a_comment_after_it_is_found(self):
        scan = self.scan("b = a'; c = a'; % t\n")
        self.assertEqual(scan.trailing, {1: " t"})

    def test_a_comment_on_its_own_line_is_standalone_and_a_comment_line(self):
        scan = self.scan("a = 1;\n% alone if\nb = 2;\n")
        self.assertEqual(scan.standalone, {2: " alone if"})
        self.assertEqual(scan.comment_lines, {2})

    def test_consecutive_comment_lines_are_each_standalone(self):
        scan = self.scan("% one\n% two\na = 1;\n")
        self.assertEqual(scan.standalone, {1: " one", 2: " two"})

    def test_a_block_comment_over_lines_is_one_block(self):
        scan = self.scan("%{\none\n%}\na = 1;\n")
        self.assertEqual(scan.blocks, {1: 3})
        self.assertEqual(scan.inside, {2, 3})
        self.assertEqual(scan.comment_lines, {1, 2, 3})

    def test_a_block_comment_after_code_is_refused(self):
        with self.assertRaises((MatScan.ScanProblem, MatTree.SyntaxProblem)):
            self.scan("a = 1; %{\nx\n%}\n")

    def test_a_dots_continuation_is_code_not_a_comment(self):
        scan = self.scan("x = a + ...\n    b;\n")
        self.assertEqual((scan.trailing, scan.standalone), ({}, {}))


class TreeTests(unittest.TestCase):
    def test_the_lines_of_a_statement_are_counted_from_one(self):
        tree = MatTree.parse("a = 1;\nfunction f\n  b = 2;\nend\n")
        self.assertEqual([(MatTree.MatTree.first_line(n), MatTree.MatTree.last_line(n)) for n in tree.nodes], [(1, 1), (2, 4)])

    def test_a_syntax_error_says_the_line_and_the_column(self):
        with self.assertRaises(MatTree.SyntaxProblem) as caught:
            MatTree.parse("a = 1;\nb = [1 2;\nif\n")
        self.assertIn("line ", str(caught.exception))
        self.assertIn("column ", str(caught.exception))

    def test_an_empty_text_is_an_empty_tree(self):
        self.assertEqual(MatTree.parse("").nodes, [])

    def test_the_shape_names_every_node_that_is_not_a_comment_in_order(self):
        shape = MatTree.shape(MatTree.parse("a = 1; % c\nif a\n b = 2;\nend\n"))
        self.assertEqual(shape[:3], ["source_file", "assignment", "identifier"])
        self.assertIn("if_statement", shape)
        self.assertNotIn("comment", shape)

    def test_the_functions_of_a_file_are_named(self):
        self.assertEqual(MatTree.parse("function a\nend\nfunction r = b(x)\nend\n").functions(), {"a", "b"})

    def test_the_library_prints_nothing_of_its_own(self):
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(MatTree.SyntaxProblem):
            MatTree.parse("if\n")
        self.assertEqual(out.getvalue(), "")


class NormalTests(unittest.TestCase):
    def test_the_split_changes_only_white_space(self):
        found = MatNormal.normalize("a = 1; b = 2; % c\nfigure(1); hold on;\n")
        self.assertEqual(found.text.split("\n")[:5], ["a = 1;", "b = 2; % c", "figure(1);", "hold on;", ""])
        self.assertEqual(found.splits, 2)

    def test_a_semicolon_in_a_matrix_a_string_or_a_comment_is_not_a_break(self):
        text = "A = [1 2; 3 4];\ns = 'a;b';\n% x; y\nc = {1; 2};\n"
        self.assertEqual(MatNormal.normalize(text), MatNormal.Normal(text, 0))

    def test_a_block_written_on_one_line_is_split_at_each_part(self):
        found = MatNormal.normalize("if x, y = 1; else z = 3; end\n")
        self.assertEqual(found.text.split("\n")[:6], ["if x,", "y = 1;", "else", "z = 3;", "end", ""])

    def test_a_loop_written_on_one_line_is_split(self):
        self.assertEqual(MatNormal.normalize("for i = 1:3 disp(i); end\n").text.split("\n")[:3], ["for i = 1:3", "disp(i);", "end"])

    def test_the_indentation_of_the_line_goes_with_each_piece(self):
        self.assertEqual(MatNormal.normalize("    a = 1; b = 2;\n").text, "    a = 1;\n    b = 2;\n")

    def test_the_end_inside_an_index_is_not_a_break(self):
        text = "x = v(end); y = v(end-1);\n"
        self.assertEqual(MatNormal.normalize(text).text, "x = v(end);\ny = v(end-1);\n")

    def test_a_text_that_is_already_normal_is_returned_as_it_is(self):
        self.assertEqual(MatNormal.normalize(IFS), MatNormal.Normal(IFS, 0))

    def test_the_real_sample_changes_only_white_space(self):
        with open(os.path.join(SAMPLES, "DotStereo.m"), encoding="utf-8", newline="") as handle:
            text = parse_MATLAB.clean_text(handle.read())
        found = MatNormal.normalize(text)
        self.assertEqual("".join(text.split()), "".join(found.text.split()))
        self.assertEqual(MatNormal.normalize(found.text).splits, 0)


class RowTests(unittest.TestCase):
    def test_a_function_is_input_and_end(self):
        self.assertEqual(pairs("function r = f(a)\n    r = a;\nend\n"), [("input", "function r = f(a)"), ("set", "r = a;"), ("end", "end")])

    def test_a_function_with_no_end_has_an_end_row_that_holds_nothing(self):
        self.assertEqual(pairs("function a\n  q = 1;\nfunction b\n  r = 2;\n"), [("input", "function a"), ("set", "q = 1;"), ("end", ""), ("input", "function b"), ("set", "r = 2;"), ("end", "")])

    def test_for_parfor_and_while_are_loops(self):
        for word in ("for i = 1:3", "parfor i = 1:3", "while i < 3"):
            self.assertEqual(pairs(word + "\n    a = 1;\nend\n"), [("loop", word), ("set", "a = 1;"), ("lend", "end")])

    def test_an_if_chain_is_one_branch_with_paths_and_a_bend(self):
        found = pairs(IFS)
        self.assertEqual([kind for kind, _ in found], ["branch", "path", "set", "path", "set", "path", "set", "bend"])
        self.assertEqual([text for kind, text in found if kind == "path"], ["", "elseif c", "else"])

    def test_a_switch_is_a_branch_with_a_path_for_each_case(self):
        found = pairs("switch x\n  case 1\n    a = 1;\n  case {2, 3}\n    a = 2;\n  otherwise\n    a = 3;\nend\n")
        self.assertEqual([kind for kind, _ in found], ["branch", "path", "set", "path", "set", "path", "set", "bend"])
        self.assertEqual([text for kind, text in found if kind == "path"], ["case 1", "case {2, 3}", "otherwise"])

    def test_a_try_is_a_branch_with_an_empty_path_and_the_catch_path(self):
        found = pairs("try\n  a = 1;\ncatch err\n  b = 2;\nend\n")
        self.assertEqual([text for kind, text in found if kind == "path"], ["", "catch err"])

    def test_a_class_is_inputs_inside_an_input(self):
        text = "classdef Foo < handle\n  properties\n    a = 1;\n  end\n  methods\n    function r = get(obj)\n      r = obj.a;\n    end\n  end\nend\n"
        self.assertEqual(kinds(text), ["input", "input", "set", "end", "input", "input", "set", "end", "end", "end"])
        self.assertEqual(round_trip(text).difference, [])

    def test_the_words_of_the_old_key_are_events_and_output(self):
        self.assertEqual(kinds("import java.util.*\nclear;\ntic\ntoc\nhold on;\nhold off;\n"), ["event"] * 6)
        self.assertEqual(kinds("fprintf('a');\ndisp(1);\ndisplay(x);\n"), ["output"] * 3)

    def test_a_call_of_a_function_this_file_declares_is_a_process(self):
        self.assertEqual(kinds("function g\nend\ng();\nh();\n"), ["input", "end", "process", "set"])

    def test_an_assignment_is_a_set_row_even_when_it_calls_a_declared_function(self):
        self.assertEqual(kinds(FUNCTION), ["input", "set", "end", "set"])

    def test_a_comment_after_code_is_the_comment_of_the_row(self):
        self.assertEqual(rows("a = 1; % note\n")[0], Row("set", "a = 1;", " note"))

    def test_a_comment_on_its_own_line_is_a_set_row_with_no_text(self):
        self.assertEqual(rows("% alone\na = 1;\n")[0], Row("set", "", " alone"))

    def test_a_comment_between_a_switch_and_its_first_case_is_a_comment_row(self):
        found = pairs("switch x\n % about\n  case 1\n    a = 1;\nend\n")
        self.assertEqual(found[1], ("set", ""))
        self.assertEqual(kinds("switch x\n % about\n  case 1\n    a = 1;\nend\n"), ["branch", "set", "path", "set", "bend"])

    def test_a_matrix_over_several_lines_is_a_box(self):
        found = rows("A = [1 2 3;\n     4 5 6];\n")
        self.assertEqual(found[0].text, FlowFile.BEGIN_VAR)
        self.assertEqual(found[-1].text, FlowFile.END_VAR)
        self.assertEqual(len(found), 4)

    def test_a_long_matrix_is_a_branch_with_a_row_for_each_line(self):
        text = "B = [\n   1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16;\n   17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32;\n   33, 34\n];\n"
        self.assertEqual(kinds(text), ["branch", "path", "set", "set", "set", "bend"])
        self.assertEqual(round_trip(text).difference, [])

    def test_a_line_continuation_makes_a_box_and_nothing_is_lost(self):
        text = "x = a + ...\n    b + ...\n    c;\n"
        self.assertEqual(kinds(text)[0], FlowFile.NOTE)
        self.assertEqual(round_trip(text).difference, [])

    def test_a_header_over_two_lines_keeps_both_lines(self):
        found = pairs("if a && ...\n   b\n  z = 1;\nend\n")
        self.assertEqual(found[:3], [("branch", "if a && ..."), ("generic", "b"), ("path", "")])

    def test_a_block_comment_is_generic_rows_in_a_box(self):
        found = rows("%{\nnote\n%}\na = 1;\n")
        self.assertEqual([row.kind for row in found], [FlowFile.NOTE, "generic", "generic", "generic", FlowFile.NOTE, "set"])

    def test_a_comment_that_says_end_or_else_is_not_code(self):
        text = "function a(x)\n    % end else\n    if x\n        b = 1;\n    end\nend\n"
        self.assertEqual(kinds(text), ["input", "set", "branch", "path", "set", "bend", "end"])

    def test_every_line_of_a_function_lands_in_a_row(self):
        self.assertEqual(len([r for r in rows(FUNCTION) if r.kind != FlowFile.NOTE]), 4)

    def test_a_statement_after_the_dots_comment_stays_in_its_box(self):
        self.assertEqual(round_trip("fprintf('a'); ... text\nz = 1;\n").difference, [])


class ExportTests(unittest.TestCase):
    def test_the_export_of_a_function_has_its_end_and_indentation(self):
        self.assertEqual(FlowToMat.export(rows("function f\nq = 1;\nend\n")), "function f\n    q = 1;\nend\n")

    def test_a_comment_row_is_written_back_as_a_comment_line(self):
        self.assertEqual(FlowToMat.export([Row("set", "", " alone")]), "% alone\n")

    def test_an_end_row_that_holds_nothing_writes_nothing(self):
        self.assertEqual(FlowToMat.export(rows("function f\nq = 1;\n")), "function f\n    q = 1;\n")

    def test_an_inline_box_writes_each_row_as_it_was(self):
        text = "a = 1;\nb = 2;\nfoo(3);\n"
        combined = Combine.collapse(rows(text), Combine.DEFAULT).rows
        self.assertIn(FlowFile.BEGIN_INLINE, [r.text for r in combined])
        self.assertEqual(FlowToMat.export(combined), text)

    def test_a_path_outside_a_branch_is_refused(self):
        with self.assertRaises(FlowFile.FlowError):
            FlowToMat.export([Row("path", "", None)])

    def test_a_block_that_is_never_closed_is_refused(self):
        with self.assertRaises(FlowFile.FlowError):
            FlowToMat.export([Row("input", "function f", None)])


class RoundTripTests(unittest.TestCase):
    def test_a_function_is_perfect(self):
        self.assertEqual(round_trip(FUNCTION).difference, [])
        self.assertEqual(round_trip(FUNCTION).problem, "")

    def test_blank_lines_and_indentation_are_not_compared(self):
        self.assertEqual(RoundTrip.difference("a = 1;\n\n\n  b = 2;\n", "a = 1;\nb = 2;\n"), [])

    def test_spaces_in_front_of_a_comment_are_not_compared(self):
        self.assertEqual(RoundTrip.difference("a = 1; % x\n", "a = 1;  % x\n"), [])
        self.assertEqual(RoundTrip.difference("a = 1;% x\n", "a = 1;  % x\n"), [])

    def test_an_export_that_differs_is_found(self):
        self.assertTrue(RoundTrip.difference("a = 1;\n", "a = 2;\n"))

    def test_a_tree_that_differs_is_found_though_the_lines_are_equal(self):
        self.assertIn("differs", RoundTrip.tree_problem("a = 1;\nb = 2;\n", "a = 1;\nb = [2];\n"))

    def test_an_export_the_library_cannot_read_is_a_problem(self):
        self.assertIn("cannot read the export", RoundTrip.tree_problem("a = 1;\n", "if\n"))

    def test_every_sample_file_is_a_perfect_round_trip(self):
        found = [p for p in glob.glob(os.path.join(SAMPLES, "*.m"))]
        self.assertTrue(found)
        for path in found:
            with open(path, encoding="utf-8", newline="") as handle:
                _, text = Stamp.Stamp.split(parse_MATLAB.clean_text(handle.read()))
            check = round_trip(text)
            self.assertEqual((check.difference, check.problem), ([], ""), path)

    def test_the_forms_that_are_hard_to_draw_are_perfect(self):
        cases = [IFS, "switch x\n case 1\n  a=1;\n otherwise\n  b=2;\nend\n", "try\n a=1;\ncatch\n b=2;\nend\n",
                 "if x, y=1; else z=3; end\n", "function a\n q=1;\n% c\nfunction b\n r=2;\n", "x = 'h\u00e9llo'; % \u00f1\n",
                 "classdef A\n events\n  Done\n end\n enumeration\n  B (1)\n end\nend\n", "if x\nend\nfor i=1:3\nend\n",
                 "y = x'; z = y'; % t\n", "fprintf('%d %s\\n', 1, 'a'); % c\n"]
        for text in cases:
            check = round_trip(text)
            self.assertEqual((check.difference, check.problem), ([], ""), text)

    def test_a_row_text_that_holds_the_end_mark_cannot_be_written_and_stops_loudly(self):
        with self.assertRaises(FlowFile.FlowError):
            round_trip("a = ');' + '//';\n".replace("');' + '//'", "'x);//y'"))


class RunTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.path = os.path.join(self.folder, "case.m")
        with open(self.path, "w", encoding="utf-8", newline="") as handle:
            handle.write(FUNCTION)

    def parse(self, args=None):
        out = io.StringIO()
        with redirect_stdout(out):
            code = parse_MATLAB.main(["parse_MATLAB.py"] + (args or [self.path]))
        return code, out.getvalue()

    def test_a_clean_run_ends_on_the_parsed_line_and_writes_the_flow_file(self):
        code, out = self.parse()
        self.assertEqual(code, 0)
        self.assertTrue(out.splitlines()[-1].startswith("PARSED: "))
        self.assertTrue(os.path.isfile(self.path + ".vfc"))

    def test_the_source_is_never_changed(self):
        self.parse()
        with open(self.path, encoding="utf-8", newline="") as handle:
            self.assertEqual(handle.read(), FUNCTION)

    def test_the_footer_names_the_matlab_key(self):
        self.parse()
        with open(self.path + ".vfc", encoding="utf-8") as handle:
            self.assertTrue([line for line in handle.read().splitlines() if "MATLAB.key" in line])

    def test_a_text_the_library_cannot_read_fails_in_the_parse_step_and_says_where(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("a = 1;\nif\n")
        code, out = self.parse()
        self.assertEqual(code, 1)
        last = out.splitlines()[-1]
        self.assertTrue(last.startswith("FAILED (normalize): ") or last.startswith("FAILED (parse): "), last)
        self.assertIn("line ", last)
        self.assertFalse(os.path.exists(self.path + ".vfc"))

    def test_a_difference_is_a_failure_of_the_check_and_leaves_the_export(self):
        with mock.patch.object(RoundTrip.FlowToMat, "export", return_value="q = 9;\n"):
            code, out = self.parse()
        self.assertEqual(code, 1)
        self.assertTrue(os.path.isfile(self.path + parse_MATLAB.LEFTOVER))
        self.assertTrue(out.splitlines()[-1].startswith("FAILED (check): "))

    def test_the_leftover_is_removed_when_the_next_run_starts(self):
        with open(self.path + parse_MATLAB.LEFTOVER, "w") as handle:
            handle.write("old")
        self.parse()
        self.assertFalse(os.path.exists(self.path + parse_MATLAB.LEFTOVER))

    def test_a_missing_file_fails_in_the_read_step(self):
        code, out = self.parse([os.path.join(self.folder, "nothing.m")])
        self.assertEqual(code, 1)
        self.assertTrue(out.splitlines()[-1].startswith("FAILED (read): "))

    def test_progress_goes_up_in_steps_of_five_and_never_back(self):
        _, out = self.parse()
        steps = [int(line.split()[1].rstrip("%")) for line in out.splitlines() if line.startswith("PROGRESS ")]
        self.assertEqual(steps, sorted(set(steps)))
        self.assertEqual((steps[0], steps[-1]), (0, 100))
        self.assertTrue(all(step % 5 == 0 for step in steps))

    def test_an_empty_file_is_parsed_with_no_rows(self):
        with open(self.path, "w") as handle:
            handle.write("")
        code, out = self.parse()
        self.assertEqual(code, 0)
        self.assertIn("PARSED: 0 rows", out)

    def test_the_real_sample_is_perfect_from_the_command_line(self):
        sample = os.path.join(self.folder, "DotStereo.m")
        shutil.copy(os.path.join(SAMPLES, "DotStereo.m"), sample)
        code, out = self.parse([sample])
        self.assertEqual(code, 0, out)
        self.assertIn("PERFECT", out.splitlines()[-1])


class SourceChecksTests(unittest.TestCase):
    def sources(self):
        for path in sorted(glob.glob(os.path.join(APP, "*.py"))):
            with open(path, encoding="utf-8") as handle:
                yield os.path.basename(path), handle.read()

    def test_no_module_writes_code_from_code_or_names_a_python_parser(self):
        for name, text in self.sources():
            self.assertNotIn("parse_Python", text, name)
            self.assertIsNone(re.search(r"open\([^)]*\.py[\"']\s*,\s*[\"']w", text), name)

    def test_nothing_of_the_old_perl_parser_is_in_the_program(self):
        for name, text in self.sources():
            self.assertIsNone(re.search(r"\bperl\b|MatlabParser\.pl", text.lower()), name)

    def test_no_process_is_started_by_the_parse(self):
        for name, text in self.sources():
            if name not in ("Install.py", "InstallPanel.py", "OpenFile.py", "ProjectEnv.py"):
                self.assertIsNone(re.search(r"subprocess|os\.system|os\.popen", text), name)

    def test_the_library_is_imported_in_one_place_and_only_after_the_needs_check(self):
        for name, text in self.sources():
            for number, line in enumerate(text.split("\n"), 1):
                if re.match(r"\s*(import|from) tree_sitter", line):
                    self.assertEqual((name, line.startswith(" ")), ("MatTree.py", True), "%s line %d" % (name, number))

    def test_the_library_only_reads_the_text_it_is_given(self):
        for name, text in self.sources():
            self.assertNotIn("parse_file", text, name)
            self.assertNotIn("Query(", text, name)

    def test_no_function_is_defined_inside_a_function(self):
        for name, text in self.sources():
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for inner in ast.walk(node):
                        if inner is not node and isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                            self.fail("%s: %s holds a function inside it" % (name, node.name))

    def test_the_flow_file_key_is_matlab(self):
        self.assertEqual(FlowFile.KEY, "MATLAB.key")


class NeedsTests(unittest.TestCase):
    def declare(self, entries):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "dependencies.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"dependencies": entries}, handle)
        return Needs.Declaration(path)

    def test_the_project_declares_the_library_and_nothing_else_to_install(self):
        needs = Needs.Declaration().required()
        self.assertEqual([need.package for need in needs], ["tree-sitter==0.27.0", "tree-sitter-matlab==1.3.4"])
        self.assertEqual(sorted(module for need in needs for module in need.modules), ["tree_sitter", "tree_sitter_matlab"])

    def test_only_required_runtime_entries_with_imports_count(self):
        declaration = self.declare(
            [
                {"name": "a", "type": "runtime", "kind": "required", "path": "pip package aa", "imports": ["aa"]},
                {"name": "b", "type": "runtime", "kind": "optional", "path": "pip package bb", "imports": ["bb"]},
                {"name": "c", "type": "folder", "kind": "required", "path": "app"},
                {"name": "d", "type": "runtime", "kind": "required", "path": "python"},
            ]
        )
        self.assertEqual([need.name for need in declaration.required()], ["a"])

    def test_missing_lists_a_module_that_cannot_be_found_and_not_one_that_can(self):
        declaration = self.declare(
            [
                {"name": "here", "type": "runtime", "kind": "required", "path": "pip package json", "imports": ["json"]},
                {"name": "gone", "type": "runtime", "kind": "required", "path": "pip package nothing_here_xyz", "imports": ["nothing_here_xyz"]},
            ]
        )
        self.assertEqual([need.name for need in declaration.missing()], ["gone"])

    def test_a_missing_declaration_file_stops_loudly(self):
        with self.assertRaises(FileNotFoundError):
            Needs.Declaration(os.path.join(tempfile.gettempdir(), "no_such_dir_xyz", "d.json")).required()

    def test_the_install_command_is_one_pip_call_and_none_without_a_package(self):
        command = Needs.install_command(Needs.Need("n", "black", ("black",), ""))
        self.assertEqual(command, [sys.executable, "-m", "pip", "install", "black"])
        self.assertIsNone(Needs.install_command(Needs.Need("n", "", ("x",), "")))


BLACK_NEED = Needs.Need("Black", "black", ("black",), "the parser needs Black")


class FakeDeclaration:
    """missing() answers from a list that the test empties when the install 'worked'."""

    def __init__(self, missing):
        self.left = list(missing)

    def missing(self):
        return list(self.left)


class OldPythonTests(unittest.TestCase):
    """The library asks for Python 3.11 and a 3.10 run must say so plainly, and offer no install that pip would refuse."""

    OLD = Needs.Need("tree-sitter", "tree-sitter==0.27.0", ("tree_sitter",), "", "3.11")

    def test_a_python_older_than_asked_gives_a_sentence_naming_both(self):
        text = Needs.too_old(self.OLD, (3, 10))
        self.assertIn("needs Python 3.11 or newer", text)
        self.assertIn("this is Python 3.10", text)

    def test_the_same_or_a_newer_python_and_an_entry_with_no_minimum_give_nothing(self):
        self.assertIsNone(Needs.too_old(self.OLD, (3, 11)))
        self.assertIsNone(Needs.too_old(self.OLD, (3, 13)))
        self.assertIsNone(Needs.too_old(BLACK_NEED, (3, 6)))

    def test_ensure_stops_without_asking_or_installing_when_python_is_too_old(self):
        asker = ScriptedAsker([])
        with mock.patch.object(Needs.sys, "version_info", (3, 10, 11, "final", 0)):
            with mock.patch("Install.subprocess.run") as run:
                result, out = printed(Install.ensure, FakeDeclaration([self.OLD]), asker)
        self.assertFalse(result)
        self.assertIn("STOPPED: tree-sitter needs Python 3.11 or newer", out)
        run.assert_not_called()
        self.assertEqual(asker.asked, [])

    def test_the_declaration_asks_for_python_3_11_for_the_library(self):
        found = [need for need in Needs.Declaration().required() if need.name == "tree-sitter"]
        self.assertEqual(found[0].python, "3.11")


class EnvDeclaration:
    """Stands in for the declaration: what is missing, and the needs that ask for a Python."""

    def __init__(self, missing, python="3.11"):
        self.left = list(missing)
        self.python = python

    def missing(self):
        return list(self.left)

    def required(self):
        return [Needs.Need("tree-sitter", "tree-sitter==0.27.0", ("tree_sitter",), "", self.python)]


class ProjectEnvTests(unittest.TestCase):
    """The project's own environment (folder env, built from requirements.txt)."""

    def test_the_oldest_python_asked_is_read_from_the_needs(self):
        self.assertEqual(ProjectEnv.wanted(EnvDeclaration([], "3.11")), (3, 11))
        self.assertEqual(ProjectEnv.wanted(EnvDeclaration([], "")), (0, 0))

    def test_requirements_pin_the_reader_and_its_grammar(self):
        with open(ProjectEnv.REQUIREMENTS, "r", encoding="utf-8") as handle:
            lines = handle.read().split()
        self.assertEqual(lines, ["tree-sitter==0.27.0", "tree-sitter-matlab==1.3.4"])

    def test_the_environment_and_its_requirements_live_in_the_app_tree_not_the_root(self):
        """0.0.17: env was at the root, easy to damage; it is in app_tree/env now. 0.0.19 (regression): requirements.txt is BESIDE env, not inside it, because Zygote never carries the contents of app_tree/env in a pull, so a file inside it never arrived."""
        expected = os.path.join(ProjectEnv.Needs.ROOT, "app_tree", "env")
        self.assertEqual(os.path.normpath(ProjectEnv.ENV_DIR), os.path.normpath(expected))
        self.assertEqual(os.path.normpath(ProjectEnv.REQUIREMENTS), os.path.normpath(os.path.join(ProjectEnv.Needs.ROOT, "app_tree", "requirements.txt")))
        self.assertTrue(os.path.isfile(ProjectEnv.REQUIREMENTS))
        self.assertFalse(os.path.normpath(ProjectEnv.REQUIREMENTS).startswith(os.path.normpath(expected) + os.sep))
        self.assertFalse(os.path.exists(os.path.join(expected, "requirements.txt")))

    def test_the_build_steps_make_and_fill_the_environment_in_the_app_tree(self):
        steps = ProjectEnv.commands(["py"])
        self.assertEqual(steps[0][-1], ProjectEnv.ENV_DIR)
        self.assertEqual(steps[1][-1], ProjectEnv.REQUIREMENTS)
        self.assertIn("app_tree", steps[0][-1])

    def test_no_environment_folder_means_no_interpreter_and_not_inside(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(ProjectEnv.interpreter(os.path.join(folder, "env")))
            self.assertFalse(ProjectEnv.inside(os.path.join(folder, "env")))

    def test_the_running_python_makes_the_environment_when_it_is_new_enough(self):
        self.assertEqual(ProjectEnv.base_command((3, 11), (3, 12)), [sys.executable])

    def test_a_python_found_by_name_or_the_windows_launcher_when_the_running_one_is_old(self):
        with mock.patch("ProjectEnv.shutil.which", side_effect=lambda name: "/x/python3.12" if name == "python3.12" else None):
            self.assertEqual(ProjectEnv.base_command((3, 11), (3, 10)), ["/x/python3.12"])
        with mock.patch("ProjectEnv.shutil.which", side_effect=lambda name: "C:/py.exe" if name == "py" else None):
            self.assertEqual(ProjectEnv.base_command((3, 11), (3, 10)), ["py", "-3.11"])
        with mock.patch("ProjectEnv.shutil.which", return_value=None):
            self.assertIsNone(ProjectEnv.base_command((3, 11), (3, 10)))

    def test_nothing_missing_and_no_environment_goes_on_as_it_is_without_asking(self):
        asker = ScriptedAsker([])
        with mock.patch("ProjectEnv.interpreter", return_value=None), mock.patch("ProjectEnv.inside", return_value=False):
            self.assertIsNone(ProjectEnv.route(["a.m"], EnvDeclaration([]), asker))
        self.assertEqual(asker.asked, [])

    def test_no_to_the_question_builds_nothing_and_goes_on_as_it_is(self):
        asker = ScriptedAsker([False])
        with mock.patch("ProjectEnv.interpreter", return_value=None), mock.patch("ProjectEnv.inside", return_value=False):
            with mock.patch("ProjectEnv.subprocess.run") as run:
                result, _ = printed(ProjectEnv.route, ["a.m"], EnvDeclaration(["x"]), asker)
        self.assertIsNone(result)
        run.assert_not_called()
        self.assertEqual(len(asker.asked), 1)

    def test_yes_builds_with_two_processes_then_runs_the_program_once_inside(self):
        asker = ScriptedAsker([True])
        done = mock.Mock(returncode=0)
        with mock.patch("ProjectEnv.interpreter", side_effect=[None, "/e/python"]), mock.patch("ProjectEnv.inside", return_value=False):
            with mock.patch("ProjectEnv.subprocess.run", return_value=done) as run:
                result, _ = printed(ProjectEnv.route, ["a.m"], EnvDeclaration(["x"]), asker)
        self.assertEqual(result, 0)
        self.assertEqual(run.call_count, 3)
        self.assertEqual(run.call_args_list[0][0][0][-3:-1], ["-m", "venv"])
        self.assertEqual(run.call_args_list[1][0][0][1:4], ["-m", "pip", "install"])
        self.assertEqual(run.call_args_list[2][0][0], ["/e/python", ProjectEnv.SCRIPT, "a.m"])

    def test_an_existing_environment_gets_the_run_and_its_exit_code_comes_back(self):
        with mock.patch("ProjectEnv.interpreter", return_value="/e/python"), mock.patch("ProjectEnv.inside", return_value=False):
            with mock.patch("ProjectEnv.subprocess.run", return_value=mock.Mock(returncode=7)) as run:
                result = ProjectEnv.route(["a.m"], EnvDeclaration([]), ScriptedAsker([]))
        self.assertEqual(result, 7)
        self.assertEqual(run.call_count, 1)

    def test_a_run_already_inside_the_environment_is_never_handed_on_again(self):
        with mock.patch("ProjectEnv.inside", return_value=True), mock.patch("ProjectEnv.subprocess.run") as run:
            self.assertIsNone(ProjectEnv.route(["a.m"], EnvDeclaration(["x"]), ScriptedAsker([])))
        run.assert_not_called()

    def test_a_failed_step_stops_the_build_loudly(self):
        asker = ScriptedAsker([True])
        with mock.patch("ProjectEnv.interpreter", return_value=None), mock.patch("ProjectEnv.inside", return_value=False):
            with mock.patch("ProjectEnv.subprocess.run", return_value=mock.Mock(returncode=1)):
                result, out = printed(ProjectEnv.route, ["a.m"], EnvDeclaration(["x"]), asker)
        self.assertEqual(result, 1)
        self.assertIn("FAILED (environment)", out)


class FakeScreen:
    """Stands in for EnvPanel.Screen: answers with an outcome (None = no window can open)."""

    def __init__(self, outcome):
        self.outcome = outcome
        self.calls = []

    def ask_and_build(self, base, steps):
        self.calls.append((base, steps))
        return self.outcome


class EnvScreenRouteTests(unittest.TestCase):
    """route() with a screen: the button decides, and the console is asked only when no window can open."""

    def run_route(self, outcome, answers):
        asker = ScriptedAsker(answers)
        screen = FakeScreen(outcome)
        done = mock.Mock(returncode=0)
        with mock.patch("ProjectEnv.interpreter", side_effect=[None, "/e/python"]), mock.patch("ProjectEnv.inside", return_value=False):
            with mock.patch("ProjectEnv.subprocess.run", return_value=done) as run:
                result, out = printed(ProjectEnv.route, ["a.m"], EnvDeclaration(["x"]), asker, screen)
        return result, run, asker, screen, out

    def test_built_by_the_button_runs_the_child_and_asks_nothing_in_the_console(self):
        result, run, asker, screen, _ = self.run_route("built", [])
        self.assertEqual(result, 0)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(asker.asked, [])
        self.assertEqual(len(screen.calls), 1)

    def test_a_closed_window_is_a_no_and_starts_nothing(self):
        result, run, asker, _, _ = self.run_route("declined", [])
        self.assertIsNone(result)
        run.assert_not_called()
        self.assertEqual(asker.asked, [])

    def test_a_failed_step_in_the_window_ends_the_run_with_1(self):
        result, run, _, _, _ = self.run_route("failed", [])
        self.assertEqual(result, 1)
        run.assert_not_called()

    def test_no_window_means_the_console_question(self):
        result, run, asker, _, _ = self.run_route(None, [True])
        self.assertEqual(result, 0)
        self.assertEqual(len(asker.asked), 1)
        self.assertEqual(run.call_count, 3)


class FakeWindow:
    def __init__(self):
        self.destroyed = False
        self.updates = 0

    def update(self):
        self.updates += 1

    def destroy(self):
        self.destroyed = True


class FakeButton:
    def __init__(self):
        self.state = "normal"

    def configure(self, state):
        self.state = state


class FakeLog:
    def __init__(self):
        self.lines = []

    def configure(self, state):
        pass

    def insert(self, where, text):
        self.lines.append(text)

    def see(self, where):
        pass


class EnvFakePip:
    """Stands in for InstallPanel.Pip: gives the next exit code from a list and says one line."""

    codes = []
    started = []

    def __init__(self, command, on_line):
        EnvFakePip.started.append(command)
        self.on_line = on_line

    def run(self):
        self.on_line("a pip line")
        return EnvFakePip.codes.pop(0)

    def stop(self):
        pass


class FakeInstaller:
    """Stands in for subprocess.run in the install flow: nothing is downloaded and nothing is installed.
    venv step: makes the environment folder with a stub Python. pip step: reads the requirements file and only checks that every line is a well formed pinned name (the stand-in for 'the address is good'), then writes a stub file into the folder (the stand-in for 'installed'). Any other command is the program started again inside the environment: recorded, exit 0."""

    PIN = re.compile(r"^[A-Za-z0-9_.-]+==[0-9][0-9A-Za-z.]*$")

    def __init__(self):
        self.calls = []
        self.checked = []

    def __call__(self, command, *args, **kwargs):
        self.calls.append(list(command))
        if command[-2:-1] == ["venv"]:
            target = command[-1]
            stub = ProjectEnv.python_path(target)
            os.makedirs(os.path.dirname(stub), exist_ok=True)
            with open(stub, "w", encoding="utf-8") as handle:
                handle.write("stub python\n")
        elif command[1:4] == ["-m", "pip", "install"]:
            with open(command[-1], "r", encoding="utf-8") as handle:
                self.checked = handle.read().split()
            for line in self.checked:
                if not self.PIN.match(line):
                    return mock.Mock(returncode=1)
            with open(os.path.join(ProjectEnv.ENV_DIR, "INSTALLED_STUB.txt"), "w", encoding="utf-8") as handle:
                handle.write("\n".join(self.checked) + "\n")
        return mock.Mock(returncode=0)


class FakeDialog:
    """Stands in for the Tk window (EnvPanel.Screen): says it was shown, and the user presses Yes or No. On Yes it runs the real steps one after the other (ProjectEnv.build)."""

    def __init__(self, presses_yes):
        self.presses_yes = presses_yes
        self.shown = 0

    def ask_and_build(self, base, steps):
        self.shown += 1
        if not self.presses_yes:
            return "declined"
        return "built" if ProjectEnv.build(steps) else "failed"


class EnvInstallInTheAppTreeTests(unittest.TestCase):
    """0.0.17 (Luis): the whole first-run install, fast: a stand-in window, a stand-in download check and install, a temporary project. It passes when the stub lands in app_tree/env."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.env = os.path.join(self.root, "app_tree", "env")
        os.makedirs(self.env)
        self.requirements_path = os.path.join(self.root, "app_tree", "requirements.txt")
        with open(ProjectEnv.REQUIREMENTS, "r", encoding="utf-8") as handle:
            self.requirements = handle.read()
        with open(self.requirements_path, "w", encoding="utf-8") as handle:
            handle.write(self.requirements)
        self.patches = [
            mock.patch("ProjectEnv.ENV_DIR", self.env),
            mock.patch("ProjectEnv.REQUIREMENTS", self.requirements_path),
            mock.patch("ProjectEnv.inside", return_value=False),
        ]
        for patch in self.patches:
            patch.start()
        self.addCleanup(lambda: [patch.stop() for patch in self.patches])
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_yes_in_the_window_installs_into_the_app_tree_env_and_runs_inside_it(self):
        installer = FakeInstaller()
        dialog = FakeDialog(True)
        with mock.patch("ProjectEnv.subprocess.run", installer):
            result, _ = printed(ProjectEnv.route, ["a.m"], EnvDeclaration(["x"]), ScriptedAsker([]), dialog)
        self.assertEqual(result, 0)
        self.assertEqual(dialog.shown, 1)
        self.assertEqual(installer.checked, ["tree-sitter==0.27.0", "tree-sitter-matlab==1.3.4"])
        self.assertTrue(os.path.isfile(os.path.join(self.env, "INSTALLED_STUB.txt")))
        self.assertEqual(os.listdir(self.root), ["app_tree"])  #   nothing at the root of the project
        started = installer.calls[-1]
        self.assertEqual(started[0], ProjectEnv.python_path(self.env))  #   the program is started again with the environment's Python
        self.assertEqual(started[1:], [ProjectEnv.SCRIPT, "a.m"])

    def test_no_in_the_window_leaves_the_app_tree_env_as_it_was(self):
        installer = FakeInstaller()
        with mock.patch("ProjectEnv.subprocess.run", installer):
            result, _ = printed(ProjectEnv.route, ["a.m"], EnvDeclaration(["x"]), ScriptedAsker([]), FakeDialog(False))
        self.assertIsNone(result)
        self.assertEqual(installer.calls, [])
        self.assertEqual(os.listdir(self.env), [])

    def test_a_badly_written_requirement_fails_the_install_loudly(self):
        with open(self.requirements_path, "w", encoding="utf-8") as handle:
            handle.write("tree_sitter\n")
        installer = FakeInstaller()
        with mock.patch("ProjectEnv.subprocess.run", installer):
            result, out = printed(ProjectEnv.route, ["a.m"], EnvDeclaration(["x"]), ScriptedAsker([]), FakeDialog(True))
        self.assertEqual(result, 1)
        self.assertIn("FAILED (environment)", out)
        self.assertFalse(os.path.exists(os.path.join(self.env, "INSTALLED_STUB.txt")))

    def test_a_missing_requirements_file_stops_loudly_before_anything_is_built(self):
        """0.0.19 (Luis's failure: venv made, then pip found no file). Now nothing starts without the file."""
        os.remove(self.requirements_path)
        installer = FakeInstaller()
        dialog = FakeDialog(True)
        with mock.patch("ProjectEnv.subprocess.run", installer):
            result, out = printed(ProjectEnv.route, ["a.m"], EnvDeclaration(["x"]), ScriptedAsker([]), dialog)
        self.assertEqual(result, 1)
        self.assertIn("FAILED (environment): the requirements file is missing", out)
        self.assertIn(self.requirements_path, out)
        self.assertEqual(installer.calls, [])
        self.assertEqual(dialog.shown, 0)
        self.assertEqual(os.listdir(self.env), [])

    def test_an_old_environment_at_the_root_is_not_used(self):
        old = os.path.join(self.root, "env")
        stub = ProjectEnv.python_path(old)
        os.makedirs(os.path.dirname(stub))
        with open(stub, "w", encoding="utf-8") as handle:
            handle.write("stub python\n")
        installer = FakeInstaller()
        dialog = FakeDialog(True)
        with mock.patch("ProjectEnv.subprocess.run", installer):
            printed(ProjectEnv.route, ["a.m"], EnvDeclaration(["x"]), ScriptedAsker([]), dialog)
        self.assertEqual(dialog.shown, 1)  #   asked to build: the root env did not count
        self.assertTrue(os.path.isfile(os.path.join(self.env, "INSTALLED_STUB.txt")))

    def test_no_window_means_the_console_is_asked_and_the_install_goes_the_same_way(self):
        installer = FakeInstaller()
        asker = ScriptedAsker([True])
        with mock.patch("ProjectEnv.subprocess.run", installer):
            result, _ = printed(ProjectEnv.route, ["a.m"], EnvDeclaration(["x"]), asker, FakeScreen(None))
        self.assertEqual(result, 0)
        self.assertEqual(len(asker.asked), 1)
        self.assertTrue(os.path.isfile(os.path.join(self.env, "INSTALLED_STUB.txt")))


class FakeText:
    def __init__(self, text):
        self.text = text

    def get(self, start, end):
        return self.text


class FakeClipboardWindow:
    def __init__(self):
        self.clipboard = None

    def clipboard_clear(self):
        self.clipboard = ""

    def clipboard_append(self, text):
        self.clipboard += text


class EnvPanelCopyTests(unittest.TestCase):
    """0.0.19 (Luis): the build-environment box has a Copy button; the text of the box goes to the clipboard."""

    def test_copy_puts_the_whole_text_of_the_box_on_the_clipboard(self):
        panel = EnvPanel.Panel(["py"], [])
        panel.window = FakeClipboardWindow()
        panel.log = FakeText("> step one\nERROR: it failed\n")
        panel.copy()
        self.assertEqual(panel.window.clipboard, "> step one\nERROR: it failed\n")

    def test_the_window_has_a_copy_button_next_to_build(self):
        import inspect
        source = inspect.getsource(EnvPanel.Panel.build)
        self.assertIn('text="Copy"', source)
        self.assertIn("command=self.copy", source)


class EnvPanelTests(unittest.TestCase):
    """The window's own logic, with no display: a fake window, button and log."""

    def panel(self, codes):
        EnvFakePip.codes = list(codes)
        EnvFakePip.started = []
        panel = EnvPanel.Panel(["py"], [["py", "-m", "venv", "env"], ["env/python", "-m", "pip", "install", "-r", "r.txt"]])
        panel.window, panel.button, panel.log = FakeWindow(), FakeButton(), FakeLog()
        return panel

    def press(self, panel):
        with mock.patch("EnvPanel.InstallPanel.Pip", EnvFakePip):
            printed(panel.pressed)

    def test_both_steps_working_gives_built_and_closes_the_window(self):
        panel = self.panel([0, 0])
        self.press(panel)
        self.assertEqual(panel.outcome, "built")
        self.assertTrue(panel.window.destroyed)
        self.assertEqual(len(EnvFakePip.started), 2)

    def test_a_failed_first_step_stops_there_and_keeps_the_window_open(self):
        panel = self.panel([1])
        self.press(panel)
        self.assertEqual(panel.outcome, "failed")
        self.assertFalse(panel.window.destroyed)
        self.assertEqual(len(EnvFakePip.started), 1)
        self.assertTrue(any("FAILED (environment)" in line for line in panel.log.lines))

    def test_closing_before_the_button_is_declined(self):
        panel = self.panel([])
        panel.close()
        self.assertEqual(panel.outcome, "declined")
        self.assertTrue(panel.window.destroyed)

    def test_the_button_does_nothing_twice(self):
        panel = self.panel([0, 0])
        panel.running = True
        self.press(panel)
        self.assertEqual(EnvFakePip.started, [])


class ScriptedAsker:
    """Stands in for the console: answers the questions it is given from a list, and remembers them."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.asked = []

    def ask(self, question):
        self.asked.append(question)
        return self.answers.pop(0)


def printed(function, *args):
    out = io.StringIO()
    with redirect_stdout(out):
        result = function(*args)
    return result, out.getvalue()


class AskerTests(unittest.TestCase):
    def ask(self, typed):
        with mock.patch("builtins.input", side_effect=typed):
            return printed(Console.Asker.ask, "Go on?")

    def test_yes_and_y_say_yes_in_any_case(self):
        for word in ("yes", "Y", " YES "):
            self.assertTrue(self.ask([word])[0], word)

    def test_no_and_anything_else_say_no_and_a_strange_word_is_said(self):
        self.assertFalse(self.ask(["no"])[0])
        result, out = self.ask(["maybe"])
        self.assertFalse(result)
        self.assertIn("not understood", out)

    def test_a_console_with_no_input_says_no_and_says_so(self):
        result, out = self.ask(EOFError())
        self.assertFalse(result)
        self.assertIn("no input", out)

    def test_a_console_with_no_stdin_object_says_no_and_does_not_fail(self):
        result, out = self.ask(RuntimeError("lost sys.stdin"))
        self.assertFalse(result)
        self.assertIn("no input", out)
        with mock.patch("builtins.input", side_effect=RuntimeError("lost sys.stdin")):
            printed(Console.wait_for_enter)

    def test_the_question_is_printed_as_it_is_with_nothing_added(self):
        _, out = self.ask(["yes"])
        self.assertEqual(out, "Go on?\n")

    def test_there_is_no_zygote_marker_or_buttons_note_anywhere(self):
        for path in sorted(glob.glob(os.path.join(APP, "*.py"))):
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            self.assertNotIn("console_questions", text, path)
            self.assertNotIn("buttons are off", text, path)
        with open(os.path.join(ROOT, "app_tree", "dependencies.json"), encoding="utf-8") as handle:
            self.assertNotIn("console_questions", handle.read())

    def test_wait_for_enter_holds_for_one_input_and_goes_on_without_input(self):
        with mock.patch("builtins.input", return_value="") as reader:
            printed(Console.wait_for_enter)
            reader.assert_called_once()
        with mock.patch("builtins.input", side_effect=EOFError()):
            printed(Console.wait_for_enter)


class InstallTests(unittest.TestCase):
    def test_nothing_missing_asks_and_starts_nothing(self):
        asker = ScriptedAsker([])
        with mock.patch.object(Install.subprocess, "run") as run:
            result, _ = printed(Install.ensure, FakeDeclaration([]), asker)
        self.assertTrue(result)
        run.assert_not_called()
        self.assertEqual(asker.asked, [])

    def test_no_stops_prints_the_pip_line_and_starts_nothing(self):
        asker = ScriptedAsker([False])
        with mock.patch.object(Install.subprocess, "run") as run:
            result, out = printed(Install.ensure, FakeDeclaration([BLACK_NEED]), asker)
        self.assertFalse(result)
        run.assert_not_called()
        self.assertIn("pip install black", out)
        self.assertIn("pip install black", asker.asked[0])

    def test_yes_runs_one_pip_process_into_this_python_and_goes_on(self):
        declaration = FakeDeclaration([BLACK_NEED])
        asker = ScriptedAsker([True])

        def worked(command):
            declaration.left = []
            return mock.Mock(returncode=0)

        with mock.patch.object(Install.subprocess, "run", side_effect=worked) as run:
            result, _ = printed(Install.ensure, declaration, asker)
        self.assertTrue(result)
        run.assert_called_once_with([sys.executable, "-m", "pip", "install", "black"])

    def test_a_failed_install_says_so_and_stops(self):
        with mock.patch.object(Install.subprocess, "run", return_value=mock.Mock(returncode=3)):
            result, out = printed(Install.ensure, FakeDeclaration([BLACK_NEED]), ScriptedAsker([True]))
        self.assertFalse(result)
        self.assertIn("FAILED", out)
        self.assertIn("3", out)

    def test_an_install_that_did_not_bring_the_module_stops(self):
        with mock.patch.object(Install.subprocess, "run", return_value=mock.Mock(returncode=0)):
            result, out = printed(Install.ensure, FakeDeclaration([BLACK_NEED]), ScriptedAsker([True]))
        self.assertFalse(result)
        self.assertIn("still not found", out)

    def test_one_process_for_each_confirmed_package_and_none_for_a_no(self):
        other = Needs.Need("Other", "other", ("other",), "")
        declaration = FakeDeclaration([BLACK_NEED, other])
        asker = ScriptedAsker([True, False])

        def worked(command):
            declaration.left = [n for n in declaration.left if n.package != command[-1]]
            return mock.Mock(returncode=0)

        with mock.patch.object(Install.subprocess, "run", side_effect=worked) as run:
            result, _ = printed(Install.ensure, declaration, asker)
        self.assertFalse(result)
        self.assertEqual(run.call_count, 1)

    def test_a_need_with_no_pip_package_cannot_be_installed_here(self):
        asker = ScriptedAsker([])
        with mock.patch.object(Install.subprocess, "run") as run:
            result, out = printed(Install.ensure, FakeDeclaration([Needs.Need("X", "", ("x",), "")]), asker)
        self.assertFalse(result)
        run.assert_not_called()
        self.assertIn("no pip package", out)

    def test_a_missing_declaration_file_stops_loudly(self):
        declaration = Needs.Declaration(os.path.join(tempfile.gettempdir(), "no_such_dir_xyz", "d.json"))
        result, out = printed(Install.ensure, declaration, ScriptedAsker([]))
        self.assertFalse(result)
        self.assertIn("dependencies file is missing", out)


class OpenFileTests(unittest.TestCase):
    def test_the_command_for_each_system(self):
        self.assertIsNone(OpenFile.open_command("f.vfc", "win32"))
        self.assertEqual(OpenFile.open_command("f.vfc", "darwin"), ["open", "f.vfc"])
        self.assertEqual(OpenFile.open_command("f.vfc", "linux"), ["xdg-open", "f.vfc"])

    def test_linux_starts_one_process_and_windows_none(self):
        with mock.patch.object(OpenFile.sys, "platform", "linux"), mock.patch.object(OpenFile.subprocess, "Popen") as popen:
            result, _ = printed(OpenFile.open_by_association, "f.vfc")
        self.assertTrue(result)
        popen.assert_called_once_with(["xdg-open", "f.vfc"])
        with mock.patch.object(OpenFile.sys, "platform", "win32"), mock.patch.object(OpenFile.os, "startfile", create=True) as start, mock.patch.object(OpenFile.subprocess, "Popen") as popen:
            result, _ = printed(OpenFile.open_by_association, "f.vfc")
        self.assertTrue(result)
        start.assert_called_once_with("f.vfc")
        popen.assert_not_called()

    def test_a_system_that_cannot_open_it_is_said(self):
        with mock.patch.object(OpenFile.sys, "platform", "linux"), mock.patch.object(OpenFile.subprocess, "Popen", side_effect=FileNotFoundError("no xdg-open")):
            result, out = printed(OpenFile.open_by_association, "f.vfc")
        self.assertFalse(result)
        self.assertIn("FAILED", out)

    def test_only_this_module_looks_at_the_platform(self):
        for path in sorted(glob.glob(os.path.join(APP, "*.py"))):
            name = os.path.basename(path)
            if name in ("OpenFile.py", "SameProgram.py"):
                continue
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            self.assertNotIn("sys.platform", text, name)
            self.assertNotIn("os.startfile", text, name)


class MainRouteTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.path = os.path.join(self.folder, "case.m")
        with open(self.path, "w") as handle:
            handle.write("module f(a) {\n    cube(a);\n}\n")


    def test_a_file_name_goes_to_the_command_line_without_open(self):
        with mock.patch.object(parse_MATLAB, "command_line", return_value=0) as line:
            parse_MATLAB.main(["p", "x.py"])
            line.assert_called_once_with("x.py", False, Combine.DEFAULT, screen=mock.ANY, chooser=mock.ANY)

    def test_the_install_window_is_offered_whether_or_not_a_console_can_answer(self):
        for typed in (True, False):
            with mock.patch.object(Console, "can_answer", return_value=typed), mock.patch.object(parse_MATLAB.InstallPanel, "Screen", return_value="window"), mock.patch.object(parse_MATLAB, "command_line", return_value=0) as line:
                parse_MATLAB.main(["p", "x.m"])
                line.assert_called_once_with("x.m", False, Combine.DEFAULT, screen="window", chooser=mock.ANY)

    def test_unusable_arguments_are_printed_as_received_with_the_working_folder(self):
        with mock.patch("builtins.input", return_value=""):
            code, out = printed(parse_MATLAB.main, ["p", "a b", ""])
        self.assertEqual(code, 2)
        self.assertIn("arguments received: ['a b', '']", out)
        self.assertIn(os.getcwd(), out)

    def test_open_goes_with_the_file_in_either_place(self):
        for argv in (["p", "--open", "x.py"], ["p", "x.py", "--open"]):
            with mock.patch.object(parse_MATLAB, "command_line", return_value=0) as line:
                parse_MATLAB.main(argv)
                line.assert_called_once_with("x.py", True, Combine.DEFAULT, screen=mock.ANY, chooser=mock.ANY)

    def test_no_input_says_so_shows_the_format_and_help_and_waits_for_enter(self):
        for argv in (["p"], ["p", "--open"], ["p", "--no-panel", "x.py"], ["p", "a", "b"], ["p", "--open", "--open", "x.py"], ["p", "--version", "x.py"], ["p", "x.py", "--combine", "--combine"], ["p", "--combine", "set"]):
            with self.subTest(argv):
                with mock.patch("builtins.input", return_value="") as reader:
                    code, out = printed(parse_MATLAB.main, argv)
                self.assertEqual(code, 0 if len(argv) == 1 else 2)
                self.assertIn("There is no input file", out)
                self.assertIn("python app\\parse_MATLAB.py <file.m>", out)
                self.assertIn("--open", out)
                reader.assert_called_once()
        self.assertEqual(os.listdir(self.folder), ["case.m"])

    def test_no_panel_is_gone(self):
        self.assertFalse(hasattr(parse_MATLAB, "NO_PANEL"))
        self.assertFalse(hasattr(parse_MATLAB, "open_panel"))
        for name in ("Panel.py", "PanelSession.py"):
            self.assertFalse(os.path.exists(os.path.join(APP, name)), name)

    def test_the_program_has_no_timer_and_tk_only_in_the_install_window(self):
        """The one window the parser has is InstallPanel (VFlow's pythonw run has no console): tkinter is named there, and in WindowPlace.py, which only reads the screen size through a Tk root that is never shown (written exception in DOCTRINE Part 4)."""
        for path in sorted(glob.glob(os.path.join(APP, "*.py"))):
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            self.assertNotIn(".after(", text, path)
            self.assertNotIn("threading", text, path)
            if os.path.basename(path) not in ("InstallPanel.py", "WindowPlace.py", "EnvPanel.py", "ExtensionPanel.py"):
                self.assertNotIn("tkinter", text, path)

    def test_no_function_is_defined_inside_a_function(self):
        import ast

        for path in sorted(glob.glob(os.path.join(APP, "*.py"))):
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.Lambda)):
                    for inner in ast.walk(node):
                        self.assertFalse(inner is not node and isinstance(inner, ast.FunctionDef), path)


class OverwriteAndOpenTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.path = os.path.join(self.folder, "case.m")
        self.source = "function f(a)\n    b = a;\nend\n"
        with open(self.path, "w") as handle:
            handle.write(self.source)
        self.flow = self.path + ".vfc"

    def run_it(self, answers, wants_open=False):
        asker = ScriptedAsker(answers)
        code, out = printed(parse_MATLAB.command_line, self.path, wants_open, None, asker)
        return code, out, asker

    def test_no_flow_file_yet_asks_nothing_and_writes_it(self):
        code, out, asker = self.run_it([])
        self.assertEqual(code, 0)
        self.assertEqual(asker.asked, [])
        self.assertTrue(os.path.exists(self.flow))

    def test_an_existing_flow_file_is_overwritten_and_nothing_is_asked(self):
        with open(self.flow, "w") as handle:
            handle.write("old")
        code, out, asker = self.run_it([])
        self.assertEqual(code, 0)
        self.assertEqual(asker.asked, [])
        self.assertIn("replaced   case.m.vfc", out)
        with open(self.flow) as handle:
            self.assertNotEqual(handle.read(), "old")

    def test_open_after_an_overwrite_still_opens_the_new_flow_file(self):
        with open(self.flow, "w") as handle:
            handle.write("old")
        with mock.patch.object(parse_MATLAB.OpenFile, "open_by_association") as opener:
            self.run_it([], wants_open=True)
        opener.assert_called_once_with(self.flow)

    def test_open_opens_the_flow_file_after_a_perfect_parse_and_only_then(self):
        with mock.patch.object(parse_MATLAB.OpenFile, "open_by_association") as opener:
            self.run_it([], wants_open=True)
            opener.assert_called_once_with(self.flow)
        with mock.patch.object(parse_MATLAB.OpenFile, "open_by_association") as opener:
            os.remove(self.flow)
            self.run_it([], wants_open=False)
            opener.assert_not_called()

    def test_open_does_not_open_when_the_parse_is_not_perfect(self):
        with mock.patch.object(parse_MATLAB, "run", side_effect=parse_MATLAB.Failure("check", "different")), mock.patch.object(parse_MATLAB.OpenFile, "open_by_association") as opener:
            code, out, _ = self.run_it([], wants_open=True)
        self.assertEqual(code, 1)
        self.assertIn("not opened", out)
        self.assertEqual(out.strip().split("\n")[-1], "FAILED (check): different")
        opener.assert_not_called()

    def test_a_missing_component_is_asked_before_the_parse_and_a_no_stops_it(self):
        with mock.patch.object(parse_MATLAB.Needs.Declaration, "missing", return_value=[BLACK_NEED]), mock.patch.object(Install.subprocess, "run") as run:
            code, out, asker = self.run_it([False])
        self.assertEqual(code, 1)
        run.assert_not_called()
        self.assertIn("pip install black", out)
        self.assertFalse(os.path.exists(self.flow))

    def test_a_missing_component_and_yes_installs_then_the_original_run_goes_on(self):
        state = {"missing": [BLACK_NEED]}

        def gone(self):
            return state["missing"]

        def worked(command):
            state["missing"] = []
            return mock.Mock(returncode=0)

        with mock.patch.object(parse_MATLAB.Needs.Declaration, "missing", gone), mock.patch.object(Install.subprocess, "run", side_effect=worked) as run:
            code, out, _ = self.run_it([True])
        self.assertEqual(code, 0)
        self.assertEqual(run.call_count, 1)
        self.assertIn("PERFECT", out)
        self.assertTrue(os.path.exists(self.flow))



class PanelDeclaration:
    """Needs for the window: required() lists them all, missing() those not 'installed' yet."""

    def __init__(self, needs, missing):
        self.needs = list(needs)
        self.left = list(missing)

    def required(self):
        return list(self.needs)

    def missing(self):
        return list(self.left)


class FakePip:
    """Stands in for the pip process: says one line, and 'installs' (empties the missing list) unless told to fail."""

    code = 0
    declaration = None
    started = []

    def __init__(self, command, on_line):
        self.command = command
        self.on_line = on_line
        self.stopped = False
        FakePip.started.append(command)

    def run(self):
        self.on_line("pip says hello")
        if FakePip.code == 0:
            FakePip.declaration.left = []
        return FakePip.code

    def stop(self):
        self.stopped = True


class ConsoleCanAnswerTests(unittest.TestCase):
    def test_a_terminal_can_answer(self):
        with mock.patch.object(Console.sys, "stdin", mock.Mock(isatty=lambda: True)):
            self.assertTrue(Console.can_answer())

    def test_a_pipe_a_closed_input_and_no_input_object_cannot(self):
        with mock.patch.object(Console.sys, "stdin", mock.Mock(isatty=lambda: False)):
            self.assertFalse(Console.can_answer())
        with mock.patch.object(Console.sys, "stdin", None):
            self.assertFalse(Console.can_answer())
        closed = mock.Mock()
        closed.isatty.side_effect = ValueError("closed")
        with mock.patch.object(Console.sys, "stdin", closed):
            self.assertFalse(Console.can_answer())


class ScreenRouteTests(unittest.TestCase):
    """Install.ensure with a screen: nothing missing opens nothing; a window decides; no window keeps the console question."""

    def test_nothing_missing_opens_no_window(self):
        screen = mock.Mock()
        result, _ = printed(Install.ensure, FakeDeclaration([]), ScriptedAsker([]), screen)
        self.assertTrue(result)
        screen.install.assert_not_called()

    def test_the_window_answer_is_used_and_no_console_question_is_asked(self):
        asker = ScriptedAsker([])
        for outcome in (True, False):
            screen = mock.Mock()
            screen.install.return_value = outcome
            result, _ = printed(Install.ensure, FakeDeclaration([BLACK_NEED]), asker, screen)
            self.assertEqual(result, outcome)
        self.assertEqual(asker.asked, [])

    def test_no_window_possible_keeps_the_console_question(self):
        screen = mock.Mock()
        screen.install.return_value = None
        asker = ScriptedAsker([False])
        result, out = printed(Install.ensure, FakeDeclaration([BLACK_NEED]), asker, screen)
        self.assertFalse(result)
        self.assertEqual(len(asker.asked), 1)

    def test_screen_without_tkinter_answers_none(self):
        with mock.patch.dict(sys.modules, {"tkinter": None}):
            self.assertIsNone(InstallPanel.Screen.install(FakeDeclaration([BLACK_NEED])))

    def test_summary_names_what_is_not_installed_and_what_is_needed(self):
        declaration = PanelDeclaration([BLACK_NEED, Needs.Need("Other", "other", ("other",), "")], [BLACK_NEED])
        self.assertEqual(Install.summary(declaration), "Not installed: Black. Needs: Black, Other.")

    def test_closed_window_is_a_not_installed_last_line_and_exit_1(self):
        screen = mock.Mock()
        screen.install.return_value = False
        path = os.path.join(tempfile.mkdtemp(), "a.py")
        with open(path, "w") as handle:
            handle.write("a = 1\n")
        out = io.StringIO()
        with mock.patch.object(parse_MATLAB.Needs.Declaration, "missing", return_value=[BLACK_NEED]), redirect_stdout(out):
            code = parse_MATLAB.command_line(path, False, screen=screen)
        self.assertEqual(code, 1)
        last = out.getvalue().strip().splitlines()[-1]
        self.assertTrue(last.startswith("FAILED (needs): Not installed: Black. Needs: tree-sitter"), last)
        shutil.rmtree(os.path.dirname(path))


class PipTests(unittest.TestCase):
    def test_a_real_process_lines_and_exit_code(self):
        lines = []
        code = InstallPanel.Pip([sys.executable, "-c", "print('one'); print('two')"], lines.append).run()
        self.assertEqual((code, lines), (0, ["one", "two"]))

    def test_a_failing_process_gives_its_code(self):
        self.assertEqual(InstallPanel.Pip([sys.executable, "-c", "import sys; sys.exit(3)"], lambda line: None).run(), 3)


def a_window():
    """A Tk module that can open a window here, or None (no tkinter, or no display)."""
    try:
        import tkinter
        tkinter.Tk().destroy()
    except Exception:
        return None
    return tkinter


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.tk = a_window()
        if self.tk is None:
            self.skipTest("no tkinter or no display here")
        FakePip.started = []
        FakePip.code = 0

    def open(self, missing=True):
        found = Needs.Need("Found", "found", ("os",), "")
        needs = [BLACK_NEED, found]
        declaration = PanelDeclaration(needs, [BLACK_NEED] if missing else [])
        FakePip.declaration = declaration
        panel = InstallPanel.Panel(declaration, command_for=Needs.install_command)
        panel.build(self.tk)
        return panel, declaration

    def test_missing_is_marked_and_ticked_found_is_shown_as_found(self):
        panel, _ = self.open()
        (black, black_tick, black_missing), (found, found_tick, found_missing) = panel.rows
        self.assertTrue(black_missing and black_tick.get())
        self.assertFalse(found_missing or found_tick.get())
        self.assertIn("MISSING", panel.row_text(black, True))
        self.assertIn("found", panel.row_text(found, False))
        panel.window.destroy()

    def test_the_window_names_the_python_that_runs_the_parser(self):
        panel, _ = self.open()
        texts = [w.cget("text") for w in panel.window.winfo_children() if w.winfo_class() == "Label"]
        self.assertTrue(any(sys.executable in text for text in texts))
        panel.window.destroy()

    def test_install_runs_one_pip_for_the_ticked_missing_one_and_the_window_ends_ok(self):
        panel, _ = self.open()
        with mock.patch.object(InstallPanel, "Pip", FakePip), redirect_stdout(io.StringIO()):
            panel.install_pressed()
        self.assertTrue(panel.result)
        self.assertEqual(FakePip.started, [[sys.executable, "-m", "pip", "install", "black"]])

    def test_unticked_package_is_not_installed_and_the_window_stays(self):
        panel, _ = self.open()
        panel.rows[0][1].set(False)
        with mock.patch.object(InstallPanel, "Pip", FakePip), redirect_stdout(io.StringIO()):
            panel.install_pressed()
        self.assertEqual(FakePip.started, [])
        self.assertFalse(panel.result)
        self.assertIn("Still missing: Black", panel.log.get("1.0", "end"))
        panel.window.destroy()

    def test_a_failure_stays_in_the_window_and_nothing_is_retried(self):
        panel, _ = self.open()
        FakePip.code = 2
        with mock.patch.object(InstallPanel, "Pip", FakePip), redirect_stdout(io.StringIO()):
            panel.install_pressed()
            panel.install_pressed()  #   a second press while it is over is its own press: it is the person's
        self.assertFalse(panel.result)
        self.assertIn("pip could not install black (exit code 2)", panel.log.get("1.0", "end"))
        self.assertEqual(len(FakePip.started), 2)  #   one per press, never on its own
        panel.window.destroy()

    def test_pip_lines_are_shown_in_the_window(self):
        panel, _ = self.open()
        FakePip.code = 2
        with mock.patch.object(InstallPanel, "Pip", FakePip), redirect_stdout(io.StringIO()):
            panel.install_pressed()
        self.assertIn("pip says hello", panel.log.get("1.0", "end"))
        panel.window.destroy()

    def test_closing_the_window_before_install_runs_no_pip(self):
        panel, _ = self.open()
        with mock.patch.object(InstallPanel, "Pip", FakePip):
            panel.close()
        self.assertEqual(FakePip.started, [])
        self.assertFalse(panel.result)

    def test_closing_during_the_install_stops_that_pip_and_ends(self):
        panel, declaration = self.open()

        class ClosingPip(FakePip):
            def run(self):
                panel.close()  #   the red X pressed while pip runs
                return None if self.stopped else 0

        with mock.patch.object(InstallPanel, "Pip", ClosingPip), redirect_stdout(io.StringIO()):
            panel.install_pressed()
        self.assertFalse(panel.result)
        self.assertEqual(len(FakePip.started), 1)

    def test_a_real_pip_stop_ends_the_process(self):
        pip = InstallPanel.Pip([sys.executable, "-c", "import time\nfor i in range(100):\n    print(i, flush=True)\n    time.sleep(0.2)"], lambda line: pip.stop())
        self.assertIsNone(pip.run())
        self.assertIsNotNone(pip.child.poll())


STAMP_HEX = "a" * 64


def stamped(source, hex_text=STAMP_HEX):
    """A code file as VFlow exports it: its stamp in a comment of the header."""
    return "% VFlow export\n% ;@exportfingerprint sha256 " + hex_text + "\n" + source


class StampTests(unittest.TestCase):
    def test_the_stamp_is_found_and_its_line_is_taken_out(self):
        found, text = Stamp.Stamp.split(stamped("a = 1\n"))
        self.assertEqual(found, STAMP_HEX)
        self.assertNotIn("exportfingerprint", text)
        self.assertEqual(text, "% VFlow export\na = 1\n")

    def test_no_stamp_is_none_and_the_text_is_the_same(self):
        self.assertEqual(Stamp.Stamp.split("a = 1\n"), (None, "a = 1\n"))

    def test_a_mark_without_a_whole_fingerprint_is_not_a_stamp_and_stays(self):
        text = "// ;@exportfingerprint sha256 1234\na = 1;\n"
        self.assertEqual(Stamp.Stamp.split(text), (None, text))

    def test_a_capital_hex_is_read_as_lower_case(self):
        self.assertEqual(Stamp.Stamp.split("# ;@exportfingerprint sha256 %s\n" % ("AB" * 32))[0], "ab" * 32)

    def test_the_fingerprint_ignores_the_line_ending_and_sees_every_other_change(self):
        self.assertEqual(Stamp.Stamp.fingerprint("a\r\nb\n"), Stamp.Stamp.fingerprint("a\nb\n"))
        self.assertNotEqual(Stamp.Stamp.fingerprint("a\nb\n"), Stamp.Stamp.fingerprint("a\nc\n"))
        self.assertEqual(len(Stamp.Stamp.fingerprint("x")), 64)

    def test_the_backup_is_named_before_the_extension(self):
        self.assertEqual(Stamp.Replace.backup_path("/x/test.py.vfc"), "/x/test.py.bak.vfc")


class ReplaceRuleTests(unittest.TestCase):
    """What happens to a flow file already on disk, from a code file with and without a stamp."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)
        self.path = os.path.join(self.folder, "case.m")
        self.source = "function f(a)\n    b = a;\nend\n"
        self.flow = self.path + ".vfc"
        self.backup = os.path.join(self.folder, "case.m.bak.vfc")

    def write_source(self, text):
        with open(self.path, "w") as handle:
            handle.write(text)

    def write_flow(self, text):
        with open(self.flow, "w", newline="") as handle:
            handle.write(text)

    def parse(self):
        asker = ScriptedAsker([])
        code, out = printed(parse_MATLAB.command_line, self.path, False, None, asker)
        self.assertEqual(asker.asked, [])
        return code, out

    def read(self, path):
        with open(path) as handle:
            return handle.read()

    def test_decide_new_fresh_same_edited_and_unreadable(self):
        self.assertEqual(Stamp.Replace.decide(None, self.flow), Stamp.NEW)
        self.write_flow("old\n")
        self.assertEqual(Stamp.Replace.decide(None, self.flow), Stamp.FRESH)
        self.assertEqual(Stamp.Replace.decide(Stamp.Stamp.fingerprint("old\n"), self.flow), Stamp.SAME)
        self.assertEqual(Stamp.Replace.decide(STAMP_HEX, self.flow), Stamp.EDITED)
        with open(self.flow, "wb") as handle:
            handle.write(b"\xff\xfe\x00bad")
        self.assertEqual(Stamp.Replace.decide(STAMP_HEX, self.flow), Stamp.EDITED)

    def test_a_raw_file_with_no_stamp_overwrites_and_keeps_no_backup(self):
        self.write_source(self.source)
        self.write_flow("old\n")
        code, out = self.parse()
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(self.backup))
        self.assertNotIn("backup", out)

    def test_a_stamp_that_matches_the_flow_on_disk_overwrites_quietly_with_no_backup(self):
        self.write_flow("what VFlow exported\n")
        self.write_source(stamped(self.source, Stamp.Stamp.fingerprint("what VFlow exported\n")))
        code, out = self.parse()
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(self.backup))
        self.assertIn("replaced", out)
        self.assertNotEqual(self.read(self.flow), "what VFlow exported\n")

    def test_a_stamp_that_does_not_match_keeps_the_edited_flow_as_the_backup_then_overwrites(self):
        self.write_flow("edited in VFlow, never exported\n")
        self.write_source(stamped(self.source))
        code, out = self.parse()
        self.assertEqual(code, 0)
        self.assertEqual(self.read(self.backup), "edited in VFlow, never exported\n")
        self.assertIn("kept as case.m.bak.vfc", out)
        self.assertNotEqual(self.read(self.flow), "edited in VFlow, never exported\n")

    def test_the_one_backup_is_replaced_by_the_next_one_never_numbered(self):
        self.write_source(stamped(self.source))
        self.write_flow("first edit\n")
        self.parse()
        self.write_flow("second edit\n")
        self.parse()
        self.assertEqual(self.read(self.backup), "second edit\n")
        self.assertEqual(sorted(name for name in os.listdir(self.folder) if "bak" in name), ["case.m.bak.vfc"])

    def test_a_stamp_with_no_flow_file_on_disk_just_writes_it(self):
        self.write_source(stamped(self.source))
        code, out = self.parse()
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(self.backup))
        self.assertNotIn("replaced", out)

    def test_the_stamp_line_is_not_parsed_into_the_flow_and_the_source_is_untouched(self):
        self.write_source(stamped(self.source))
        before = self.read(self.path)
        code, out = self.parse()
        self.assertEqual(code, 0)
        self.assertIn("PERFECT", out)
        self.assertNotIn("exportfingerprint", self.read(self.flow))
        self.assertEqual(self.read(self.path), before)

    def test_a_parse_that_fails_keeps_no_backup_and_leaves_the_old_flow_file(self):
        self.write_flow("edited\n")
        self.write_source(stamped(self.source))
        with mock.patch.object(parse_MATLAB.MatTree, "parse", side_effect=parse_MATLAB.MatTree.SyntaxProblem("no tree")):
            code, out = self.parse()
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(self.backup))
        self.assertEqual(self.read(self.flow), "edited\n")



class ProgressTests(unittest.TestCase):
    """0.7.0: the PROGRESS lines and the PARSED line a host (VFlow) reads from the output."""

    def lines_of(self, total, reached):
        said = []
        progress = Progress.Progress(total, said.append)
        progress.start()
        for line in reached:
            progress.reach(line)
        progress.finish()
        return said

    def test_it_starts_at_zero_and_ends_at_one_hundred(self):
        said = self.lines_of(100, [])
        self.assertEqual(said, ["PROGRESS 0%", "PROGRESS 100%"])

    def test_it_prints_steps_of_five_percent_once_and_never_goes_back(self):
        said = self.lines_of(100, [3, 7, 7, 12, 50, 40, 51, 99])
        self.assertEqual(said, ["PROGRESS %d%%" % n for n in (0, 5, 10, 50, 95, 100)])

    def test_a_long_file_prints_at_most_twenty_one_lines(self):
        said = self.lines_of(100000, range(1, 100001))
        self.assertEqual(len(said), 21)

    def test_a_line_past_the_end_is_the_end(self):
        said = self.lines_of(10, [50])
        self.assertEqual(said[-1], "PROGRESS 100%")

    def test_an_empty_text_does_not_divide_by_zero(self):
        self.assertEqual(self.lines_of(0, [1])[-1], "PROGRESS 100%")

    def test_the_walker_tells_the_progress_the_line_of_each_statement(self):
        said = []
        progress = Progress.Progress(5, said.append)
        parse_MATLAB.rows_of("a = 1;\nb = 2;\nc = 3;\nd = 4;\ne = 5;\n", progress)
        self.assertEqual(said, ["PROGRESS 0%", "PROGRESS 20%", "PROGRESS 40%", "PROGRESS 60%", "PROGRESS 80%", "PROGRESS 100%"][1:])

    def test_the_walk_without_a_progress_is_silent(self):
        self.assertTrue(parse_MATLAB.rows_of("a = 1;\n"))


class FixedChance:
    """Stands in for random.Random: gives the numbers it was handed, one per randint call."""

    def __init__(self, *numbers):
        self.numbers = list(numbers)

    def randint(self, low, high):
        number = self.numbers.pop(0)
        assert low <= number <= high
        return number


class WindowTests(unittest.TestCase):
    def test_with_a_screen_the_window_is_half_the_screen_each_way(self):
        left, top, width, height = WindowPlace.Place((1920, 1080), FixedChance(0, 0)).numbers()
        self.assertEqual((width, height), (960, 540))

    def test_the_window_starts_near_the_corner_and_moves_in_steps_of_ten(self):
        left, top, width, height = WindowPlace.Place((1920, 1080), FixedChance(3, 7)).numbers()
        self.assertEqual((left, top), (20 + 30, 20 + 70))

    def test_the_two_directions_move_on_their_own(self):
        left, top, _, _ = WindowPlace.Place((1920, 1080), FixedChance(0, 15)).numbers()
        self.assertEqual((left, top), (20, 170))

    def test_with_no_screen_the_size_is_the_standard_one_and_the_move_still_applies(self):
        self.assertEqual(WindowPlace.Place(None, FixedChance(2, 4)).numbers(), (40, 60, 799, 852))

    def test_the_window_always_fits_on_a_small_screen(self):
        left, top, width, height = WindowPlace.Place((300, 200), FixedChance(15, 15)).numbers()
        self.assertLessEqual(left + width, 300)
        self.assertLessEqual(top + height, 200)

    def test_a_real_random_gives_whole_steps_inside_the_range(self):
        for _ in range(200):
            left, top, _, _ = WindowPlace.Place((1920, 1080)).numbers()
            self.assertIn(left - 20, range(0, 160, 10))
            self.assertIn(top - 20, range(0, 160, 10))

    def test_no_tkinter_means_no_screen(self):
        with mock.patch.dict(sys.modules, {"tkinter": None}):
            self.assertIsNone(WindowPlace.Display.size())

    def test_no_display_means_no_screen(self):
        class NoDisplay:
            class TclError(Exception):
                pass

            @staticmethod
            def Tk():
                raise NoDisplay.TclError("no display")

        with mock.patch.dict(sys.modules, {"tkinter": NoDisplay}):
            self.assertIsNone(WindowPlace.Display.size())

    def test_a_screen_gives_its_width_and_height_and_the_window_is_closed_again(self):
        class Root:
            closed = False

            def withdraw(self):
                pass

            def winfo_screenwidth(self):
                return 2560

            def winfo_screenheight(self):
                return 1440

            def destroy(self):
                Root.closed = True

        class Fake:
            TclError = Exception

            @staticmethod
            def Tk():
                return Root()

        with mock.patch.dict(sys.modules, {"tkinter": Fake}):
            self.assertEqual(WindowPlace.Display.size(), (2560, 1440))
        self.assertTrue(Root.closed)

    def test_the_footer_carries_the_window_numbers(self):
        lines = FlowFile.footer_lines("_a.m", None, (50, 70, 960, 540))
        self.assertIn("; 50 70 960 540 1 110   378   72    MATLAB.key  0", lines)

    def test_no_window_given_keeps_the_numbers_every_file_carried_before(self):
        lines = FlowFile.footer_lines("_a.m")
        self.assertIn("; 1210 83 799 852 1 110   378   72    MATLAB.key  0", lines)

    def test_a_written_file_still_reads_back_with_the_window_in_it(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.m.vfc")
            FlowFile.write_file(path, [Row("set", "a = 1;", None)], "_a.m", None, (50, 70, 960, 540))
            with open(path, encoding="utf-8") as handle:
                self.assertIn("; 50 70 960 540 1 110", handle.read())
            self.assertEqual([r.text for r in FlowFile.read_rows(path)], ["a = 1;"])

    def test_a_parse_writes_a_window_and_says_so(self):
        with tempfile.TemporaryDirectory() as folder:
            source = os.path.join(folder, "case.m")
            with open(source, "w", encoding="utf-8") as handle:
                handle.write("function main\n  a = 1;\n  b = a;\nend\n")
            said = io.StringIO()
            with mock.patch.object(WindowPlace.Display, "size", return_value=(1000, 800)), redirect_stdout(said):
                code = parse_MATLAB.main(["parse_MATLAB.py", source])
            self.assertEqual(code, 0)
            with open(source + ".vfc", encoding="utf-8") as handle:
                footer = [line for line in handle.read().splitlines() if "MATLAB.key" in line][0]
            numbers = footer.split()
            self.assertEqual((numbers[3], numbers[4]), ("500", "400"))
            self.assertIn("half of the main screen", said.getvalue())


class NoCombineSpellingTests(unittest.TestCase):
    def test_the_hyphen_spelling_still_switches_the_combine_off(self):
        self.assertEqual(parse_MATLAB.read_arguments(["a.m", "--no-combine"]), ("a.m", False, None))

    def test_the_spelling_without_the_hyphen_means_the_same(self):
        self.assertEqual(parse_MATLAB.read_arguments(["a.m", "--nocombine"]), ("a.m", False, None))

    def test_both_spellings_together_are_one_flag_given_twice(self):
        self.assertIsNone(parse_MATLAB.read_arguments(["a.m", "--no-combine", "--nocombine"]))

    def test_the_short_spelling_with_combine_is_refused_like_the_long_one(self):
        self.assertIsNone(parse_MATLAB.read_arguments(["a.m", "--combine", "--nocombine"]))


class CombineRuleTests(unittest.TestCase):
    """--combine names the kinds to box (or all); --no-combine names the kinds that are never boxed and end a run; --no-combine wins (Luis, 2026-12-08). The rule lives in Combine, after the parse."""

    TEXT = "a = 1;\nb = 2;\ndisp(1);\nc = 3;\nd = 4;\n"

    def rule(self, *flags):
        found = parse_MATLAB.read_arguments(["a.m", *flags])
        return None if found is None or found[2] is None else Combine.effective(found[2])

    def boxes(self, *flags):
        kinds_boxed = self.rule(*flags)
        collapsed = Combine.collapse(rows(self.TEXT), kinds_boxed)
        return collapsed.runs

    def test_the_default_boxes_sets_and_processes(self):
        self.assertEqual(self.rule(), Combine.DEFAULT)
        self.assertEqual(self.boxes(), 2)

    def test_all_boxes_every_linear_kind_in_one_run(self):
        self.assertEqual(self.rule("--combine", "all"), FlowFile.LINEAR)
        self.assertEqual(self.boxes("--combine", "all"), 1)

    def test_a_no_combine_kind_breaks_the_run(self):
        self.assertEqual(self.rule("--combine", "all", "--no-combine", "output"), tuple(k for k in FlowFile.LINEAR if k != "output"))
        self.assertEqual(self.boxes("--combine", "all", "--no-combine", "output"), 2)

    def test_the_breaker_row_stays_a_row_of_its_own(self):
        kinds_boxed = self.rule("--combine", "all", "--no-combine", "output")
        found = Combine.collapse(rows(self.TEXT), kinds_boxed).rows
        self.assertEqual([row.kind for row in found if row.text == "disp(1);"], ["output"])

    def test_no_combine_wins_when_a_kind_is_in_both(self):
        self.assertIsNone(self.rule("--combine", "output", "--no-combine", "output"))

    def test_no_combine_with_kinds_keeps_the_default_for_the_rest(self):
        self.assertEqual(self.rule("--no-combine", "process"), ("set",))
        self.assertEqual(self.boxes("--no-combine", "output"), 2)

    def test_a_bare_no_combine_is_off_and_with_a_bare_combine_is_refused(self):
        self.assertIsNone(self.rule("--no-combine"))
        self.assertIsNone(parse_MATLAB.read_arguments(["a.m", "--combine", "--no-combine"]))

    def test_the_second_spelling_takes_kinds_too(self):
        self.assertEqual(self.rule("--combine", "all", "--nocombine", "output"), tuple(k for k in FlowFile.LINEAR if k != "output"))

    def test_a_word_that_is_not_a_linear_kind_is_refused_by_the_main_route(self):
        with mock.patch("sys.stdin", io.StringIO("")), mock.patch("sys.stdout", io.StringIO()) as said:
            code = parse_MATLAB.main(["parse_MATLAB.py", "a.m", "--no-combine", "banana"])
        self.assertEqual(code, 2)
        self.assertIn("banana", said.getvalue())


class LanguageTests(unittest.TestCase):
    """language.json is the only place the harness learns its language."""

    def write(self, text):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "language.json")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def test_project_file_has_every_field(self):
        found = Language.read()
        for field in Language.FIELDS:
            self.assertTrue(found[field])

    def test_the_file_lives_in_its_language_folder_in_the_app_tree(self):
        self.assertEqual(Language.PATH, os.path.join(Needs.ROOT, "app_tree", "language", Language.FOLDER, "language.json"))
        self.assertTrue(os.path.isfile(Language.PATH))
        self.assertFalse(os.path.exists(os.path.join(Needs.ROOT, "language.json")))

    def test_missing_file_stops_loudly(self):
        with self.assertRaises(FileNotFoundError):
            Language.read(os.path.join(tempfile.gettempdir(), "no_such_dir_x", "language.json"))

    def test_missing_field_stops_loudly(self):
        with self.assertRaises(ValueError) as caught:
            Language.read(self.write('{"name": "Parser_X", "key": "X.key"}'))
        self.assertIn("extension", str(caught.exception))
        self.assertIn("entry", str(caught.exception))

    def test_footer_key_comes_from_the_file(self):
        self.assertEqual(FlowFile.KEY, Language.get("key"))

    def test_environment_script_comes_from_the_file(self):
        self.assertTrue(ProjectEnv.SCRIPT.endswith(os.path.join(*Language.get("entry").split("/"))))

    def test_row_grammar_lives_in_the_flow_file_module(self):
        self.assertEqual(Combine.LINEAR, FlowFile.LINEAR)
        self.assertEqual(FlowToMat.LINEAR, FlowFile.LINEAR)





class ProjectFilesTests(unittest.TestCase):
    """The project's own files: the version, and what its code reaches from outside against what dependencies.json declares."""

    def test_the_version_is_read_from_the_one_file_and_names_the_project(self):
        with open(os.path.join(ROOT, ".zygote", "VERSION.txt"), encoding="utf-8") as handle:
            first = handle.readline().strip()
        self.assertRegex(first, r"^PARSER_MATLAB_ZIDE_\d+\.\d+\.\d+$")
        self.assertEqual(parse_MATLAB.version_text(), first)

    def test_the_version_flag_prints_it_and_stops(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(parse_MATLAB.main(["parse_MATLAB.py", "--version"]), 0)
        self.assertEqual(out.getvalue().strip(), parse_MATLAB.version_text())

    def test_every_outside_import_of_the_program_is_declared_in_the_dependencies(self):
        own = {os.path.splitext(name)[0] for name in os.listdir(APP) if name.endswith(".py")}
        declared = {module for need in Needs.Declaration().required() for module in need.modules}
        reached = set()
        for name in os.listdir(APP):
            if name.endswith(".py"):
                with open(os.path.join(APP, name), encoding="utf-8") as handle:
                    tree = ast.parse(handle.read())
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        reached.update(item.name.split(".")[0] for item in node.names)
                    elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                        reached.add(node.module.split(".")[0])
        outside = {module for module in reached if module not in own and module not in sys.stdlib_module_names}
        self.assertEqual(outside - declared, set(), "imported by the program but not declared in app_tree/dependencies.json")

    def test_the_language_json_names_this_parser_and_its_entry_exists(self):
        self.assertEqual(Language.get("key"), "MATLAB.key")
        self.assertEqual(Language.get("extensions"), [".m"])
        self.assertTrue(os.path.isfile(os.path.join(ROOT, Language.get("entry"))))

    def test_no_root_env_or_root_requirements_is_read_or_built(self):
        self.assertFalse(os.path.exists(os.path.join(ROOT, "requirements.txt")))
        self.assertFalse(os.path.isdir(os.path.join(ROOT, "env")))

    def test_the_built_environment_is_not_in_the_pull_request_files(self):
        with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as handle:
            self.assertIn("/app_tree/env/*", handle.read())


class ExtensionWarningTests(unittest.TestCase):
    """0.0.15: a file with an extension the language does not list is parsed anyway, with a warning."""

    def test_the_accepted_extension_gives_no_warning_in_any_case(self):
        self.assertEqual(Language.mismatch("a/b/case.m"), "")
        self.assertEqual(Language.mismatch("CASE.M"), "")

    def test_another_extension_gives_a_plain_warning(self):
        self.assertIn("incompatible extension .txt", Language.mismatch("case.txt"))
        self.assertIn("incompatible extension (none)", Language.mismatch("case"))

    def test_the_list_lives_in_language_json_not_in_the_code(self):
        self.assertEqual(Language.get("extensions"), [".m"])

    def test_the_warning_is_printed_and_the_file_is_still_parsed(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "case.txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("a = 1;\n")
        code, out = printed(parse_MATLAB.command_line, path, False)  #   no chooser: no window can open in a test
        self.assertIn("warning    incompatible extension .txt", out)
        self.assertIn("PARSED:", out)

    def test_a_list_that_is_not_a_list_of_dotted_extensions_stops(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "language.json")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write('{"name": "x", "key": "X.key", "extensions": "m", "entry": "app/x.py"}')
        with self.assertRaises(ValueError):
            Language.read(path)


class ExtensionDialogTests(unittest.TestCase):
    """0.0.16: a file with an unlisted extension pauses the parse for a window: Continue parses, Cancel parses nothing. The window itself is replaced by a stand-in here."""

    def make(self, name):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("a = 1;\n")
        return path

    def test_an_accepted_extension_never_asks(self):
        asked = []
        path = self.make("case.m")
        code, out = printed(parse_MATLAB.command_line, path, False, parse_MATLAB.Combine.DEFAULT, None, None, lambda p: asked.append(p) or "cancel")
        self.assertEqual(asked, [])
        self.assertEqual(code, 0)
        self.assertIn("PARSED:", out)

    def test_continue_parses_the_file(self):
        path = self.make("case.cpp")
        code, out = printed(parse_MATLAB.command_line, path, False, parse_MATLAB.Combine.DEFAULT, None, None, lambda p: "continue")
        self.assertEqual(code, 0)
        self.assertIn("PARSED:", out)
        self.assertTrue(os.path.exists(path + ".vfc"))

    def test_cancel_parses_nothing_and_ends_with_the_cancelled_line(self):
        path = self.make("case.cpp")
        code, out = printed(parse_MATLAB.command_line, path, False, parse_MATLAB.Combine.DEFAULT, None, None, lambda p: "cancel")
        self.assertNotEqual(code, 0)
        self.assertEqual(out.strip().splitlines()[-1], parse_MATLAB.CANCELLED_LINE)
        self.assertFalse(os.path.exists(path + ".vfc"))
        self.assertNotIn("PARSED:", out)

    def test_no_screen_keeps_the_warning_and_parses(self):
        path = self.make("case.cpp")
        code, out = printed(parse_MATLAB.command_line, path, False, parse_MATLAB.Combine.DEFAULT, None, None, lambda p: None)
        self.assertEqual(code, 0)
        self.assertIn("warning    incompatible extension .cpp", out)
        self.assertIn("PARSED:", out)

    def test_the_message_names_the_file_the_parser_and_the_accepted_list(self):
        import ExtensionPanel
        text = ExtensionPanel.message("x/main.cpp", "Parser_MATLAB_Zide", [".m"])
        for word in ("main.cpp", ".cpp", "may be incompatible with Parser_MATLAB_Zide", ".m", "Continue", "Cancel"):
            self.assertIn(word, text)

    def test_closing_the_window_is_a_cancel(self):
        import ExtensionPanel
        self.assertEqual(ExtensionPanel.Panel("a.cpp", "P", [".x"]).outcome, ExtensionPanel.CANCEL)

    def test_the_screen_gives_none_when_no_window_can_open(self):
        import ExtensionPanel
        try:
            import tkinter
            tkinter.Tk().destroy()
            self.skipTest("this machine has a display; a real window would open")
        except Exception:
            pass
        self.assertIsNone(ExtensionPanel.Screen.ask("a.cpp"))


if __name__ == "__main__":
    unittest.main()

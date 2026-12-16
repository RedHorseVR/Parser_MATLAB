# PARSER_MATLAB_ZIDE_0.0.2 — release notes (2026-12-12)

**Nothing to delete.** (`app/main.py` is Zygote's placeholder: nothing reads it any more, and you may delete it.)

## What changed
- The parser: `app/parse_MATLAB.py` reads a `.m` file, writes `<file>.m.vfc` next to it and checks that the flow file exports back to the same MATLAB (line by line, then as a tree). Real `test_files/DotStereo.m`: 183 rows, round trip PERFECT.
- Harness from the stem cell, unchanged except `FOLDER = "MATLAB"` in `Language.py`: console lines for VFlow, combine flags, stamp and `.bak.vfc` rule, window placement, needs check, install window, extension window, environment in the app tree with the Copy button.
- MATLAB part: `MatTree` (tree-sitter-matlab), `MatScan` (comments), `MatNormal` (one statement to a line), `MatToFlow` (rows), `FlowToMat` (the check's exporter), `RoundTrip`.
- Event words (Luis, 2026-12-12): import, clear, tic, toc, hold. Output: disp, fprintf, display. One table, first of the pins.
- `app_tree/requirements.txt`, `app_tree/dependencies.json`, `app_tree/language/MATLAB/language.json`, project run settings, `RUN.bat`, `RUN_TESTS.bat`, `.gitignore` line for `app_tree/env`, Part 4 of the doctrine.

## Gaps (what could not be tested)
1. Windows and macOS runs; only Linux was run (Python 3.11, 3.12, 3.13).
2. The real windows (build environment with Copy, install, extension): no screen here.
3. Zygote's Run button, and VFlow reading the flow files (inline boxes, boxes, the empty end row, `switch` paths).
4. Only DotStereo.m is a real file; classdef, switch, try, parfor, matrices and continuations were tested with short files written for the tests.
5. Python 3.10 machines: unit-tested only.
6. The `.gitignore` line may be rewritten by Zygote.

## Quick checks
1. CONSOLE: `python app\parse_MATLAB.py test_files\DotStereo.m` ends with `PARSED: ... PERFECT`.
2. FIRST RUN, CLEAN PYTHON: the question names `app_tree/requirements.txt` and `app_tree/env`; YES builds it; nothing appears at the project root.
3. BUILD WINDOW: Copy puts the whole box text on the clipboard.
4. VFLOW: open `test_files\DotStereo.m.vfc`: functions are inputs, `for` and `if` are loop and branch, `tic` and `hold on` are events, `fprintf` is output.
5. VFLOW: drop a `.txt` file: the extension window opens (Continue or Cancel).
6. TEST FILES: `_DotStereo.m.vfc` (old parser) and `DotStereo.m.vfc` (this one) side by side.
7. COMMIT.BAT: the release lines say 0.0.2.

## Regression tests (each fixed bug has one)
- A comment between `switch x` and its first `case` is a comment row, not a header line (the grammar keeps the line break as a token).
- A `%{` after code is refused loudly; a comment over several lines that do not each begin with `%` is refused.
- The stamp line of VFlow's export is a `%` comment.
- No function inside a function, in any file of `app` (a test parses the files).
- Every outside import of `app` is declared in `dependencies.json`.
- The environment and its requirements live in `app_tree`, not at the root; the requirements are BESIDE `env`.

## Easy pins in this build
- Wording of the console help for `.m`; README files of `app` and `bat`; `RUN_TESTS.bat`.

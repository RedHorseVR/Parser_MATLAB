# START HERE — Parser_MATLAB_Zide

> **Project:** Parser_MATLAB_Zide. **Version:** read `.zygote\VERSION.txt` (first line). This file is the running build log; started from the folder Parser_MATLAB_Zide on 2026-12-11.

## Next pins (from OPEN_PINS.md)
1. Adjust the kind mappings (events, outputs, processes): one table at the top of `app/MatToFlow.py`.
2. Decide addpath and figure(n): events (the old key) or set rows (now).
3. More real `.m` samples from Luis.

## State
- PARSER_MATLAB_ZIDE_0.0.2 (2026-12-12): the first parser build. The stem cell harness is in `app`, the MATLAB part is `MatTree`, `MatScan`, `MatNormal`, `MatToFlow`, `FlowToMat`, `RoundTrip`, and the entry is `app/parse_MATLAB.py` (`python app\parse_MATLAB.py <file.m>`). The real `test_files/DotStereo.m` parses with a PERFECT round trip. 238 tests, run with `app_tree\bat\RUN_TESTS.bat` (the project's own environment must be built first: run the parser once and answer YES).
- The reader is `tree-sitter` 0.27.0 with `tree-sitter-matlab` 1.3.4 (both MIT, in the process, no program started). Why it was chosen and what was checked: `app_tree/notes/DOCTRINE.md` Part 4, exception 5.
- The legacy Perl parser, its key and its samples are in `app_tree/EXISTING_CODE.zip` and are reference only (Part 4, exception 6). `test_files/_DotStereo.m.vfc` is what the old parser wrote for the sample.
- The environment is `app_tree/env`, built from `app_tree/requirements.txt` (beside it). The Python must be 3.11 or newer.

## How a MATLAB file is drawn (the layout of this build; Luis has not ruled on it yet, say what to change)
- `function ... end`, `classdef`, `properties`, `methods`, `events`, `enumeration`, `spmd`: input and end. A function with no `end` has an end row that holds nothing.
- `for`, `parfor`, `while`: loop and lend.
- `if / elseif / else`, `try / catch`: branch, an empty first path, a path for each part, bend. `switch`: branch, a path for each `case` and `otherwise` (no empty first path), bend.
- `import`, `clear`, `tic`, `toc`, `hold on`, `hold off`: event. `disp`, `fprintf`, `display`: output. A call of a function the file declares, on a line of its own: process. Everything else: set.
- A comment alone on a line: a set row with the comment. A trailing `%` comment: the comment of its row. A `%{ ... %}` block: generic rows in a box.
- A statement over several lines with no body (a matrix, a `...` continuation): a box. A long matrix of brackets: a branch per opening bracket.
- Runs of two or more set or process rows are packed into an inline box by default (`--no-combine` switches it off).

## What was NOT tested in 0.0.2
- Windows and macOS runs (the wheels exist; only Linux was run), the real Tk windows, Zygote's Run button, and VFlow opening the flow files.
- Python 3.10 (the parser stops with one plain sentence; unit-tested, not run).
- Any MATLAB file but `DotStereo.m`.

FROM Primary (Parser_MATLAB_Zide) FOR VFlow

# Things to add to VFlow (dictated by Luis, 2026-12-12)

Status: READY for VFlow. Nothing here is built.

1. HOVER on a flow row shows its flow number and its code line.
   Hover over a line of flow code and see: the flow row number, and the line
   of the actual source code that row came from.
   Why: the Problems panel said "row 142 line 12" and Luis could not tell
   what either number meant. He found by hand that 142 was the flow row
   (flow file line), and still did not know the source line.
   He had asked for a right-click or hover like this before.

2. PROBLEMS panel says the same information as the hover, up front.
   Each problem reads: "Flow number X, code line Y: <error>".
   Today it shows only "row N" and "line M", with no hint what they mean.
   Example seen: row 142 line 12, row 142 line 15 (paren not closed within
   the function), row 170 line 1 (string never closed).
   Wanted: flow number and source code line first, so the problem can be found.

3. ERROR lines inside a highlighted box need their own highlight.
   When a box (inline box) is clicked, all its lines are highlighted. An error
   line inside it gets lost in that highlight. Wanted: the error line (one or
   two) gets a contrasting background (for example white) with the error color
   on the text, so it stands out while the whole box is highlighted.

4. PROBLEMS "line 12" is the twelfth object inside the big inline box
   (flow row 142), not a source line. Luis found the real error at source
   line 159 in MATLAB. The panel must show the real source line, not the
   position inside the box. The panel text should not give the in-box number
   as a line number at all.

5. DESIGN NOTE (not a build request): variant questions.
   VFlow currently asks which variant a dropped file is (regular Python,
   MicroPython, other; Arduino C, C++, ANSI C). Luis wants the parser to
   detect the variant from the file content, so VFlow does not have to ask.
   Rule: one match is picked automatically. Two matches, or none, and the
   user is asked. Discuss with Luis before building anything.

# Context, not for VFlow
The false-looking transpose errors came from errors in DotStereo.m itself,
which Luis is fixing. The parser pin about a moved quote is dropped for now.

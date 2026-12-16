# app
The source of Parser_MATLAB_Zide. Entry file: `parse_MATLAB.py` (`python app\parse_MATLAB.py <file.m>`). `main.py` is Zygote's placeholder: nothing reads it, and it can be deleted.

The harness (language-free, from the parser stem cell): Combine, Console, EnvPanel, ExtensionPanel, FlowFile, Install, InstallPanel, Language, Needs, OpenFile, Progress, ProjectEnv, Stamp, WindowPlace. Never edit them for a language (only `FOLDER` in `Language.py` names the language folder).
The language layer (MATLAB):
- `MatTree.py` - tree-sitter with the tree-sitter-matlab grammar, in this process (`Parser.parse` only): the tree of the text, the line where each node begins and ends, the header, the body and the `end` of a block.
- `MatScan.py` - the comments, read from the comment nodes of the tree: trailing, standalone, `%{ %}` blocks.
- `MatNormal.py` - the normalization gate: one statement to a line, found with the tree, checked so that only white space changes.
- `MatToFlow.py` - the one walk: tree + scan -> rows. The table of words that give a row its kind is at the top.
- `FlowToMat.py` - rows -> MATLAB again (the check, and what VFlow's Export must match).
- `RoundTrip.py` - the check: the lines of the export and the source, then the tree the library reads in both. No formatter, no process.
Needs (read from `app_tree\dependencies.json`): the pip packages `tree-sitter==0.27.0` and `tree-sitter-matlab==1.3.4` (both MIT).

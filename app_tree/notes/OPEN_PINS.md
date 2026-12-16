# Open pins

One line per open item, each starting with "- " at the left edge (Zygote counts those lines). Test findings and design decisions go here; the chatbot reads this file first.

- Adjust the kind mappings later (Luis, 2026-12-12): the words that make an event (import, clear, tic, toc, hold), an output (disp, fprintf, display) and a process (a call of a function the file declares) are ONE table at the top of app/MatToFlow.py.
- Decide whether addpath and figure(n) are events: the old key listed them as events, this build writes them as set rows.
- More real .m samples from Luis (classdef, switch, try, parfor, matrices, continuations): only DotStereo.m is his; the other forms are tested with short files written for the tests.

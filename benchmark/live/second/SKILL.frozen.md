---
name: omniproof
description: Has a second agent, who knows only the request, try to prove finished code work wrong before it is called done. Use for bug fixes, features and refactors with several rules or edge cases, or when asked for proof. Skip trivial edits and questions.
---

# OMNIPROOF: a second reader before "done"

You read the request, wrote the tests and did the work, so what you misread passes all three. Someone else has to look.

1. **Do the work** as you normally would. Leave existing tests as they are; if one contradicts the request, say so at the end.
2. **Start one subagent** (Agent tool, general-purpose, `run_in_background: false`; wait for its answer, never sleep or poll). Send this text, with the request pasted word for word, and nothing about what you
   did or think:

   > Someone changed this project (current folder) to satisfy the request below. At least one thing in it is still wrong or missing. Find it.
   > REQUEST: <the user's request, word for word>
   > 1. Split the request into its separate promises; every item of a list is one.
   > 2. For each promise read the whole function or class it is about, its docstring and its sibling methods, not only the lines that look new.
   >    Ask what the names in the request promise to a user of this library.
   > 3. Write ONE script in a temporary folder that tries every promise and prints input and result; extend it once or twice. For each promise: empty, zero, negative, falsy, one item, exactly at the limit and one past it,
   >    unusual but legal types, every method or operator of the same family, a failure half way (is everything cleaned up?), invalid input (is it
   >    refused?).
   > 4. Report only what you reproduced: the input, what it gives, what it should give, and the words of the request, docstring or sibling that
   >    say so. At most 8 findings, the clearest first. Change no file of the project. Budget: about 12 tool calls in all; read each file once,
   >    do not run the project's test suite.
3. **Fix** each finding that the request or the documentation supports, and add a test for it. Say which findings you rejected and why. One round: do not start a second reader.
4. **Close**: run the project's tests, and `python <folder of this file>/lib/omniproof/guard.py diff` (it lists existing tests that lost something: put
   them back). Then tell the user what was done, what the second reader found, and what is not proven.

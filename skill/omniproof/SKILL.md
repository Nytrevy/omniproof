---
name: omniproof
description: Settles what "done" means before code is written - shows the user the names and examples it is about to build, gets them corrected in one short message, turns them into tests. Use for features, bug fixes and behaviour changes in code, or when the user asks for proof that work is done. Skip typos, questions and edits with one obvious outcome.
---

# OMNIPROOF: agree on examples, then build

Most work that comes back wrong was built well from a wrong guess. Find the guesses while they cost one message.

1. **Read** the request, the code it touches, its sibling functions and their tests. Edit nothing yet.
2. **Send the user one message**, before the first edit. They should be able to answer it in a minute: at most 150 words, no explanations.
   - **Names:** the signature of each public function, parameter (keyword-only? default?) or exception you add or change.
   - **Examples:** at most 8 numbered lines `call -> result`, only guesses: results that the request does not state and that another reader could expect to
     differ. Look at the values the request names, empty, zero, `None`, exactly at the limit, invalid input (which error?), and sibling functions
     or options (do they change too?).
   - Close with: "Which lines are wrong, and what did I leave out?"
3. **Build it.** Each agreed or corrected line becomes a test. "Your call" means your line stands. Write again only if an answer contradicts the code.
4. **Leave existing tests as they are.** If one contradicts the request, ask before you change it.
5. **Close:** run the project's tests, then list each line with the test that proves it, and separately what you assumed without an answer.

If nobody can answer, use your lines, and put them under "assumed" at the end.

**Proof mode**, only when the user asks for proof or a record, or being wrong is expensive (money, security): follow [reference/proof.md](reference/proof.md).

# Style

Rules for the manuscript in `draft/`, independent of its subject.
[STYLE-project.md](STYLE-project.md) adds this manuscript's rules and wins on conflict; [STYLE-examples.md](STYLE-examples.md) gives a bad → good pair for every rule, keyed by its ID.
Models: [Kerodon](https://kerodon.net/), [the Stacks Project](https://stacks.math.columbia.edu/tag/0013) and the parts of the draft listed in [STYLE-examples.md](STYLE-examples.md).

These rules correct how AI agents write by default: long blocks of prose, coined words, few symbols, merged statements, and a story that evokes a proof instead of giving it.
Advice written for human mathematicians (more English, more motivation, varied wording, omitted routine steps) pushes the wrong way and is not adopted.
Rigor is enforced by referees, not by this file; notes, SemanTeX and workflow are governed elsewhere.

The rules are defaults for judgement, not laws.
Their aim is to focus a busy reader on what matters: the important notions, the results, and the decisive steps.
Over-splitting defeats that aim as surely as merging: a string of one-line results, or a definition for every temporary artifact, hides what matters among what does not.
Break a rule when doing so clearly serves the reader.
Shorter is not simpler: the goal is simpler mathematics, never fewer pages for their own sake.
Length is a diagnostic, not the objective: watch it, and make sure every increase buys clarity or rigor worth its pages.

## The target

A finished chapter passes these checks.
- Every result is one semantic unit, as punchy as the mathematics allows, about objects defined before it.
- Every important notion, construction, reused hypothesis and convention has its own labelled unit just before its first use; temporary artifacts stay in their proofs.
- Formulas, displays, lists and diagrams carry the content; prose connects them.
- Every proof shows its logical skeleton and justifies each step by one citation, displayed computation or construction.
- Every word and symbol has one meaning, declared once, in the literature's sense where one exists.
- Results follow the most meaningful linearization of their dependencies, and each chapter opens with its results.

Write in two passes. V1 is the skeleton: units, statements and proofs, without fluff. V2 adds flesh: highlights, short connective sentences, remarks that show the view. Neither pass changes the mathematics.

## Growing the rules

- **M1. Turn each recurring correction into a rule, with permission.** When the owner corrects a passage, fix it, then ask whether the correction generalizes. If it does, propose the exact wording, the target file, its bad → good pair and the rule it sharpens or replaces; write nothing until the owner says yes.
- **M2. Pick the file by one test.** A rule that would hold in a paper on another subject belongs here; one naming this manuscript's objects, symbols, words or environments belongs in `STYLE-project.md`; every rule's example belongs in `STYLE-examples.md`.
- **M3. Sharpen before adding.** A rule is a bold imperative plus at most two sentences, pushes against a real default of AI writers, and lets a referee point at a violating sentence. Merge overlapping rules, keep IDs stable and never reuse a retired one.

## U. Units

- **U1. Merge for punch, split for focus.** Keep clauses in one result when they concern one notion, follow from one idea, or are the faces of one named theorem. Split when they concern different objects, when a highlight is buried among other clauses, or when a "Moreover" clause is unrelated to the rest.
- **U2. Declare inside a statement; never define there.** Fixing variables and stating hypotheses inline is fine, and a hypothesis used once needs no name. No unit other than a result's proof may cite the result to reach a term, notation or hypothesis made inside it; anything reused needs its own unit.
- **U3. Offload setup into labelled units.** Data, a reused hypothesis package or a standing convention goes in its own unit that later statements `\use`, never in an unlabelled "Throughout" paragraph. Name a package once, then write the name.
- **U4. One definition, one notion.** A definition introduces one notion with its immediate companions (its dual, its parts); unrelated terms get their own labels.
- **U5. Definitions, notations and constructions assert nothing.** A "so", "hence", "Moreover" or citation justifying a fact inside one marks a lemma to extract.
- **U6. Construct first when you can.** When existence and properties are best proved together, follow the result with a short definition ("the unique $f$ of `\use{…}` is denoted …") and cite that definition afterwards.
- **U7. Keep everything but the claim out of a statement.** Justifications, "Equivalently" restatements, asides and degenerate-case conventions go in the proof, a corollary, a remark or a convention.
- **U8. Title a result by what it says.** A merged result is titled by its unifying notion; a title that must list unrelated topics signals a split. Keep the title when only the proof changes.
- **U9. Name the map in an equivalence.** Prefer "the map $\phi\colon A\to B$ induced by … is an equivalence" to "there is a canonical equivalence $A\simeq B$"; when the map only emerges from the proof, name it right after, as in U6.
- **U10. A remark is a window, never a step.** No definition, construction or proof outside a remark relies on a remark. If a later unit needs what a remark says, that content becomes a lemma, proposition, definition or construction.
- **U11. Put a reusable fact in the statement.** If a proof opens with a general fact that later units need again, that fact becomes a clause of the statement, not the proof's first sentence.

## F. Formality

- **F1. Be extremely formal and explicit.** Replace vague prose with objects named by precise notation, formulas, quantifiers and hypotheses. Never describe in words a step you can write with symbols.
- **F2. Write the relation, not an adjective or a participle.** "Compatible", "retains", "carries", "lands in", "misses" and "whole" become the equation or membership they abbreviate: $H|_{E\times\partial C}=G$, $\mathrm{pr}\circ\Phi=\mathrm{pr}$, $F\in R$, $Z\cap S=\varnothing$.
- **F3. Never coin a word.** Use the established term or the formula; a new notion gets a definition before its first use. Never cite a technique by a nickname (cite the lemma) and never rotate synonyms.
- **F4. Read a noun stack as a missing definition.** A noun under several modifiers usually names an object that deserves a symbol or a defined term.
- **F5. Scope symbols like a program.** A quantified variable lives in its sentence; "Let" opens a scope lasting to the end of the smallest enclosing unit. Each symbol is declared once with its type before use and has one meaning per scope.
- **F6. Quantify in prose as in formulas.** A variable's binder and range come before its first use, in logical order: "For every $1\le i\le n$, $x_i>0$", never "$x_i>0$ for every $i$". Write "every" or "each" and "some" or "there exists", never "any", and keep $\forall$ and $\exists$ inside formulas.
- **F8. Delete intensifiers, ease-words and metaphors.** Literally, precisely (except "exactly when"), verbatim, honest, genuinely, strictly (unless a weak notion is in play), directly, immediately, automatically, simply, clearly; engine, pipeline, package, building block, install, tool. "Standard" needs a citation.

## L. Layout

- **L1. Break up walls of text.** A paragraph is one semantic unit, punctuated by `enumerate`s, displays, `tikzcd` diagrams and figures. A case analysis or a list of data is an `enumerate`, one item per case.
- **L2. Display what is hard to read inline.** Display a formula with two arrows, a double subscript or more than a third of a line; write each map with domain, codomain and formula. Number a display cited later.
- **L3. Draw the key diagrams.** Use `tikzcd`, with labelled maps, to focus the reader on the core square, lifting problem or universal property of an argument; draw nothing decorative.
- **L4. One claim per sentence.** Link claims with "If … then", "By X," and "Hence"; never chain them with participles (", giving", ", making", ", yielding").
- **L5. Parentheses hold references and type tags only.** A parenthetical containing a verb, "so", "hence" or "where" becomes a sentence.
- **L6. Make displays part of sentences.** Punctuate them, and end the lead-in with the noun the display introduces ("giving the equivalences", not "giving"). Never stack two displays; break long ones at mathematical boundaries and never shrink to fit.
- **L7. Lay out the source like code.** One sentence per line; indent environments, items and multi-line displays by nesting depth; align `&` in arrays and diagrams.

## R. Proofs

- **R1. Show the logical skeleton.** Declare, then conclude: "Let $x\in A$. … Hence $x\in B$." An induction states its claim, base case, hypothesis and step; a contradiction states its assumption.
- **R2. Head each step by one output.** A proof with several steps is an `enumerate` or a run of headed steps, each heading naming the single fact it proves.
- **R3. Signal intent; never narrate.** Open a long proof with its goal or reduction, and sprinkle "We show that" and "It remains to show". Delete failed routes and denials of tools nobody expected ("without invoking …").
- **R4. Extract what abstracts or recurs.** Lift a notion or a step out of a proof when it abstracts the argument or is reused; similar steps in several proofs become one parametrized lemma. A temporary artifact of one proof stays in that proof, as a headed step, unless it is a highlight or a second unit uses it.
- **R5. Never let prose stand in for an argument.** Each step is a citation, a displayed computation or an explicit construction; "similarly", "easy" and "the same argument" are not.
- **R6. Cite statements, never proofs.** A step needed elsewhere becomes its own labelled result.
- **R8. Write a recurring argument once, parametrized.** When the same verification or construction appears twice, state it once with parameters and cite it; special cases follow by substitution. A display asserting "these are specializations" marks a duplicate.
- **R9. Write "symmetric" only for a proved symmetry.** State a mirror case by citing the duality that produces it, never by "symmetrically" or "(or reverse)" when the case needs a different lemma.
- **R10. Never rebind a statement's variables in its proof.** Inside a proof, a letter of the statement keeps its meaning; a step that needs fresh objects gets fresh letters or becomes a lemma.

## C. Citations

- **C1. Cite; never reinvent the wheel.** Use a published result at its exact locator instead of reproving it, textbook facts included; reprove only when our theory gives a particularly interesting new argument.
- **C2. Restate a cited result once, in our notation.** Give it its own environment with the citation in its title and use that unit as the premise; never rely on a catch-all block of "standard facts".

## N. Notation

- **N1. Make notation lego-like, within memory.** Build symbols from decodable parts, each sub- or superscript meaning one thing everywhere, while keeping the number of decorations small enough to read at a glance. Name a sub-expression only when it recurs, about three times, in its scope.
- **N2. Mirror parallel theories.** Counterpart objects get counterpart symbols.
- **N3. Drop decorations the context determines.** When the reading is forced, omit the index; otherwise write the domain as a subscript and the codomain as a superscript.
- **N4. Keep the literature's word and qualify your variant.** Never change the meaning of an established term; prefer descriptive names to eponyms.
- **N5. Keep single letters local.** A notion reused across a section gets a word root with decodable slots, never a single letter; single letters live within one statement or proof, except a short exported list. Choose local letters by convention ($f,g$ for maps, $i,j,k,n$ for integers).
- **N6. One letter, one kind of object per chapter.** A letter with a book-wide meaning never takes a local one, and two objects never share a letter in different fonts. A chapter fixes its reserved letters in its opening or first notation unit.
- **N7. Carry a choice in the symbol when it outlives its unit.** When a choice made in one unit is used in later units, the symbol carries it, or the text proves that the result does not depend on it. Inside one argument, such as "for every $\varepsilon$ there is $\delta$", the usual local convention suffices.
- **N8. Name each object and each operation once.** Never define a symbol twice, never give one map two names, and never let a notation unit restate data defined inside a lemma.

## O. Organization

- **O1. Order by dependency, beautifully.** Each result follows its premises; among the linearizations of the dependency graph, choose the one that reads best and groups by theme.
- **O2. Open each chapter with its highlights.** Three to six sentences, each naming one principal result by `\mention`, in symbols; never a tour of sections or a list of techniques.
- **O3. Cut the fluff (V1).** Delete a sentence if removing it changes neither the mathematics nor essential navigation. Delete historical artifacts too: counterexamples to demoted claims, and remarks that a fresh reader would find unrelated.
- **O4. Add flesh (V2).** Between results, add a sentence saying what comes next and why; add a remark or example where it shows the view. Flesh connects stated results and never replaces a proof.
- **O5. One statement, one label.** Never restate a result of the manuscript under a new label; cite the original.
- **O6. Announce every uncited result in its chapter's opening.** A result nothing cites is a highlight, so the opening says what it shows; one that cannot be announced is a candidate for notes.

## D. Design

- **D1. Keep both sides of A = B natural.** Define each side simply in its own world (geometric, algebraic); a model used to compare them is a lemma, never part of a definition.
- **D2. Put nothing conditional in the manuscript.** Every claim is proved; an unproved claim is a `conjecture` or an open question.
- **D3. Polish changes presentation, never mathematics.** Wording, order, units and notation may change; hypotheses, conclusions and their strength may not.

Retired: F7 (merged into F6), R7.

# Principles of the manuscript

Standing rules for the mathematics. Task briefs and referee prompts point here instead of restating them. Paste this file into context-free prompts.

## 1. Endpoints

The manuscript proves the Moduli Theorem `\mention{thm:cmod-compact-moduli}` by the most elegant route, a "proof from the book". It stops for the view at highlights that earn their lines (§6). The following endpoints may be strengthened, never weakened:
- compact moduli `\mention{thm:cmod-compact-moduli}` and escape moduli `\mention{thm:emod-escape-moduli}`;
- the geometric Gray tensor and its nerve theorem `\mention{thm:gnerve-monoidal-nerve}`;
- one-step Segalification and its exact locus `\mention{thm:actnec-necklace}` and `\mention{thm:actnec-exact-locus}`. The exact locus is the selling point; the one-step formula on 1-discrete shapes is a corollary;
- one-step univalent completion `\mention{thm:unival-localization-formula}`;
- strictness `\mention{thm:pcpd-strictness}` and rigidity `\mention{thm:pcpd-all-dim-rigidity}`.

Before writing about an endpoint, read it with `semantex get`.

## 2. Geometry first

- Pasting diagrams are literal PL substratifications, and Past and Past+ are bisimplicial sets of them.
- A geometric object stays geometric. A colimit or free-fibration *definition* counts as algebraic and is rejected; a *proved* colimit identity is fine.
- Constructions must be canonical, not one arbitrary choice that happens to work.
- Volume 2 develops higher category theory intrinsically from pasting diagrams, without presupposing an earlier model.

## 3. Model-free, and honest about it

- Prefer statements about ∞-categories to computations in a model (complete Segal spaces, Θ_n-spaces, quasi-categories, Steiner complexes).
- Model-specific arguments belong only in explicit comparisons with the literature, and the text says where it depends on a model.

## 4. Build on the literature

- Cite a known result by its exact theorem number; never restate and reprove it. The exception is a genuinely more interesting new proof.
- An adaptation that changes hypotheses may keep its proof, but names its prototype.
- The appendix is a literature anchor only: restatements in our notation, with any adjustment our application needs, stated and justified. Never use it to hide technical results.

## 5. Simpler is not shorter

- "Simpler" means more conceptual, more canonical, closer to a proof from the book.
- Length is a diagnostic, not the objective. Watch it, and make sure every increase buys clarity or rigor worth its pages.
- Report page deltas against forecasts.

## 6. Highlights earn their lines

- Volume 1 is a thorough exploration: add cheap, natural results so the obvious questions are answered.
- Defer only heavy machinery to Volume 2.
- Before proposing a highlight, list the overlapping draft results and state its line cost.

## 7. Rigor

- Unproven means a conjecture environment.
- The finder of an idea never verifies it. One independent referee, preferably from another vendor, checks each new proof line by line, adversarially.
- A model's "verified" is a claim until a referee report exists.

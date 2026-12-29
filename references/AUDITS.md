# Audits

An audit records errors that were found in a paper while the manuscript was being written. It lives in `KEY/audit/audit.tex`, where `KEY` is the bibliography key of the paper. It names the version that was read, lists the results concerned with a verdict and a reason, and gives counterexamples as labelled units. A cited paper has an audit only if we found an error that is more than a slip; that a paper has none does not mean that it was checked.

AI models did the checking, and no person has verified it. An audit classifies problems. It repairs one only where we know a short argument, and says so. Where the manuscript needed a result and proves it in another way, the audit points to the place. Any standalone audit PDF can be built with `make pdf SOURCE=references/KEY/audit/audit.tex`.

## Verdicts

Each result is judged as it is stated in the version named in the audit. A statement that fails only through a slip is judged with the slip corrected, and the slip is named.

| Verdict | Meaning |
| --- | --- |
| disproved | A counterexample to the statement is given, or the statement implies one that has a counterexample. |
| inconsistent | The statement depends on a definition that, as printed, does not define what the text uses, or on a construction that does not exist as described. This does not say that the intended result is false. |
| argument broken | The proof has a step that fails or is missing, or it uses a result with this verdict or a worse one. The statement itself is not refuted. |
| caveat | A small slip with an evident correction, or a statement that holds once such a slip elsewhere, which is named, is corrected. |
| not settled | We could not decide. |
| open question | The paper states a conjecture or a problem. This is not a judgement. |
| likely true | We found no problem. This is not a proof. |

### Lean formalization column

For the four Ayala--Francis papers (`AFT17`, `AFT16`, `AFR18b`, `AF18`), each audit carries a second column comparing each unit against the public Lean 4 library [`formal-math-library/quantum-topology`](https://github.com/formal-math-library/quantum-topology/tree/4934c65b) (commit `4934c65b`).

| Lean status | Meaning |
| --- | --- |
| formalized faithfully | Lean proves the statement under essentially the same definitions and proof strategy (no `sorry`). |
| fixed statement | Lean changes the definitions or hypotheses to obtain a provable variant (no `sorry`); the reason column states what changed. |
| fixed proof | Lean proves essentially the same statement under the same definitions, using a different proof (no `sorry`). |
| disproved in Lean | Lean proves a counterexample to the printed statement (no `sorry`). |
| non-formalized | Not formalized in commit `4934c65b`. |

## Rejected foundations

The manuscript builds on other foundations. Being on this list does not mean that a work is wrong as a whole: each audit names the results in which an error was found.

- [AFT17](AFT17/audit/audit.tex): Ayala, Francis and Tanaka, *Local structures on stratified spaces*
- [AFT16](AFT16/audit/audit.tex): Ayala, Francis and Tanaka, *Factorization homology of stratified spaces*
- [AFR18b](AFR18b/audit/audit.tex): Ayala, Francis and Rozenblyum, *A stratified homotopy hypothesis*
- [AF18](AF18/audit/audit.tex): Ayala and Francis, *Flagged higher categories*
- [Dor18](Dor18/audit/audit.tex): Dorn, *Associative n-categories*
- [DD21](DD21/audit/audit.tex): Dorn and Douglas, *Framed combinatorial topology*
- [DD22](DD22/audit/audit.tex): Dorn and Douglas, *Manifold diagrams and tame tangles*
- [Hei23](Hei23/audit/audit.tex): Heidemann, *Framed combinatorial topology with labels in ∞-categories*
- [Hei24](Hei24/audit/audit.tex): Heidemann, *Manifold diagrams for higher categories*

These works were read unit by unit. The table `verdicts.csv` next to each audit lists every numbered unit together with selected unnumbered mathematical statements. Its column `because` names the units from which a verdict is inherited, `counterexample` gives labels, and `refereed` says whether the unit was examined again in a separate AI session, often by the same model.

## Results we cite

The manuscript cites results of these works. The audits concern only the results that they list.

- [BSP21](BSP21/audit/audit.tex): Barwick and Schommer-Pries, *On the unicity of the theory of higher categories*
- [Cam22](Cam22/audit/audit.tex): Campion, *Cubes are dense in $(\infty,\infty)$-categories*
- [Cam23b](Cam23b/audit/audit.tex): Campion, *The Gray tensor product of $(\infty,n)$-categories*
- [Cam23c](Cam23c/audit/audit.tex): Campion, *An $(\infty,n)$-categorical pasting theorem*
- [CH21](CH21/audit/audit.tex): Chu and Haugseng, *Homotopy-coherent algebra via Segal conditions*
- [Cha26](Cha26/audit/audit.tex): Chanavat, *A strengthened $(\infty,n)$-categorical pasting theorem*
- [GH15](GH15/audit/audit.tex): Gepner and Haugseng, *Enriched ∞-categories via non-symmetric ∞-operads*
- [Had24](Had24/audit/audit.tex): Hadzihasanovic, *Combinatorics of higher-categorical diagrams*
- [Hau17](Hau17/audit/audit.tex): Haugseng, *On the equivalence between Θₙ-spaces and iterated Segal spaces*
- [Lur09](Lur09/audit/audit.tex): Lurie, *Higher topos theory*

The files [FN62/audit/strata-configurations.tex](FN62/audit/strata-configurations.tex) and [CJY03/audit/sphere-loops.tex](CJY03/audit/sphere-loops.tex) are short source-application notes for results used in the manuscript rather than error audits.

## Reporting a mistake

If an audit is wrong, unfair or out of date, please open an issue at <https://github.com/pbustillo05/molecules/issues> with the key of the paper, the number of the result and what is mistaken. Authors of the papers are especially welcome to do so. A verdict that turns out to be wrong will be corrected.

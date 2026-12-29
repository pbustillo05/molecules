# Style examples

One bad → good pair for every rule of [STYLE.md](STYLE.md) and [STYLE-project.md](STYLE-project.md), keyed by rule ID. Add or change an entry only with the owner's approval.
Bad passages are quoted from the draft by label; good passages show presentation only and are not checked mathematics.

## Models

- [Kerodon](https://kerodon.net/) and [the Stacks Project](https://stacks.math.columbia.edu/) for units, references and layout.
- Inside the draft, Part I (`\mention{chap:cells}`, `\mention{chap:nerve-theorem}`) and `\mention{not:cdict-scalar-category}` placed before `\mention{thm:cdict-free-en}`.

When these rules were written, Parts II–IV of an earlier draft had longer statements, fewer displays and diagrams, and more references per sentence than Part I, Kerodon and Stacks.
The bad passages below come from drafts of this manuscript. Many have since been rewritten, and some of their labels no longer exist.

## U. Units

- **U1.** Where the line falls in Part I.
  - Keep as one unit: `\mention{prop:cells-ofs}` (one notion, a factorization system, with its standard properties); `\mention{thm:mola-descent}` (one principle and its named instances, profiles, composition and identities); `\mention{thm:opmol-gray-molecules}` (one operation on parallel inputs); `\mention{thm:pcpd-strictness}` (a named theorem with two faces of one notion); `\mention{prop:mola-groupoid-euler}` (a three-line chain, each clause implying the next).
  - Keep, trim the tail: `\mention{thm:nerve-algebraic}`; monadicity, density and univalence are the theorem, while the bar resolutions and the non-monadicity of $U_n$ in (iii) become a corollary.
  - Split: `\mention{lem:pcpd-gaunt-truncation}` (three objects: $\Catn{n}$, pasting computads, strict polygraphs; (iii) is "free strict polygraphs are gaunt"); `\mention{cor:cpd-free-factorization}` (the slice equivalence $(\Cpd_n)_{/X}\simeq(\Catn{n})^{\Inert}_{/\Free X}$ is a highlight buried in a corollary, beside a stray "Moreover" on face inclusions); `\mention{prop:pcpd-pasting-subcomputads}` ((iii), no higher scalars, deserves its own proposition); `\mention{lem:mola-boundary-supports}` ((3), atoms are essentially small and completely compact, is unrelated to (1)–(2)); `\mention{lem:actnec-zigzag-extension}` (defines two kinds of diagrams, then makes three unrelated claims).
  - Borderline: `\mention{prop:cells-basic}`; (G3)–(G6) are a homogeneous toolbox, while (G1) truncations and (G2) globular sums carry their own setup and could stand alone.
  - Parts II–IV, split: `\mention{thm:ggray-positionings-contractible}` (52 lines; dependents cite clauses (1), (2)–(3), (3) and (4) separately).
- **U2.** Bad: `\mention{lem:emod-cluster-shrinking}`, "Call a slicing partition $P$ … \emph{cluster-admissible} … Let $\ArrCl{n}{a}{k,\mathrm{adm}}\subseteq\ArrCl{n}{a}{k}$ be the subfunctor …", then later units cite the lemma to use the notion. Good: `def:emod-cluster-admissible` defines the partitions and the subfunctor; the lemma says "$\ArrCl{n}{a}{k}$ and $\ArrCl{n}{a}{k,\mathrm{adm}}$ are levelwise Kan." Fine: "Let $f\colon X\to Y$ be a PL map with $f^{-1}(y)$ compact for every $y\in Y$. Then …", a hypothesis used once.
- **U3.** Bad: "let $P$ be a nonempty compact convex polytope with one unmarked stratum", 37 times; the gray-nerve opening paragraph fixing sup norms, $D_R$, $y_{\le q}$, $L\cdot F$, $\Past^+_{\rm tame}$ and the orientation. Good: "Let $P$ be a parameter polytope (`\use{def:flfam-flagged-families}`)."; `not:gnerve-boxes` and `conv:gnerve-orientation`, cited by each result that uses them.
- **U4.** Bad: `\mention{def:unival-folded-sheets}` introduces charts $\Chart_{k,c}(A)$, folded maps $\mathbb F^+_1$, folded sheets $\mathbb F_S(A)$ and the reading presheaf in one definition. Good: four definitions, each with its own label.
- **U5.** Bad: `\mention{def:unival-folded-sheets}`(4) ends "Moreover: (i) … preserves …; (ii) … is a left fibration; (iii) $\Read(X)\simeq\colim\dots$", with six citations; `\mention{def:exit-grid-diagrams}` ends "so every geometric globe is a grid diagram". Good: `lem:unival-read-invariance` and `cor:exit-globes-are-grids`.
- **U6.** Bad: `\mention{prop:actnec-functorial-cancel}`, "there exists a functor $\operatorname{Cancel}_m\colon\Mol_m^+\to\Mol_{m+1}^+$ such that (1)–(4)", later cited as "the functor". Good: `con:actnec-cancel` defines $\operatorname{Cancel}_m$ on generators, then a proposition proves its properties. Also good, when existence needs the properties: keep the proposition and add "\begin{definition} The functor of `\use{prop:actnec-functorial-cancel}` is denoted $\operatorname{Cancel}_m$. \end{definition}", which later units cite.
- **U7.** Bad: `\mention{thm:cmod-cone}` follows its display with "Equivalently, … the square … is cartesian; … this implies that every face $d_0$ … is cofree. For $k=0$, the inverse … is the \emph{geometric cone}". Good: the theorem is the display $(\partial,d_0)\colon\Gen_n(\ArrayR{n}_k)\xrightarrow{\simeq}\partial\PastR{n}_k\times_{\partial\PastR{n}_{k-1}}\PastR{n}_{k-1}$; then `cor:cmod-d0-cofree`, `def:cmod-geometric-cone`, `conv:cmod-degree-minus-one`.
- **U8.** Bad: `\mention{prop:unival-atom-limit}`, "Pullback closure, one-dimensional classification, and non-globular $k$-atom limit". Good: "Folded one-dimensional maps classify sign words" and "Atom limits detect equivalences".
- **U9.** Bad: `\mention{cor:suprec-uchain-truncation}`, "there is a canonical equivalence $(\UChain{n}{\bullet})_{\leq m}\simeq\UChain{m}{\bullet}$ …". Good: "The map $\tau\colon(\UChain{n}{\bullet})_{\leq m}\to\UChain{m}{\bullet}$ adjoint to … is an equivalence."
- **U10.** Bad: `\mention{rem:actnec-duality-plus}` is cited as a premise by about seven units; `\mention{rem:ggray-positivity-motivation}` proves an "if and only if". Good: `lem:actnec-duality-plus` and `prop:ggray-tp-characterization`, each a statement with its proof. Fine: a remark that shows the view and that no later unit cites.
- **U11.** Bad: `\mention{lem:cdict-free-orbits}` proves "$M_{hG}\to M/G$ is an equivalence", and its proof begins "By the hypothesis, $M\to M/G$ is a principal $G$-bundle", a fact later units need. Good: clause (i), $M\to M/G$ is a $G$-covering; clause (ii), the equivalence.

## F. Formality

- **F1.** Bad (gray-nerve): "the coordinatewise dyadic zooms … destroy uniform tameness; replacing them by a pushed-out stack of constant-aspect-ratio $\lambda$-shells …". Good: "$\Zoom_{\rm shell}(E_{\rm in},E_{\rm out},w)$ has slope bound $\max\{\lambda\Lambda_{\rm in}(1+16/\eta)+16/\eta,\ \lambda\Lambda_{\rm out}\}$ (`\use{prop:gnerve-shell-zoom}`)."
- **F2.** Bad (compact-moduli): "gives a compact-link whole row-$0$ chart retaining $q\in\Delta^p$". Good: "gives a row-$0$ chart $\varphi$ over $\Delta^p$, that is, $\mathrm{pr}_{\Delta^p}\circ\varphi=\mathrm{pr}_{\Delta^p}$."
- **F3.** Bad (nested-boxes): "Root-block clipping makes $\cR_{a,k}^{\mathrm{cl}}$ a strict $\cI_n$-functor compatible with chart transport". Good: "By `\use{lem:arrgen-evaluator}`(i), $\cR_{a,k}^{\mathrm{cl}}$ is a strict $\cI_n$-functor."
- **F4.** Bad (escape-moduli): "the unmarked literal outward normal collar continuation $\widehat{F_m}$"; "compact-link whole coordinate-flag row charts". Good: "$\widehat{F_m}=\operatorname{ext}(F_m)$ (`\use{def:…}`)"; a defined row chart $\mathrm{RC}_d(E;x_0)$ with its parameters.
- **F5.** Bad: in `\mention{thm:ggray-positionings-contractible}`, $p$ is the projection and a simplicial degree, and $r$ is the arity and a pair index "$1\le d<r\le n$". Good: $\mathrm{pr}$ and $s$; $r$ and $j$.
- **F6.** Bad: "If any face is degenerate, then $\forall\,i$, $d_i x=x$."; "$f_i$ is a PL embedding over $B$ for $1\le i\le n$." Good: "If some face of $x$ is degenerate, then for every $i$, $d_ix=x$."; "For $1\le i\le n$, $f_i$ is a PL embedding over $B$." 
- **F8.** Bad: "and $R_n(\operatorname{Infl}_nD)=D$ holds literally"; "makes refinement an honest partial order"; "reuse the exact same normalization engine" (arrays-and-generation). Good: "and $R_n(\operatorname{Infl}_nD)=D$"; "makes refinement a partial order"; "`\use{prop:arrgen-avoidance-resolution}` applies to cluster arrays".

## L. Layout

- **L1.** Bad (compact-moduli): "every point satisfies one of: $T_1>a(q)$ (where …), $T_1\le a(q)\le r<1$ … (where …), $r=1$ (where …), or $r=T_1=a(q)=0$ (where …)", one sentence. Good: "Every point outside $\Omega_a^\circ$ lies in one of the following loci, on each of which $F_a(E)=\mathcal R_k(\pi_k^{\rm rad}(E))$:" then items (a)–(d), each with its formula displayed.
- **L2.** Bad (gray-nerve): "… with $\eta_0'=\min\{\tfrac1{16},\tfrac{\eta_0}{2\max_iM_i}\}\cdot\min_iM_i>0$ and …" inline. Good: "…, where \[\eta_0'=\min\Bigl\{\tfrac1{16},\tfrac{\eta_0}{2\max_iM_i}\Bigr\}\cdot\min_iM_i>0.\]"
- **L3.** Bad: the universal property on which a chapter turns, stated only in prose: "every map $A\to X$ extends uniquely along $i$ to $B$ whenever $X$ is local". Good: "For local $X$, every lifting problem
  `\begin{tikzcd} A \ar[r,"f"] \ar[d,hook,"i"'] & X \\ B \ar[ur,dashed,"\exists!\,\bar f"'] \end{tikzcd}` has a unique solution." Fine without a diagram: a routine square checked once in passing.
- **L4.** Bad (`\mention{prop:exit-exit-functor}`): "freely adjoining degeneracies in $b$ to $\pi_{m,b}$…, reflecting, and inverting the collar quasi-units gives left fibrations … whose classifiers, after taking opposites, assemble into $\mathcal E^{\op}$". Good: `con:exit-exit-functor` with steps (1) adjoin degeneracies, (2) reflect, (3) invert collar quasi-units, (4) take classifiers.
- **L5.** Bad (arrays-and-generation): "… and $\partial D_x$ (across T-junctions where partial $x_i$-separators meet a strong $x_j$-separator, simultaneous $(x_i,x_j)$-independence in `\use{…}`(i) supplies the two-sided $x_i$-product)." Good: "… and $\partial D_x$. Where a partial $x_i$-separator meets a strong $x_j$-separator, `\use{lem:arrgen-strong-overlay-admission}`(i) gives a product $F\times(c-\delta,c+\delta)_i$."
- **L6.** Bad: "…, giving" followed by a display. Good: "…, giving the equivalences" followed by the display.
- **L7.** Bad: a 400-character source line holding a sentence, an inline array and an item. Good:
  ```
  \begin{enumerate}
    \item
      $E|_{s=0}=E$;
    \item
      for every $s\in[0,1]$,
      \[
        \mathcal E|_s=E \quad\text{on } \textstyle\prod_i[-a_i,a_i].
      \]
  \end{enumerate}
  ```

## R. Proofs

- **R1.** Bad: "Restricting to fibres and applying the previous lemma fibrewise gives conicality." Good: "Let $b\in B$. By `\use{X}`, $F|_b$ is conical. Hence $F$ is fibrewise conical."
- **R2.** Bad (proof of `\mention{prop:gnerve-shell-zoom}`): "Step 2: unified shell homeomorphism $H_J$, $\PLStrat$ structure, and (2)." Good: "Step 2: $H_J$ is a PL homeomorphism." "Step 3: $\mathcal Z\in\PLStrat$." "Step 4: each $F_K$ is triangulated."
- **R3.** Bad (escape-moduli): "Before proving the right staircase bridge equivalence, we extract two standalone building blocks: cutoff collar installation …"; "the argument does not need gauntness". Good: "`\mention{lem:emod-cutoff-collar}` and `\mention{lem:emod-right-bridge-stage}` are the base case and inductive step of the proof of `\mention{thm:emod-right-bridge}`."; "It remains to show that $d_0$ is cofree."
- **R4.** Bad: `\mention{prop:gnerve-tame-collar-ramp}` redoes `\mention{lem:emod-collar-ramp-gluing}` with tameness added. Good: one `con:emod-collar-ramp` parametrized by the zoom, with a lemma "if the zoom is $\Lambda$-tame, the ramp is $\Lambda_W$-tame". Bad the other way: a `definition` for an auxiliary cover used in one step of one proof; keep it as "Let $\mathcal U$ be the cover …" inside that proof.
- **R5.** Bad (ehresmann): "the proof of (1) applies verbatim". Good: "Apply (1) to $q$ in place of $V(h,q)$; this gives (3)."
- **R6.** Bad: "by the argument in the proof of `\use{lem:X}`, $f$ is open". Good: extract that argument as `lem:Y`, then "By `\use{lem:Y}`, $f$ is open."
- **R8.** Bad: the box chart $e_r$ is built in `\mention{con:exit-collar-stretch}` and again in the proof of `\mention{lem:exit-staircase-normal-form}`; three recursive towers in `\mention{con:unival-radial-double-cone}` are instances of $\mathrm{DC}_m^{(s)}$. Good: `con:exit-box-chart` once; $J_L^{(d)}:=\mathrm{DC}_2^{(d-2)}(J_L^{(2)},\walkingid^*c_1)$.
- **R9.** Bad: "the case $b=0$ is symmetric" for the Gray product, which is not symmetric. Good: "the case of $\circ_j$ follows by applying [lemma] to $X^{\mathrm{op}_j}$".
- **R10.** Bad: Step 4 of the proof of `\mention{lem:emod-cut-lemma}` rebinds $X,Y,H,R,M,\varepsilon$ from the statement. Good: a lemma with its own letters, cited in Step 4.

## C. Citations

- **C1.** Bad: a page reproving that localizations of complete Segal spaces are computed by a fibrant replacement. Good: `src:` theorem "\cite[text={Theorem …}, label={…}]{Rez00}" and one line using it.
- **C2.** Bad: `\mention{def:unival-folded-sheets}`(4) cites JT07 and Lur09 six times inside a definition. Good: before the chapter's first use, `\begin{theorem}[{\cite[text={Proposition …}]{JT07}}]` restated in our notation, then `\use` of that unit.

## N. Notation

- **N1.** Bad: "let $L=\Link_Y(X)$" for one formula. Good: $\Link_Y(X)$ in place. Bad the other way: a functor that carries four decorations where the context determines three.
- **N2.** Bad: an ad hoc letter for the geometric counterpart of $\Atom_n$. Good: $\Mol_n\leftrightarrow\PastR{n}$, $\Atom_n\leftrightarrow\AtomR{n}$.
- **N3.** Bad: $\operatorname{Free}_n$ where $\operatorname{Free}$ commutes with the inclusions in $n$. Good: $\operatorname{Free}$.
- **N4.** Bad: "flagged" redefined to mean flagged-stratified; an eponym for univalent completion. Good: "flagged-stratified" beside the literature's "flagged"; "univalent completion".
- **N5.** Bad (arrays-and-generation, chapter-wide): "write $\cI_n=(\Delta_{\inj}^{\op})^n$, … $\sT_n$ for the threshold poset, and set $\cD_n=\Delta^{\op}\times\sT_n$", then single letters for twenty pages. Good: write the formula $(\Delta_{\inj}^{\op})^n$ in place, and give the threshold poset a word root. Fine: $f$, $g$, $x$, $\varepsilon$ inside one proof.
- **N6.** Bad: in computads, $\iota$ is the dimension inclusion, the functor $B\to B[\pi]$, the box boundary $\iota_n$, the zero insertion $\iota_q$, the counit $\iota_X$, the map $Z\to Z[\pi]$ and the maps $\iota_k$. Good: $\iota$ only for the dimension inclusion; $\mathrm{in}_B\colon B\to B[\pi]$, the counit $\varepsilon_X$, $\mathrm{in}_Z\colon Z\to Z[\pi]$.
- **N7.** Bad: "Each use of $\Theta_r$ fixes an $r_*$", with $\Theta_r$ then used across several units. Good: $\Theta_r^{r_*}$, or a sentence proving that the choices agree. Fine: "for every $\varepsilon>0$ there is $\delta>0$ such that …" inside one proof, without writing $\delta_\varepsilon$.
- **N8.** Bad: the outward continuation of nested-boxes has three names, $\operatorname{ext}(F)$, $\widehat F$ and $(E')^{\mathrm{unm}}$. Good: $\operatorname{ext}(F)$, declared once and cited.

## O. Organization

- **O1.** Bad: a "Technical lemmas" section collecting lemmas for three later theorems. Good: each lemma just before the first result that uses it, grouped by the theorem it serves.
- **O2.** Bad (conical-spaces): "`\mention{sec:sp-conventions}` fixes our conventions…. `\mention{sec:sp-conical}` defines…, establishes…, and proves closure under…". Good (nerve-theorem): "Presheaves satisfying this condition are the algebras of the free-category monad $\Tmon{n}=U_n\Free$ (`\mention{thm:nerve-algebraic}`)."
- **O3.** Bad: "This section is the technical heart of the chapter."; a remark refuting a claim that an earlier draft made and the manuscript no longer makes. Good: delete both.
- **O4.** Bad: two theorems separated by nothing. Good: "`\mention{thm:arrgen-array}` reduces moduli of pasting diagrams to arrays; the next section computes arrays one degree at a time (`\mention{thm:cmod-cone}`)."
- **O5.** Bad: a lemma in a later chapter restating `\mention{thm:X}` with renamed variables. Good: "By `\use{thm:X}`, …".
- **O6.** Bad: `\mention{lem:pcpd-bounded-degree-finite}` sits mid-section with no dependent and no mention. Good: one sentence of the chapter opening naming it, or a move to notes.

## D. Design

- **D1.** Bad: define $\PastR[+]{n}$ as the staircase of nested boxes so that a comparison holds by definition. Good: define $\PastR[+]{n}$ by escape families, the geometric notion, and prove it equivalent to the staircase.
- **D2.** Bad: "Assuming `\mention{conj:X}`, the functor is an equivalence." Good: a `conjecture` stating the equivalence, or the claim moves to `notes/`.
- **D3.** Bad: while shortening a statement, dropping "compact" because it looked redundant. Good: keep the hypothesis; propose its removal as a mathematical change.

## Project

- **P7.** Bad: "a stratified pasting diagram with markers". Good: "a pasting diagram with marks".
- **P8.** Bad: "the Zoom Moduli Theorem". Good: "the Escape Moduli Theorem".
- **P9.** Bad: re-proposing $\operatorname{Real}$ for the free functor. Good: $\Free$.
- **P12.** Bad: "By Lemma~\ref{…} part (ii)". Good: "… is PL (`\use{X}\textup{(ii)}`)".
- **P13.** Bad: clauses labelled (1), (2) in a theorem. Good: `\textup{(i)}`, `\textup{(ii)}`.
- **P15.** Bad: `\newpage` before a long proposition. Good: `\needspace{8\baselineskip}`.
- **P16.** Bad: `\mention{thm:arrgen-array}` (the Array Theorem), 35 lines cluttered with setup, opening "Set $\ArrayR{0}_\bullet=\{\bullet\}$ … define …, writing $O_k$, $i_k$, $\varphi^N_k$", then a bisimplicial square. Good: `def:arrgen-arrays`, then "For $n\ge1$, naturally in $[k]$: $\Map(N_nc_n,\ArrayR{n}_k)\simeq\PastR{n}_k$ and $\Map(N_n\partial c_n,\ArrayR{n}_k)\simeq\partial\PastR{n}_k$." The square moves to `prop:arrgen-normal-model-square`.
- **P17.** Bad (arrays-and-generation): "erasing the endpoint markers $z\in\{-1,1\}$ through its literal collars at $J=\{n\}$ while retaining all signed physical faces". Good: "forgetting the strata $\{z=\pm1\}$ and keeping the faces $\{x_i=\pm1\}$, $i\le n$".
- **P18.** Bad: "Throughout, set $\PastR{n}_{-1}=\ast$" inside `\mention{thm:cmod-cone}`. Good: `\begin{convention}[Arrays in degree $-1$]\label{conv:cmod-degree-minus-one}`.
- **P19.** Bad: "let $B\in\Catn{n-1}$, let $E\in\Spa$, let $\pi\colon E\to\Map(\partial c_n,B)$, with $B[\pi]$ and $\gamma$" restated in five units and reached by "In the situation of" in two more. Good: "Let $B$, $\pi$ be as in `hyp:cpd-top-attachment`." Bad the other way: a `hyp:` unit pooling the two-line setup of two adjacent lemmas.
- **P20.** Bad: `\mention{src:nerve-ch21-extendable-monad}` restates three results, one of them unused. Good: one `src:` unit per used result.
- **P21.** Bad: `thm:arrays-and-generation-the-array-theorem` for the Array Theorem; item labels of 70–90 characters. Good: `thm:arrgen-array`; short item labels that change when the item is rewritten.
- **P22.** Bad: "relative dimension 0", then "0-dimensional", then "codimension-$n$" for the same strata (`\mention{prf:cdict-point-configurations}`). Good: "relative dimension 0" throughout.

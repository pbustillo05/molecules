# Manuscript typography and author interface

The manuscript loads `manuscript.sty`; its standalone chapters inherit the same
preamble. Research notes can load `research` and `notation` for the same symbol
and SemanTeX interfaces without the book's page layout. Writers do not need to
read the renderer or configure caches.

## Pages and mathematical environments

The book uses A4 pages with 20 mm margins and 11 pt main text. Paragraphs have
normal first-line indentation and ordinary paragraph spacing. The four visual
roles are fixed centrally:

| Role | Main environments | Appearance |
| --- | --- | --- |
| Defining | `definition`, `notation`, `construction` | Upright text, thick gray left rule |
| Remarking | `remark`, `example`, `counterexample`, `openquestion` | Quiet unboxed upright text |
| Stating | `lemma`, `corollary`, `proposition`, `theorem`, `conjecture` | Bold underlined heading, italic body with thin inset left rule starting below the heading |
| Proving | `proof` | Smaller indented text, bold colon heading, solid QED |

Other research environments have explicit assignments in `research.sty`.
Use the appropriate environment and retain described labels and attached proof
metadata. Do not add manual boxes, heading rules, indentation fixes or font
changes. Figures inside framed entries stay with their entry and retain their
caption and label; ordinary figures outside framed entries can float.

## Font declarations

Add shared names in the preamble's comma-separated declaration lists:
`\DeclareMathStyleCommands`, `\DeclarePrefixedMathStyleCommands`, and
`\DeclareMathOperatorCommands`. Existing alphabet families use safe prefixes.
Keep semantic aliases in `notation.sty`; avoid redeclaring standard commands.
In particular, `\in` retains its ordinary membership meaning.

## Equations

The manuscript uses one IEEE-based environment family for display alignment.
Ordinary single-line displays retain `\[...\]` and `equation`.

Use `equations*` for unnumbered rows and `equations` for numbered rows.
The default column specification is `rCl`: a right-aligned left side, a relation
with proper relation spacing, and a left-aligned right side. These letters are
typography placeholders:

```latex
\begin{equations*}
  A & = & B \\
    & = & C.
\end{equations*}
```

| Specification | Purpose |
| --- | --- |
| `rCl` | Explicit left side, relation, right side |
| `rL` | Existing two-cell syntax, such as `A &= B` |
| `rCl1rCl` | Two equation groups with a fixed 10 pt gap |
| `c` | Centered stack |
| `l'l` | Two left-aligned columns with a quad between them |
| `c1c` | Matrix columns with the usual 10 pt separation |

The same environment embeds inside a larger formula. Delimiters remain ordinary
LaTeX delimiters; `[t]` as the second optional argument preserves textstyle for
cases and matrices. The default is `[d]` for displaystyle; `[s]` and `[ss]` are
available for explicit script sizes.

```latex
\[
  X = \left\{
  \begin{equations*}[l'l][t]
    A & \text{first case}, \\
    B & \text{second case}.
  \end{equations*}\right.
\]
```

Embedded alignments do not number their rows. Keep a surrounding `equation`
when the entire formula needs one number. Top-level `equations` numbers rows;
described SemanTeX labels, `\nonumber`, `\notag`, `\tag`, `\tag*` and
`\qedhere` are supported. Blank paragraphs do not belong inside an alignment.
The wrapper automatically reserves room for row numbers, custom tags and QED
marks, so long rows do not silently run into their right-hand markers.
Use `\\[<length>]` only for an intentional local row-spacing adjustment.

For the rare table with vertical group boundaries, `a`, `b`, and `e` are
left-, center-, and right-aligned columns with a rule on the right. Follow
them with separator `2` (5 pt); the column itself supplies the other 5 pt.
These consume one cell each, so no empty rule cells are needed.

Diagrams retain `tikzcd` and TikZ, and stacked indices retain `\substack`.
Inline small matrices and inline alignments keep their own environments.

## Categorical symbols

The shared preamble loads `category-arrows` automatically. The renderer uses
pdfTeX, the project's checked build engine. Standard font glyphs such as
`\rightarrow` remain available.

The naming order is length, direction, marking, then the base arrow. Omit the
modifiers that are not needed; prefix `x` only when supplying labels:

| Family | Names |
| --- | --- |
| Basic maps | `\to`, `\mono`, `\epi`, `\tailto`, `\mapsto` |
| Open circle on the shaft | `\markedto`, `\markedmono`, `\markedepi`, `\markedtailto`, `\markedmapsto` |
| Longer forms | `\longmono`, `\longmarkedmono`, and corresponding map families |
| Reversed forms | `\leftmono`, `\leftmarkedmono`, and corresponding map families |
| Longer reversed forms | `\longleftmono`, `\longleftmarkedmono`, and corresponding map families |
| Upper/lower labels | Prefix `x`: `\xmono[upper][lower]`, `\xmarkedepi[upper][lower]` |
| Adjunction | `\adjoint[left adjoint][right adjoint]`, `\longadjoint` |
| Other shapes | `\bito`, `\trito`, `\equivto`, `\dashto`, `\dottedto`, `\curvedto` |

The upper adjunction arrow points from left to right and the lower arrow from
right to left; the perpendicular T-shaped mark sits between them. Bare map
commands have no optional arguments, so `\to[0,1]` retains an interval as its
target. The `x` prefix keeps labelled forms unambiguous and preserves the old
`\xmono`, `\xepi`, `\xto`, `\xactto`, and `\xinertto` argument convention.
The generic package assigns no active/inert meaning. The manuscript's
`notation` package supplies the paired aliases `\inertto` = `\tailto` and
`\actto` = `\markedto`, including labelled, longer and reversed forms.
Thus the circle means active in this manuscript; it is not a second,
independent marking on an active arrow. `\markedinertto` is the corresponding
alias for `\markedtailto`. Historical `\wto` and `\xwto` spellings remain aliases
for compatibility. There is one production drawing backend.

The default `\lim` and `\colim` are decorated with the corresponding directional
arrows. `\Lim` and `\Colim` are compatibility aliases; no bilimit/bicolimit
family is loaded. Subscripts follow ordinary operator rules, including
`\limits`, `\nolimits` and automatic display placement. The explicit
`\plainlim` and `\plaincolim` escape hatches are available for literal source
notation; use the decorated defaults in the manuscript.

Diagrams use `marked` and `tail` styles with manuscript aliases `active` and
`inert`. Their open circles interrupt the actual path and remain transparent,
including on curved paths and colored backgrounds. Keep using TikZ for diagrams.

The renderer uses fixed-point dimensions and direct PDF paths. Its two-way
cache has 256 fixed slots and evicts old shapes; arbitrary labels cannot grow
the number of cache registers or key names. Widths are rounded upward by less
than 1/32 of the current math em. Labels remain outside the geometry cache,
so geometry reuse does not reuse label text or freeze its color. Font metrics,
weight, shape, size and rounded width participate in the cache identity.

`\CategoryArrowCacheStats` writes hit, miss and occupancy counts to the log;
`\CategoryArrowCacheClear` resets the cache. These are diagnostic commands for
package work, not commands writing agents need to use.

The flag glyph has its own fixed 16-slot geometry cache. The walking identity
uses a scalable double-stroke one. Arrow paths carry logical replacement text
for PDF copying and safe bookmark fallbacks; this is not full mathematical PDF
tagging.

## Labeled items and project navigation

Use ordinary list syntax followed by a described label on the item:

```latex
\begin{enumerate}[label=(\roman*)]
  \item\label[First requirement.]{item:sample-first}
    ...
  \item[(P)]\label[Named property.]{item:sample-property}
    ...
\end{enumerate}
```

The nearest labeled statement or enclosing item supplies the semantic parent.
Use the usual `\mention` and `\use` commands with the item's label. References
include its parent and item marker and link directly to the item. Do not append
literal item numbers to a parent reference. Nested items remain subordinate;
referring to a clause does not silently give it an independent proof.
For ranges or several items of one result, retain the parent reference and use
`\mention[short]` on the labeled endpoints; this prints linked item markers
without repeating the parent. Keep a whole-result logical premise as `\use`
when that is what the argument needs.

Run `semantex` from any directory inside the project. `semantex root` reports the
selected checkout; ordinary retrieval, dependency and rename commands work as
before. File arguments are relative to the caller's working directory. On a new
machine, install the command once with `make install-semantex`; see the
[SemanTeX manual](../workflow/SEMANTEX.md) for details.

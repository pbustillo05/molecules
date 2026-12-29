# References

One folder per cited work, named by its bibliography key. **The papers themselves are not here**, because we may not redistribute them. Each folder records which version was used. Where we had the TeX source, it also quotes the statements that the manuscript cites.

## Contents and invariants

| File | Contents |
| --- | --- |
| `KEY/cited.tex` | If we had the TeX source: the cited statements, without proofs. Its header names the authors, the title, the version and the hash of the source; the line above each statement gives its place in that source. |
| `KEY/tags.json` | For Kerodon, the list of its permanent tags. |
| `KEY/metadata/doi.json`, `doi-response.bib` | The bibliographic record returned by the DOI resolver, with its hash. Works without a DOI have `non-doi.json` and `non-doi.bib`. |
| `KEY/metadata/corrections.json` | Corrections to that record, with their evidence. |
| `KEY/metadata/source.json` | The arXiv version and the hash of its source archive. |
| `KEY/metadata/payload.json` | Hash, line count and page count of the cited files, so that a citation of a page or a line can be checked. |
| `KEY/audit/` | Audits of cited papers (see [AUDITS.md](AUDITS.md)), and for `FN62` and `CJY03`, short source-application notes used by the manuscript. |
| `catalog.json`, `lock.json` | The list of works, and the hash of every file except the notes in `audit/`. |
| `references.bib` | The bibliography, generated from the records. Do not edit it. |

Copyright in the quoted statements remains with their authors. The licences of this repository do not cover them. If you are an author and would like a quotation changed or removed, please open an issue.

`scripts/cited_excerpts.py` wrote these files from a checkout that contains the papers.

## Read a cited statement

```sh
semantex source-labels Rez10
semantex get Rez10:sec:theta-spaces --latex
semantex get Lur18:02W7 --latex          # fetched from kerodon.net and cached
```

Labels are the paper's own. A statement without a label has a virtual one; see the [source guide](REFERENCE-VIEWS.md). To read a whole paper, download its source into a new folder outside `references/`:

```sh
python3 scripts/references.py arxiv 0901.3602v3 --dest build/downloads/Rez10
```

## Add a work

Prefer the publication DOI together with an exact arXiv version:

```sh
python3 scripts/references.py add --doi 10.1000/example --arxiv 2301.01234v2 \
  --relevance 'Supplies the theorem needed in the main argument'
```

- Without a publication DOI, omit `--doi`: arXiv papers have the DOI `10.48550/arXiv.ID`.
- If no TeX source exists, use `--pdf URL` or `--local-pdf FILE` with `--reason`, or `--metadata-only` for a background monograph.
- `add-non-doi` records a manuscript without a DOI by its address, edition and hash.

`add` stores the paper's files in `references/KEY/` on your machine. Do not commit files that you may not redistribute.

The commands never run the TeX they download, and they reject unsafe archives. Then check the result:

```sh
python3 scripts/references.py verify
make bibliography
```

Keys come from `alpha.bst`. Existing keys do not change when a work is added; a new work whose key is taken gets the next letter. Never rename a folder by hand.

The renderer in `scripts/references.py` gives all entries one form. Facts are corrected only in `corrections.json`, never in the record itself.

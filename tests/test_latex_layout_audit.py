"""Compiler diagnostics follow nested source files back to semantic units."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from latex_layout_audit import layout_warnings


class LayoutAuditTests(unittest.TestCase):
    def test_nested_file_return_math_parentheses_and_item_owner(self):
        nodes = [
            dict(id="prf:sample", file="draft/sections/chapter.tex", kind="prf", start_line=5, end_line=50),
            dict(id="item:sample", file="draft/sections/chapter.tex", kind="item", start_line=10, end_line=15),
            dict(id="src:sample", file="references/Pap24/audit/check.tex", kind="src", start_line=2, end_line=8),
        ]
        log = r"""(./main.tex
(./sections/chapter.tex
Overfull \hbox (2.5pt too wide) in paragraph at lines 11--13
Font (-20) has unmatched (( printed delimiters here.
 [] This line is part of the dump and ends with ))).
 []
(./sections/../../references/Pap24/audit/check.tex
Overfull \hbox (3.75pt too wide) in paragraph at lines 3--4
Nested text (balanced).
 []
)
Overfull \vbox (1.2pt too high) detected at line 30
 []
))
"""
        rows = layout_warnings(log, nodes, Path("/sample"), Path("draft/main.tex"))
        self.assertEqual([row["unit"] for row in rows], ["item:sample", "src:sample", "prf:sample"])
        self.assertEqual(rows[0]["container"], "prf:sample")
        self.assertEqual(rows[1]["file"], "references/Pap24/audit/check.tex")
        self.assertEqual(rows[2]["file"], "draft/sections/chapter.tex")
        self.assertEqual(rows[2]["line"], 30)
        self.assertEqual(rows[2]["box"], "v")


if __name__ == "__main__":
    unittest.main()

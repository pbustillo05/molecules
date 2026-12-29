"""Rendered layout checks for paragraph rhythm, roles, and proof formatting."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from preview_manuscript_layout import build


@unittest.skipUnless(shutil.which("pdflatex") and shutil.which("pdftotext"), "TeX/Poppler unavailable")
class ManuscriptLayoutTests(unittest.TestCase):
    def test_rendered_roles_indentation_metadata_and_page_breaks(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            pdf = build(folder)
            log = (folder / "layout.log").read_text(errors="replace")
            for failure in ["Overfull", "Undefined control sequence", "undefined references",
                            "same identifier", "Package amsthm Warning", "Using nobreak failed"]:
                self.assertFalse(failure in log, f"Unexpected layout diagnostic: {failure}")
            info = subprocess.check_output(["pdfinfo", str(pdf)], text=True)
            self.assertRegex(info, r"Title:\s+Moduli typography specimen")
            self.assertRegex(info, r"Author:\s+Layout verification")
            self.assertRegex(info, r"Page size:\s+595\.[0-9]+ x 841\.[0-9]+ pts \(A4\)")
            bbox = subprocess.check_output(["pdftotext", "-bbox", str(pdf), "-"])
            bbox = re.sub(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]", b"", bbox)
            tree = ET.fromstring(bbox)
            pages = [node for node in tree.iter() if node.tag.endswith("}page")]
            self.assertGreaterEqual(len(pages), 4, "Exercise statement and proof page continuations")
            words = {}
            for page_index, page in enumerate(pages):
                for word in page.iter():
                    if word.tag.endswith("}word") and word.text not in words:
                        words[word.text] = (page_index, {key: float(value) for key, value in word.attrib.items()})
            # Paragraph starts align with the 20 mm margin plus the ordinary
            # 17 pt book indent. Boxes and proof columns add their own insets.
            point = 72 / 72.27
            margin = 20 / 25.4 * 72
            for word, inset in [("ParagraphStart", 0), ("DefinitionParagraph", 6.5),
                                ("StatementParagraph", 10.4 + .4 * 10.95),
                                ("ProofParagraph", 8)]:
                self.assertAlmostEqual(words[word][1]["xMin"], margin + (17 + inset) * point, delta=.7)
            body = words["DefinitionStart"][1]
            proof = words["ProofStart"][1]
            self.assertLess(proof["yMax"] - proof["yMin"], body["yMax"] - body["yMin"])
            first, second = words["FirstItem"][1], words["SecondItem"][1]
            self.assertGreater(second["yMin"], first["yMax"])
            self.assertAlmostEqual(first["xMin"], second["xMin"], delta=.1)
            self.assertEqual(words["SectionHeadingKeep"][0], words["FollowingEntryKeep"][0],
                             "A section heading must stay with the opening of its framed entry")
            text = subprocess.check_output(["pdftotext", str(pdf), "-"], text=True)
            self.assertIn("1. FirstProofItem", text, "Native proof lists must retain space after labels")
            self.assertIn("Figure 1: InsideCaption", text)
            self.assertIn("Figure 2: OutsideCaption", text)
            for heading in ["Definition 0.0.1", "Notation 0.0.2", "Construction 0.0.3",
                            "Theorem 0.0.8", "Conjecture 0.0.9"]:
                self.assertIn(heading, text, "Role assignment must retain shared theorem numbering")


if __name__ == "__main__":
    unittest.main()

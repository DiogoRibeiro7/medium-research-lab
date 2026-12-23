"""Integrity and offline re-render tests for the publication figure pack."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from publication_figures import (
    STUDY,
    load_evidence,
    make_specs,
    render,
    sha256,
)
from replay_example import select_first


class PublicationTests(unittest.TestCase):
    def test_select_example_without_using_losses(self) -> None:
        rows = [
            {"origin_utc": "2024-01-01", "cooperative": "999"},
            {"origin_utc": "2024-01-02", "cooperative": "0"},
        ]
        self.assertEqual(select_first(rows), "2024-01-01")
        with self.assertRaises(ValueError):
            select_first(list(reversed(rows)))
        with self.assertRaises(ValueError):
            select_first([rows[0], rows[0]])

    def test_manifest_binds_rendered_artifacts_to_evidence(self) -> None:
        report, example = load_evidence(STUDY)
        manifest = json.loads((STUDY / "figures" / "manifest.json").read_bytes())
        self.assertEqual(manifest["report_sha256"], sha256(STUDY / "confirmation-results.json"))
        self.assertEqual(
            manifest["example_sha256"], sha256(STUDY / "evidence/example-forecast.json")
        )
        self.assertEqual(manifest["renderer_sha256"], sha256(STUDY / "publication_figures.py"))
        expected = {
            f"{spec.metadata.figure_id}/{filename}"
            for spec in make_specs(report, example)
            for filename in ("medium.png", "print.pdf", "figure.json")
        }
        self.assertEqual(len(expected), 24)
        self.assertEqual(set(manifest["artifacts"]), expected)
        for relative, receipt in manifest["artifacts"].items():
            file = STUDY / "figures" / relative
            self.assertEqual(file.stat().st_size, receipt["bytes"])
            self.assertEqual(sha256(file), receipt["sha256"])
            if file.suffix == ".png":
                with Image.open(file) as graphic:
                    self.assertEqual(graphic.width, 1440)
                    self.assertGreater(graphic.height, 720)
                    graphic.verify()
            elif file.suffix == ".pdf":
                self.assertTrue(file.read_bytes().startswith(b"%PDF-"))
            else:
                meta = json.loads(file.read_bytes())
                for key in ("caption", "alt_text", "source"):
                    self.assertTrue(meta[key].strip())
                self.assertAlmostEqual(meta["artifacts"][1]["width_inches"] * 25.4, 117)

    def test_offline_render_produces_all_publication_profiles(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "figures"
            render(STUDY, output)
            manifest = json.loads((output / "manifest.json").read_bytes())
            committed = json.loads((STUDY / "figures" / "manifest.json").read_bytes())
            # Fonts and PDF backend versions may affect bytes on another host;
            # verify layout profiles and provenance rather than requiring identical pixels.
            self.assertEqual(set(manifest["artifacts"]), set(committed["artifacts"]))
            for relative in manifest["artifacts"]:
                if relative.endswith("figure.json"):
                    self.assertEqual(
                        (output / relative).read_bytes(),
                        (STUDY / "figures" / relative).read_bytes(),
                    )
            with self.assertRaises(FileExistsError):
                render(STUDY, output)


if __name__ == "__main__":
    unittest.main()

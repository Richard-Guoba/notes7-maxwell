from pathlib import Path
import re
import unittest


NOTE = Path(__file__).resolve().parents[1] / "notes_experiment.md"
STAGE_FIVE_HEADING = "### Stage 5 — Study parameters and determine function"
STAGE_FIVE_TABLE_HEADER = (
    "| Parameter | Class | Baseline or sweep | Physical role | Recalculate | "
    "Required outputs |"
)


class ExperimentReportStructureTest(unittest.TestCase):
    def setUp(self):
        self.text = NOTE.read_text(encoding="utf-8")

    def section(self, heading: str, next_heading: str | None) -> str:
        start = self.text.index(heading)
        end = self.text.index(next_heading, start) if next_heading else len(self.text)
        return self.text[start:end]

    def test_common_protocol_has_five_stages_and_parameter_classes(self):
        self.assertIn("# Common five-stage protocol", self.text)
        self.assertIn("## Five-stage workflow", self.text)
        self.assertIn("### Stage 5 — Study parameters and determine function", self.text)
        for label in ("Device parameters", "Photon/source parameters", "Numerical parameters"):
            self.assertIn(label, self.text)

    def test_each_experiment_uses_the_five_stage_template(self):
        sections = [
            ("## 1.2 Experiment 1A", "## 1.3 Experiment 1B"),
            ("## 1.3 Experiment 1B", "## 1.4 Experiment 1C"),
            ("## 1.4 Experiment 1C", "## 1.5 Experiment 1D"),
            ("## 1.5 Experiment 1D", "## 1.6 One-waveguide comparison"),
            ("## 2.1 Experiment 2A", "## 2.2 Experiment 2B"),
            ("## 2.2 Experiment 2B", "## 2.3 Chapter 2 completion gate"),
        ]
        required = [
            "Stage 1 — Present the complete equation and conditions",
            "Stage 2 —",
            "Stage 3 — Define the photon and calculate its amplitudes",
            "Stage 4 —",
            "Stage 5 — Study parameters and determine function",
        ]
        for start, end in sections:
            body = self.section(start, end)
            positions = [body.index(item) for item in required]
            self.assertEqual(positions, sorted(positions), start)

    def test_each_experiment_stage_five_contains_its_complete_visible_contract(self):
        sections = [
            ("## 1.2 Experiment 1A", "## 1.3 Experiment 1B"),
            ("## 1.3 Experiment 1B", "## 1.4 Experiment 1C"),
            ("## 1.4 Experiment 1C", "## 1.5 Experiment 1D"),
            ("## 1.5 Experiment 1D", "## 1.6 One-waveguide comparison"),
            ("## 2.1 Experiment 2A", "## 2.2 Experiment 2B"),
            ("## 2.2 Experiment 2B", "## 2.3 Chapter 2 completion gate"),
        ]
        for start, end in sections:
            body = self.section(start, end)
            stage_five = body[body.index(STAGE_FIVE_HEADING) :]
            self.assertIn(STAGE_FIVE_TABLE_HEADER, stage_five, start)
            for label in (
                "**Controlled cases:**",
                "**Required outputs:**",
                "**Implementation status:**",
            ):
                self.assertIn(label, stage_five, start)

    def test_one_a_stage_five_qualifies_implemented_scalar_evidence(self):
        body = self.section("## 1.2 Experiment 1A", "## 1.3 Experiment 1B")
        stage_five = body[body.index(STAGE_FIVE_HEADING) :]
        self.assertIn(
            "**Implemented scalar regression baseline "
            "(pending convergence qualification):**",
            stage_five,
        )
        self.assertNotIn("**Verified baseline:**", stage_five)

    def test_chapter_three_uses_per_design_five_stage_template(self):
        chapter = self.section("# Chapter 3 — New beam-splitter structures", None)
        required = [
            "## 3.2 Per-design five-stage experiment template",
            "### Stage 1 — Present the complete equation and conditions",
            "### Stage 2 — Solve the port modes and driven fields",
            "### Stage 3 — Define the photon and calculate its amplitudes",
            "### Stage 4 — Generate the required pictures",
            "### Stage 5 — Study parameters and determine function",
            "## 3.3 Chapter 3 completion gate",
        ]
        positions = [chapter.index(item) for item in required]
        self.assertEqual(positions, sorted(positions))
        template = self.section(
            "## 3.2 Per-design five-stage experiment template",
            "## 3.3 Chapter 3 completion gate",
        )
        stage_five = template[template.index(STAGE_FIVE_HEADING) :]
        self.assertIn(STAGE_FIVE_TABLE_HEADER, stage_five)
        for label in (
            "**Controlled cases:**",
            "**Required outputs:**",
            "**Implementation status:**",
        ):
            self.assertIn(label, stage_five)

    def test_chapter_three_stage_four_contains_pictures_not_stage_five_gates(self):
        template = self.section(
            "## 3.2 Per-design five-stage experiment template",
            "## 3.3 Chapter 3 completion gate",
        )
        stage_four_heading = "### Stage 4 — Generate the required pictures"
        stage_four = template[
            template.index(stage_four_heading) : template.index(STAGE_FIVE_HEADING)
        ]
        for stage_five_content in (
            STAGE_FIVE_TABLE_HEADER,
            "**Controlled cases:**",
            "**Required outputs:**",
            "**Function/gate criterion:**",
            "**Implementation status:**",
        ):
            self.assertNotIn(stage_five_content, stage_four)

    def test_details_are_balanced(self):
        self.assertEqual(
            len(re.findall(r"<details>", self.text)),
            len(re.findall(r"</details>", self.text)),
        )


if __name__ == "__main__":
    unittest.main()

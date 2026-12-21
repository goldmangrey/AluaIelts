"""Unit and negative tests for the Alua Speaking V1 CLI validator."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parents[1]
DATA_DIR = REPO_ROOT / "data/speaking_v1"
SCHEMAS_DIR = DATA_DIR / "schemas"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import validate_speaking_v1 as val  # noqa: E402


class ValidateSpeakingV1Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.intro_path = DATA_DIR / "00_intro_work_study_hometown.json"
        self.ladder_path = DATA_DIR / "01_free_time_and_lifestyle.json"
        self.intro_orig = json.loads(self.intro_path.read_text(encoding="utf-8"))
        self.ladder_orig = json.loads(self.ladder_path.read_text(encoding="utf-8"))

    def _run_on_docs(self, intro_doc: dict, ladder_doc: dict) -> tuple[val.ValidationReport, int]:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            p1 = tdir / "00_intro_work_study_hometown.json"
            p2 = tdir / "01_free_time_and_lifestyle.json"
            p1.write_text(json.dumps(intro_doc), encoding="utf-8")
            p2.write_text(json.dumps(ladder_doc), encoding="utf-8")
            report = val.validate_paths([p1, p2], SCHEMAS_DIR)
            exit_code = val.main(["--schemas-dir", str(SCHEMAS_DIR), str(p1), str(p2)])
            return report, exit_code

    def test_real_pilot_dataset_passes_cleanly(self) -> None:
        report = val.validate_paths([self.intro_path, self.ladder_path], SCHEMAS_DIR)
        self.assertEqual(report.files_checked, 2)
        self.assertEqual(report.questions_checked, 28)
        self.assertEqual(report.errors, [])
        # No structural, length, double-barrelled, or status warnings on the pilot dataset;
        # the single expected semantic_duplicate heuristic note is intro_work_01 <-> intro_work_02.
        non_semantic = [w for w in report.warnings if w.check != "semantic_duplicate"]
        self.assertEqual(non_semantic, [])
        self.assertLessEqual(len(report.warnings), 1)
        self.assertTrue(all(q["status"] == "draft" for q in self.intro_orig["questions"]))
        self.assertTrue(all(q["status"] == "draft" for q in self.ladder_orig["questions"]))
        self.assertTrue(all(q["tts_audio_key"] is None for q in self.intro_orig["questions"]))
        self.assertTrue(all(q["tts_audio_key"] is None for q in self.ladder_orig["questions"]))

    def test_schema_and_structural_errors(self) -> None:
        bad_intro = copy.deepcopy(self.intro_orig)
        bad_intro["questions"] = [q for q in bad_intro["questions"] if q["branch"] != "work"]
        bad_intro["questions"].append(copy.deepcopy(bad_intro["questions"][1]))
        bad_intro["questions"].append(copy.deepcopy(bad_intro["questions"][2]))
        bad_intro["questions"][-1]["id"] = "intro_study_99"

        bad_ladder = copy.deepcopy(self.ladder_orig)
        for q in bad_ladder["questions"]:
            if q["task_type"] == "extended_monologue":
                q["task_type"] = "personal_explain"
        bad_ladder["questions"][0]["ladder_id"] = "99_wrong"
        del bad_ladder["questions"][1]["cognitive_fn"]

        report, exit_code = self._run_on_docs(bad_intro, bad_ladder)
        self.assertEqual(exit_code, 1)
        checks = {e.check for e in report.errors}
        for expected in (
            "schema",
            "intro_branches",
            "unique_ids",
            "exact_duplicate",
            "ladder_consistency",
            "extended_monologue",
            "task_type_coverage",
        ):
            self.assertIn(expected, checks)

    def test_status_enum_synchronization(self) -> None:
        for allowed in ("draft", "ai_checked", "expert_approved", "archived"):
            intro = copy.deepcopy(self.intro_orig)
            ladder = copy.deepcopy(self.ladder_orig)
            intro["status"] = allowed
            intro["questions"][0]["status"] = allowed
            ladder["status"] = allowed
            ladder["questions"][0]["status"] = allowed
            report, _ = self._run_on_docs(intro, ladder)
            self.assertEqual([e for e in report.errors if e.check in ("schema", "status_enum")], [], allowed)

        for legacy in ("reviewed", "approved"):
            intro = copy.deepcopy(self.intro_orig)
            ladder = copy.deepcopy(self.ladder_orig)
            intro["questions"][0]["status"] = legacy
            ladder["questions"][0]["status"] = legacy
            report, exit_code = self._run_on_docs(intro, ladder)
            self.assertEqual(exit_code, 1)
            self.assertTrue(any(e.check in ("schema", "status_enum") for e in report.errors), legacy)

    def test_tts_audio_key_rules(self) -> None:
        intro_empty = copy.deepcopy(self.intro_orig)
        intro_empty["questions"][0]["tts_audio_key"] = ""
        report_empty, exit_empty = self._run_on_docs(intro_empty, copy.deepcopy(self.ladder_orig))
        self.assertEqual(exit_empty, 1)
        self.assertIn("schema", {e.check for e in report_empty.errors})
        self.assertIn("tts_audio_key", {e.check for e in report_empty.errors})

        ladder_set = copy.deepcopy(self.ladder_orig)
        ladder_set["questions"][0]["tts_audio_key"] = "tts/v1/free_time_q01.mp3"
        report_set, exit_set = self._run_on_docs(copy.deepcopy(self.intro_orig), ladder_set)
        self.assertEqual(exit_set, 1)
        self.assertEqual([e.check for e in report_set.errors], ["tts_audio_key"])

    def test_semantic_duplicate_warning_only(self) -> None:
        ladder = copy.deepcopy(self.ladder_orig)
        ladder["questions"][0]["text"] = "What do you do in your free time?"
        ladder["questions"][1]["text"] = "How do you usually spend your leisure time?"
        report, exit_code = self._run_on_docs(copy.deepcopy(self.intro_orig), ladder)
        self.assertEqual(exit_code, 0)
        self.assertEqual(report.errors, [])
        self.assertIn("semantic_duplicate", {w.check for w in report.warnings})

    def test_length_naturalness_warning_only(self) -> None:
        ladder = copy.deepcopy(self.ladder_orig)
        ladder["questions"][0]["text"] = (
            "When you finally get a quiet evening after a demanding day at work or university, "
            "what specific small routine or activity genuinely helps you slow down and feel like yourself again?"
        )
        report, exit_code = self._run_on_docs(copy.deepcopy(self.intro_orig), ladder)
        self.assertEqual(exit_code, 0)
        self.assertEqual(report.errors, [])
        self.assertIn("length_naturalness", {w.check for w in report.warnings})

    def test_skip_if_already_answered_validation(self) -> None:
        # 1. Missing skip_if_already_answered entirely
        intro_missing = copy.deepcopy(self.intro_orig)
        del intro_missing["routing_rules"]["skip_if_already_answered"]
        r1, ec1 = self._run_on_docs(intro_missing, copy.deepcopy(self.ladder_orig))
        self.assertEqual(ec1, 1)
        self.assertIn("intro_routing", {e.check for e in r1.errors})

        # 2. Missing required slot (free_time_activity)
        intro_slot = copy.deepcopy(self.intro_orig)
        del intro_slot["routing_rules"]["skip_if_already_answered"]["slots"]["free_time_activity"]
        r2, ec2 = self._run_on_docs(intro_slot, copy.deepcopy(self.ladder_orig))
        self.assertEqual(ec2, 1)
        self.assertIn("intro_routing", {e.check for e in r2.errors})

        # 3. Dangling intro_* ID
        intro_bad_id = copy.deepcopy(self.intro_orig)
        intro_bad_id["routing_rules"]["skip_if_already_answered"]["slots"]["job_or_major_title"]["skip_question_ids"].append(
            "intro_work_99"
        )
        r3, ec3 = self._run_on_docs(intro_bad_id, copy.deepcopy(self.ladder_orig))
        self.assertEqual(ec3, 1)
        self.assertIn("intro_routing", {e.check for e in r3.errors})

        # 4. Dangling ladder ID across files
        intro_bad_ladder_id = copy.deepcopy(self.intro_orig)
        intro_bad_ladder_id["routing_rules"]["skip_if_already_answered"]["slots"]["free_time_activity"]["skip_question_ids"] = [
            "free_time_q99"
        ]
        r4, ec4 = self._run_on_docs(intro_bad_ladder_id, copy.deepcopy(self.ladder_orig))
        self.assertEqual(ec4, 1)
        self.assertIn("intro_routing", {e.check for e in r4.errors})

    def test_entry_bridge_validation(self) -> None:
        ladder = copy.deepcopy(self.ladder_orig)
        ladder["entry_bridge"] = ""
        report, exit_code = self._run_on_docs(copy.deepcopy(self.intro_orig), ladder)
        self.assertEqual(exit_code, 1)
        checks = {e.check for e in report.errors}
        self.assertIn("schema", checks)
        self.assertIn("entry_bridge", checks)

    def test_double_barrelled_warning(self) -> None:
        intro = copy.deepcopy(self.intro_orig)
        intro["questions"][2]["text"] = "What kind of work do you do, and what does a typical day look like for you?"
        report, exit_code = self._run_on_docs(intro, copy.deepcopy(self.ladder_orig))
        self.assertEqual(exit_code, 0)
        self.assertEqual(report.errors, [])
        self.assertIn("double_barrelled", {w.check for w in report.warnings})


if __name__ == "__main__":
    unittest.main()

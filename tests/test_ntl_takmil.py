"""Independent NTL keys, ambiguity guards, loss of support and NTP replay."""
from pathlib import Path
import unittest

from tools.grammar_catalog import gateway
from tools.lexical_training import ntl_core, teaching

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/io_gateway/takmil_lesson.json"


def course(action, task, **extra):
    return teaching.run_lesson(dict(schema=ntl_core.SCHEMA, unit="indication",
                                    action=action, task=task, **extra))


def task(text, *atoms, **extra):
    return {"takmil": dict(text=text, query=list(atoms), **extra)}


class TakmilLesson(unittest.TestCase):
    def test_indications_and_scored_response(self):
        for atoms, label in (
            (["يشتمل على زمن الخطاب", "يوم مدني"], "mutabaqa"),
            (["يوم مدني"], "tadammun"),
            (["مرجع زمني"], "iltizam"),
        ):
            request = task("الْيَوْمُ", *atoms)
            answer = {"decision": label, "witnesses": ["today"]}
            worked = course("teach", request)["cases"]["new"]
            self.assertEqual(worked["answer"], answer)
            self.assertEqual(worked["trace"]["owner"]["carrier"]["address"], "20605306526")
            for subs, grade in ((answer, "CORRECT"), (dict(answer, witnesses=[]), "REVISE")):
                entry = course("assess", request, submissions={"new": subs})["cases"]["new"]
                self.assertEqual(entry["grade"], grade)
                self.assertNotIn("answer", entry)
            self.assertEqual(course("worksheet", request)["cases"]["new"], {"task": request})

    def test_one_reader_cannot_win_by_withdrawal(self):
        both = task("دَابَّةٌ", "حي")
        approved = course("teach", both)["cases"]["new"]["answer"]
        self.assertEqual(approved, {"decision": "tadammun", "witnesses": ["animal", "ride"]})
        for payload, reason in (
            (task("عَيْنٌ", "عضو"), "SENSE_DEPENDENT"),
            (task("عين", "عضو"), "UNMEASURED"),
            (task("الْيَوْمُ", "عضو"), "NO_LICENSE"),
            (task("الْيَوْمُ", "يوم مدني", mode="wasl"), "CONTEXT_REQUIRED"),
            (task("الْيَوْمُ", "مرجع زمني", withdraw=["rule.today"]), "WITNESS_WITHDRAWN"),
            (task("دَابَّةٌ", "حي", withdraw=["move.ride"]), "WITNESS_WITHDRAWN"),
        ):
            with self.subTest(payload=payload):
                worked = course("teach", payload)["cases"]["new"]
                self.assertIsNone(worked["answer"])
                self.assertEqual(worked["trace"]["reason"], reason)
                self.assertIsNone(worked["trace"]["owner"]["chosen"])
                result = course("assess", payload, submissions={"new": approved})
                self.assertEqual(result["cases"]["new"]["grade"], "UNGRADABLE")
                if "move.ride" in payload["takmil"].get("withdraw", []):
                    rows = worked["trace"]["owner"]["readings"]
                    self.assertEqual([(r["sense"], r["status"]) for r in rows],
                                     [("animal", "LICENSED"), ("ride", "DEFER")])

    def test_closed_request_and_previous_contract(self):
        for payload in (task("عَيْنٌ"), task("عَيْنٌ", *(["عضو"] * 17)),
                        task("عَيْنٌ", "عضو", licensed=True), task("عَيْنٌ", True),
                        dict(task("عَيْنٌ", "عضو"), root="عين"), {"takmil": None}):
            with self.subTest(payload=payload):
                self.assertEqual(course("teach", payload)["status"], "INVALID_INPUT")
        original = course("teach", {"root": "قلم", "target": None})
        self.assertEqual(original["cases"]["new"]["answer"]["decision"], "MISSING_TARGET")

    def test_ntp_replay(self):
        request = gateway.request_from_bytes(EXAMPLE.read_bytes())
        receipt = gateway.run(request)
        self.assertTrue(gateway.accept_output(receipt, expected_request=request)["valid"])
        ntp = receipt["execution"]["owner_result"]
        self.assertFalse(ntp["neural_selection_permitted"])
        self.assertFalse(ntp["world_truth_established"])
        self.assertEqual(ntp["observation_request_path"], "/payload/input/lesson/task/takmil/text")
        self.assertEqual(ntp["recursive_observations"][0]["occurrence"]["surface"], "الْيَوْمُ")
        entry = ntp["owner_result"]["cases"]["new"]
        self.assertEqual(entry["answer"], {"decision": "tadammun", "witnesses": ["today"]})
        entry["answer"]["decision"] = "mutabaqa"
        self.assertFalse(gateway.accept_output(receipt, expected_request=request)["valid"])

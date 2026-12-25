"""Real API roundtrips in private PostgreSQL; synthetic audio and browser-derived answers."""

import copy
import json
import os
from pathlib import Path
from uuid import uuid4

import pytest
from test_household_bootstrap import bootstrap, headers, postgres_url, system  # noqa: F401
from test_listening import listening  # noqa: F401

from app.modules.exam_integrity import answers_checksum
from app.modules.listening.catalog import ListeningCatalog
from app.modules.listening.grading import comparable, forms, norm, result_for, within_limit
from app.modules.reading.catalog import ReadingCatalog
from app.modules.reading.grading import result_for as reading_result
from scripts.validate_reading_listening import listening_answers, reading_answers, validate


def test_full_offline_release_gate():
    report, _ = validate()
    assert report["errors"] == []
    assert report["counts"]["questions"] == 5760
    assert report["counts"]["reading_40"] == report["counts"]["reading_open"]
    assert report["counts"]["listening_40"] == report["counts"]["listening_band"] == 72


def test_all_open_exam_api_roundtrips(listening):  # noqa: F811
    service, client, _, _ = listening
    h = headers(bootstrap(client, "husband")[0])
    r = ReadingCatalog()
    browser_path = os.environ.get("ALUA_BROWSER_ANSWERS")
    browser = (
        {
            (row["skill"], row["id"]): row["answers"]
            for row in json.loads(Path(browser_path).read_text())
        }
        if browser_path
        else None
    )
    completed = 0
    for skill, exams, keys in [
        ("reading", r.exams, r.keys),
        ("listening", service.catalog.exams, service.catalog.keys),
    ]:
        for eid, exam in sorted(exams.items()):
            if skill == "reading" and not r.entries[eid]["enabled_for_private_practice"]:
                continue
            answers = (
                browser[skill, eid]
                if browser is not None
                else reading_answers(exam, keys[eid])
                if skill == "reading"
                else listening_answers(exam, keys[eid])
            )
            root = f"/api/v1/{skill}/attempts"
            payload = {"event_id": str(uuid4()), "exam_id": eid, "reuse_active": False}
            if skill == "reading":
                payload["mode"] = "full_exam"
            response = client.post(root, headers=h, json=payload)
            assert response.status_code in (200, 201), (eid, response.text)
            a = response.json()
            url = root + "/" + a["id"]
            a = client.get(url, headers=h).json()
            saved = client.post(
                url + "/sync",
                headers=h,
                json={
                    "event_id": str(uuid4()),
                    "expected_version": a["version"],
                    "answers": answers,
                    **({"state": a["state"]} if skill == "listening" else {}),
                },
            )
            assert saved.status_code == 200, (eid, saved.text)
            assert client.get(url, headers=h).json()["answers"] == answers
            body = {
                "event_id": str(uuid4()),
                "expected_version": saved.json()["version"],
                "answers": answers,
                "answers_checksum": answers_checksum(answers, answers),
                "local_revision": 1,
                **({"state": a["state"]} if skill == "listening" else {}),
            }
            done = client.post(url + "/submit", headers=h, json=body)
            assert done.status_code == 200, (eid, done.text)
            assert done.json()["final_snapshot_accepted"] is True
            result = client.get(url + "/result", headers=h).json()
            assert result.get("raw_score", result.get("correct_count")) == 40, (eid, result)
            assert result["estimated_band"] == 9
            assert client.get(url, headers=h).json()["answers"] == answers
            review = client.get(url + ("/review" if skill == "listening" else "/result"), headers=h)
            assert review.status_code == 200
            assert review.json().get("raw_score", review.json().get("correct_count")) == 40
            assert client.get(url + "/result", headers=h).json() == result
            assert client.post(url + "/submit", headers=h, json=body).json() == done.json()
            completed += 1
    assert completed == sum(e["enabled_for_private_practice"] for e in r.entries.values()) + 72


def test_official_alternatives_and_order():
    c = ListeningCatalog()
    for eid, exam in c.exams.items():
        key = c.keys[eid]
        base = listening_answers(exam, key)
        snap = {"exam": exam, "key": key, "mode": c.mode(eid), "grading_policy": "practice-v2"}
        grouped = {n for g in key["unordered_groups"] for n in g["question_numbers"]}
        rules = {r["question_id"] for r in key.get("within_position_rules", [])}
        for k in key["answers"]:
            if k["question_number"] in grouped or k["question_id"] in rules:
                continue
            for variant in forms(k["official_answer"]):
                assert (
                    result_for(snap, {**base, k["question_id"]: variant})["correct_count"] == 40
                ), (eid, k["question_id"], variant)
        for g in key["unordered_groups"]:
            ids = [f"{eid}-q{n:02}" for n in g["question_numbers"]]
            reverse = {
                qid: min(forms(unit), key=len)
                for qid, unit in zip(ids, reversed(g["expected_units"]))
            }
            assert result_for(snap, {**base, **reverse})["correct_count"] == 40
            duplicate = {qid: base[ids[0]] for qid in ids}
            assert result_for(snap, {**base, **duplicate})["correct_count"] == 40 - len(ids) + 1
            partial = {qid: "" for qid in ids[1:]}
            assert result_for(snap, {**base, **partial})["correct_count"] == 40 - len(ids) + 1
    r = ReadingCatalog()
    for eid, exam in r.exams.items():
        key = r.keys[eid]
        base = reading_answers(exam, key)
        snapshot = {"exam": exam, "key": key, "metadata": r.entries[eid]}
        for k in key["answers"]:
            if k["grading"]["mode"] != "unordered_parts":
                continue
            reverse = " and ".join(part[0] for part in reversed(k["grading"]["parts"]))
            assert (
                reading_result(
                    snapshot, {**base, k["question_id"]: reverse}, "full_exam", None, 120, {}
                )["raw_score"]
                == 40
            )


def test_legacy_key_repairs_do_not_mutate_snapshot():
    c = ListeningCatalog()
    for eid in ["cambridge-06-test-01", "cambridge-11-test-02", "cambridge-11-test-04"]:
        key = copy.deepcopy(c.keys[eid])
        key["unordered_groups"] = [
            g for g in key["unordered_groups"] if "quality-keyset" not in g["group_id"]
        ]
        key["within_position_rules"] = [
            r for r in key["within_position_rules"] if r["question_number"] not in [7, 19]
        ]
        snap = {
            "exam": c.exams[eid],
            "key": key,
            "mode": c.mode(eid),
            "grading_policy": "practice-v2",
        }
        before = copy.deepcopy(snap)
        assert result_for(snap, listening_answers(c.exams[eid], c.keys[eid]))["correct_count"] == 40
        assert snap == before


def test_conservative_normalization_and_number_limits():
    assert norm("traveller’s cheque") == norm("traveller's cheque")
    assert norm("£ 75,000") == norm("£75000")
    assert norm("well–known") == norm("well-known")
    assert norm("1,00") != norm("100")
    assert norm("north-east") != norm("north east")
    q = {"constraints": {"max_words": 2, "allows_number": True, "max_numbers": 1}}
    assert within_limit("10", q)
    assert not within_limit("10 20", q)
    with pytest.raises(ValueError):
        forms("A or B")
    assert "a hundred and fifteen" in forms("(£)115 / a/one hundred (and) fifteen")


def test_typed_time_and_date_formats():
    time = {"question_id": "cambridge-07-test-01-q07"}
    money = {"question_id": "cambridge-05-test-02-q05"}
    assert comparable("12:30", time) == comparable("12.30", time)
    assert comparable("1:50", money) != comparable("1.50", money)
    assert comparable("October 17th", {}) == comparable("the 17th of October", {})
    assert comparable("11st October", {}) != comparable("11 October", {})
    assert comparable("13/01", {}) != comparable("13.01", {})


def test_all_raw_score_band_boundaries():
    from app.modules.reading.grading import estimated_band

    reading_bands = (
        [None] * 4
        + [2.5] * 2
        + [3.0] * 2
        + [3.5] * 2
        + [4.0] * 3
        + [4.5] * 2
        + [5.0] * 4
        + [5.5] * 4
        + [6.0] * 4
        + [6.5] * 3
        + [7.0] * 3
        + [7.5] * 2
        + [8.0] * 2
        + [8.5] * 2
        + [9.0] * 2
    )
    listening_bands = (
        [None] * 4
        + [2.5] * 2
        + [3.0] * 2
        + [3.5] * 2
        + [4.0] * 3
        + [4.5] * 3
        + [5.0] * 2
        + [5.5] * 5
        + [6.0] * 3
        + [6.5] * 4
        + [7.0] * 2
        + [7.5] * 3
        + [8.0] * 2
        + [8.5] * 2
        + [9.0] * 2
    )
    assert len(reading_bands) == len(listening_bands) == 41
    assert [estimated_band(n) for n in range(41)] == reading_bands
    c = ListeningCatalog()
    exam = c.exams["cambridge-14-test-01"]
    key = c.keys[exam["exam_id"]]
    answers = listening_answers(exam, key)
    snapshot = {"exam": exam, "key": key, "mode": "verified", "grading_policy": "practice-v2"}
    for n in range(41):
        result = result_for(snapshot, dict(list(answers.items())[:n]))
        assert result["correct_count"] == n
        assert result["estimated_band"] == listening_bands[n]

import json, sys
from pathlib import Path
import numpy as np, pandas as pd, pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mr

CONS = ["Price", "Image", "Taste"]
SURVEY = {"title": "T", "outcome": {"question": "OUT", "yes": ["Yes"], "label": "would return"},
          "criteria": [{"name": "Enough return", "question": "OUT", "values": ["Yes"], "min_share": .3}],
          "questions": [{"id": f"{c[0]}{i}", "text": f"{c} statement {i}", "type": "likert", "construct": c} for c in CONS for i in range(3)]
          + [{"id": "CITY", "text": "City?", "type": "choice", "options": ["Metro", "Town"]},
             {"id": "OUT", "text": "Return?", "type": "choice", "options": ["Yes", "No"]}]}
MODEL = {"constructs": CONS, "archetypes": [
    {"name": "A", "weight": .5, "means": {"Price": 2.5, "Image": 3.5, "Taste": 3}, "choices": {"CITY": {"Metro": 1, "Town": 1}}},
    {"name": "B", "weight": .5, "means": {"Price": 3.5, "Image": 2.5, "Taste": 3}, "choices": {"CITY": {"Metro": 1, "Town": 1}}}],
    "outcome_model": {"intercept": 0, "weights": {"Taste": 1.2, "Price": -.6}}}


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setattr(mr, "PROJECTS", tmp_path)
    def f(mode, survey=SURVEY):
        p = mr.new(mode, mode, "Should X?")
        mr.jsave(p / "4_survey/survey.json", survey)
        mr.jsave(p / "4_survey/response_model.json", MODEL)
        return p
    return f


def people(n, seed=1):
    return mr.draw(SURVEY, MODEL, n, np.random.default_rng(seed)).drop(columns=["synthetic", "archetype"])


def test_seven_folders(make):
    assert len([d for d in (make("real") / "1_secondary").iterdir() if d.is_dir()]) == 7


def test_recovers_planted_structure(make):
    p = make("synthetic"); mr.simulate(p, 4000, 3); r = mr.analyse(p, quiet=True)
    assert sorted(r["factors"]["names"]) == sorted(CONS) and r["factors"]["usable"]
    assert r["drivers"]["rows"][0]["name"] == "Taste" and r["drivers"]["rows"][0]["odds"] > 1
    assert next(d for d in r["drivers"]["rows"] if d["name"] == "Price")["odds"] < 1
    assert not r["chi_square"][0]["significant"]          # city was planted as irrelevant


def test_synthetic_is_never_confirmed(make):
    p = make("synthetic"); mr.simulate(p, 20000, 3); v = mr.analyse(p, quiet=True)["verdict"]
    assert v["label"] == "SYNTHETIC HYPOTHESIS" and v["confidence_cap"] == 55
    assert "No real person was asked" in (p / "5_results/dashboard.html").read_text()


def test_real_confirmed_only_at_target(make, tmp_path):
    p = make("real"); target = 8 * 11
    for n, label in ((target - 1, "TENTATIVE"), (target, "CONFIRMED")):
        people(n).to_csv(p / "4_survey/responses.csv", index=False)
        assert mr.analyse(p, quiet=True)["verdict"]["label"] == label


def test_real_refuses_synthetic(make):
    p = make("real")
    mr.draw(SURVEY, MODEL, 200, np.random.default_rng(1)).to_csv(p / "4_survey/responses.csv", index=False)
    with pytest.raises(SystemExit, match="Refused"):
        mr.analyse(p)
    with pytest.raises(SystemExit):
        mr.simulate(p, 10, 1)
    with pytest.raises(SystemExit):
        mr.personas(p, 10, 1)


def test_google_form_headings_and_small_samples(make):
    p = make("real"); d = people(12).rename(columns={q["id"]: q["text"] for q in SURVEY["questions"]})
    d.insert(0, "Timestamp", "x"); d.to_csv(p / "4_survey/responses.csv", index=False)
    r = mr.analyse(p, quiet=True)
    assert r["n"] == 12 and "factors" not in r
    mr.form(p); assert "FormApp.create" in (p / "4_survey/google_form.gs").read_text()


def test_invented_quotes_are_dropped(make):
    p = make("real")
    (p / "3_fieldwork/interviews/I01.md").write_text("R: It feels  like my college days, honestly.")
    base = dict(input_id="I01", method="interview", situation="home", code="c", theme="t", drawn_by="ai")
    mr.write_rows(p / "3_fieldwork/codes.csv", mr.CODE_COLS, [{**base, "quote": "it feels like my college days"}, {**base, "quote": "it is too expensive"}])
    c, prob = mr.check_codes(p)
    assert len(c["rows"]) == 1 and len(prob) == 1 and len(mr.rows(p / "3_fieldwork/codes_rejected.csv")) == 1


def test_fact_without_link_becomes_assumption(make):
    p = make("real")
    mr.write_rows(p / "1_secondary/insights.csv", mr.INSIGHT_COLS, [dict(id="1", folder="01_expert", source_type="podcast", evidence="e", insight="i", claim_type="fact", drawn_by="ai")])
    mr.check_insights(p)
    assert mr.rows(p / "1_secondary/insights.csv")[0]["claim_type"] == "assumption"


def test_human_gate_blocks_until_done(make, capsys):
    p = make("real"); steps = {n.split("(")[0]: ok for n, ok, _ in mr.status(p)}
    assert steps["YOU: articles done by hand "] is False
    assert not any("YOU:" in n for n, _, _ in mr.status(make("synthetic")))


def test_personas_match_quota(make):
    p = make("synthetic"); mr.jsave(p / "3_fieldwork/quotas.json", {"quotas": {"age": {"18-24": 55, "25-34": 45}, "gender": {"Woman": 50, "Man": 50}}})
    out = mr.personas(p, 100, 1)
    assert sum(18 <= x["age"] <= 24 for x in out) == 55 and sum(x["gender"] == "Woman" for x in out) == 50


def test_survey_rules():
    s = json.loads(json.dumps(SURVEY)); s["questions"] = s["questions"][3:]
    import tempfile
    d = Path(tempfile.mkdtemp()); mr.jsave(d / "4_survey/survey.json", s)
    assert any("at least 8" in x for x in mr.check_survey(d)[1])


def test_reverse_items_and_saturation(make):
    s = json.loads(json.dumps(SURVEY)); s["questions"][0]["reverse"] = True
    p = make("synthetic", s); mr.simulate(p, 3000, 3); r = mr.analyse(p, quiet=True)
    j = r["factors"]["names"].index("Price")
    assert next(l for l in r["factors"]["loadings"] if l["id"] == "P0")["values"][j] > .5


def test_quota_can_depend_on_age(make):
    p = make("synthetic"); mr.jsave(p / "3_fieldwork/quotas.json", {"quotas": {
        "age": {"18-21": 50, "30-34": 50}, "work": {"18-21": {"Student": 1}, "30-34": {"Office job": 3, "Homemaker": 1}}}})
    out = mr.personas(p, 80, 1)
    assert all((x["age"] <= 21) == (x["work"] == "Student") for x in out) and sum(x["work"] == "Homemaker" for x in out) == 10


def test_echo_between_transcripts_is_flagged(make):
    p = make("synthetic")
    for i, t in (("I01", "It is like when your school building gets painted."), ("I02", "Like when your school building gets painted, no?"), ("I03", "I never go there.")):
        (p / f"3_fieldwork/interviews/{i}.md").write_text(f"**Yashita:** What would you miss if it closed?\n\n**P001:** {t}\n")
    e = mr.echoes(p)
    assert e == [("like when your school building", ["I01", "I02"])]

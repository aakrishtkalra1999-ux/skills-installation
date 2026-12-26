#!/usr/bin/env python3
"""Toolkit shared by the real and the synthetic research co-founder.

The agents do the reading, interviewing and writing. This file does the counting,
the rule checks and every statistic, so no number comes from the AI's head.

  python mr.py new NAME --mode real|synthetic --question "Should X do Y?"
  python mr.py status PROJECT         what is done, what is blocked, what is next
  python mr.py check PROJECT          insights, quotes, saturation, survey rules
  python mr.py personas PROJECT -n 100        (synthetic) draw personas from quotas.json
  python mr.py form PROJECT           (real) write a script that builds the Google Form
  python mr.py simulate PROJECT -n 10000      (synthetic) answer the survey
  python mr.py analyse PROJECT [--data FILE_OR_URL] [--watch 60]
"""
import argparse, csv, json, re, sys, time, unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECTS = HERE / "projects"

METHODS = {
    "01_expert": "Expert research: podcasts, interviews and talks by founders, operators, analysts.",
    "02_content": "Content research: articles, videos, brand's own content, ads. What is said and what is left out.",
    "03_case_study": "Case studies: brands that faced the same problem, what they did, what happened.",
    "04_historical": "Historical research: how the brand and category got here, with dates and numbers.",
    "05_narrative": "Narrative research: the stories individuals tell about their own experience.",
    "06_discourse": "Discourse research: the words and frames people use, and what they signal.",
    "07_social_and_sentiment": "Social media monitoring and sentiment: Reddit, reviews, comments. Count tone.",
}
INSIGHT_COLS = ["id", "folder", "source_type", "source_title", "source_url", "source_date",
                "evidence", "insight", "cb_variable", "claim_type", "reliability", "drawn_by"]
CODE_COLS = ["input_id", "method", "situation", "code", "theme", "quote", "drawn_by"]
SOURCES = {"podcast", "video", "article", "report", "filing", "review", "social", "paper"}
CLAIMS = {"fact", "estimate", "opinion", "assumption"}

# What a human must do by hand before the AI is allowed to scale that step (real mode).
# Lower them in project.json if a project needs it.
GOLD = {"podcasts": 2, "articles": 30, "sample_questions": 7, "interviews_coded": 1}
TARGETS = {"interviews": 20, "focus_groups": 2}
TARGETS_SYN = {"interviews": 100, "focus_groups": 5}

# Highest confidence a verdict may carry. Synthetic data adds no evidence from people,
# so it stays at the desk-research ceiling whatever its sample size.
CAP = {"synthetic": 55, "desk": 55, "exploratory": 75, "confirmed": 95}


# ---------- files ----------
def pdir(name):
    p = Path(name)
    p = p if (p / "project.json").exists() else PROJECTS / name
    if not (p / "project.json").exists():
        sys.exit(f"No project at {p}. Create it with: python mr.py new {name} --mode ... --question ...")
    return p


def jload(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def jsave(p, obj):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def rows(p):
    if not Path(p).exists():
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return [{k: (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f)]


def write_rows(p, cols, data):
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(data)


def transcripts(p, kind):
    return sorted(x for x in (p / "3_fieldwork" / kind).glob("*.md") if x.name != "README.md")


# ---------- new ----------
def new(name, mode, question):
    p = PROJECTS / name
    if p.exists():
        sys.exit(f"{p} already exists.")
    for m, brief in METHODS.items():
        (p / "1_secondary" / m).mkdir(parents=True)
        (p / "1_secondary" / m / "README.md").write_text(
            f"# {m[3:].replace('_', ' ').capitalize()}\n\n{brief}\n\n"
            "Notes and saved sources for this method go here. "
            "Each insight goes in `../insights.csv`, one row per insight.\n", encoding="utf-8")
    for d in ("2_guide", "3_fieldwork/interviews", "3_fieldwork/focus_groups", "4_survey", "5_results"):
        (p / d).mkdir(parents=True)
        (p / d / ".gitkeep").touch()
    write_rows(p / "1_secondary" / "insights.csv", INSIGHT_COLS, [])
    write_rows(p / "3_fieldwork" / "codes.csv", CODE_COLS, [])
    jsave(p / "project.json", {
        "name": name, "mode": mode, "question": question, "decision_criteria": [],
        "guide_url": "", "gold": GOLD if mode == "real" else {},
        "targets": TARGETS if mode == "real" else TARGETS_SYN})
    print(f"Created {p}")
    return p


# ---------- checks ----------
def norm(s):
    s = unicodedata.normalize("NFKC", s).lower()
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip(' ".')


def check_insights(p):
    """A 'fact' with no link is demoted to an assumption, in the file itself."""
    path, problems = p / "1_secondary" / "insights.csv", []
    data, changed = rows(path), False
    seen = set()
    for r in data:
        tag = r["id"] or "(no id)"
        if not r["id"] or r["id"] in seen:
            problems.append(f"{tag}: id missing or repeated")
        seen.add(r["id"])
        if r["folder"] not in METHODS:
            problems.append(f"{tag}: folder '{r['folder']}' is not one of the seven")
        if r["source_type"] not in SOURCES:
            problems.append(f"{tag}: source_type '{r['source_type']}' not in {sorted(SOURCES)}")
        if r["claim_type"] not in CLAIMS:
            problems.append(f"{tag}: claim_type '{r['claim_type']}' not in {sorted(CLAIMS)}")
        if r["drawn_by"] not in ("human", "ai"):
            problems.append(f"{tag}: drawn_by must be 'human' or 'ai'")
        if not r["insight"] or not r["evidence"]:
            problems.append(f"{tag}: needs both evidence and insight")
        if r["claim_type"] == "fact" and not r["source_url"].startswith("http"):
            r["claim_type"], changed = "assumption", True
            problems.append(f"{tag}: fact without a link, changed to assumption")
    if changed:
        write_rows(path, INSIGHT_COLS, data)
    return data, problems


def check_codes(p):
    """Drop any quote that is not word for word in its transcript. Measure saturation and triangulation."""
    path, problems = p / "3_fieldwork" / "codes.csv", []
    text = {f.stem: norm(f.read_text(encoding="utf-8"))
            for k in ("interviews", "focus_groups") for f in transcripts(p, k)}
    good, bad = [], []
    for r in rows(path):
        q = norm(r["quote"])
        (good if q and q in text.get(r["input_id"], "") else bad).append(r)
    if bad:
        old = rows(p / "3_fieldwork" / "codes_rejected.csv")
        write_rows(p / "3_fieldwork" / "codes_rejected.csv", CODE_COLS, old + bad)
        write_rows(path, CODE_COLS, good)
        problems += [f"{r['input_id']}: quote not in transcript, moved to codes_rejected.csv: {r['quote'][:60]!r}" for r in bad]
    order, seen, new_share = [], set(), []
    for r in good:
        if r["input_id"] not in order:
            order.append(r["input_id"])
    for i in order:
        codes = {r["code"].lower() for r in good if r["input_id"] == i}
        new_share.append(len(codes - seen) / len(codes))
        seen |= codes
    themes = {}
    for r in good:
        t = themes.setdefault(r["theme"], {"methods": set(), "situations": set(), "inputs": set(), "n": 0})
        t["methods"].add(r["method"]); t["situations"].add(r["situation"]); t["inputs"].add(r["input_id"]); t["n"] += 1
    themes = {k: {"methods": len(v["methods"]), "situations": len(v["situations"]), "inputs": len(v["inputs"]),
                  "quotes": v["n"], "triangulated": len(v["methods"]) >= 2 and len(v["situations"]) >= 2}
              for k, v in sorted(themes.items(), key=lambda kv: -kv[1]["n"])}
    return {"rows": good, "codes": len(seen), "inputs": len(order), "uncoded": sorted(set(text) - set(order)),
            "new_code_share": [round(x, 3) for x in new_share],
            "saturated": len(new_share) >= 4 and all(x < .10 for x in new_share[-3:]), "themes": themes}, problems


def said(path):
    """Only what respondents said, not Yashita's questions."""
    return " ".join(m[2] for m in re.finditer(r"^\*\*(P\d+):\*\*(.*)$", path.read_text(encoding="utf-8"), re.M))


def echoes(p, k=5):
    """Phrases of k words that turn up in separate simulated conversations: a sign that one AI voice is behind them all."""
    where = {}
    for kind in ("interviews", "focus_groups"):
        for f in transcripts(p, kind):
            w = re.findall(r"[\w']+", norm(said(f)))
            for i in range(len(w) - k + 1):
                where.setdefault(" ".join(w[i:i + k]), set()).add(f.stem)
    hits, out = {g: v for g, v in where.items() if len(v) > 1}, []
    for g, v in hits.items():                    # report overlapping runs once
        if not any(g.split()[:-1] == o.split()[1:] for o in hits):
            out.append((g, sorted(v)))
    return out


def survey_vars(s):
    return [q for q in s["questions"] if q["type"] in ("likert", "choice")]


def check_survey(p):
    path = p / "4_survey" / "survey.json"
    if not path.exists():
        return None, []
    s, problems = jload(path), []
    qs = s["questions"]
    ids = [q["id"] for q in qs]
    likert = [q for q in qs if q["type"] == "likert"]
    if len(ids) != len(set(ids)):
        problems.append("question ids repeat")
    if len({q["text"] for q in qs}) != len(qs):
        problems.append("question texts repeat (Google Forms columns could not be told apart)")
    if len(qs) > 30:
        problems.append(f"{len(qs)} questions; the limit is 30")
    if len(likert) < 8:
        problems.append(f"{len(likert)} Likert items; at least 8 are needed for factor analysis")
    for q in qs:
        if q["type"] not in ("likert", "choice", "text"):
            problems.append(f"{q['id']}: type must be likert, choice or text")
        if q["type"] == "choice" and len(q.get("options", [])) < 2:
            problems.append(f"{q['id']}: needs options")
        if q["type"] == "likert" and not q.get("construct"):
            problems.append(f"{q['id']}: needs the construct it measures")
    by = {q["id"]: q for q in qs}
    out = s.get("outcome", {})
    if out.get("question") not in by or not set(out.get("yes", [])) <= set(by.get(out.get("question"), {}).get("options", [])):
        problems.append("outcome must name a choice question and which of its options count as yes")
    for c in s.get("criteria", []):
        q = by.get(c["question"])
        if not q or not 0 < c["min_share"] < 1:
            problems.append(f"criterion '{c['name']}': bad question or min_share")
    if not s.get("criteria"):
        problems.append("no decision criteria, so no verdict can be given")
    s["target_n"] = 8 * len(survey_vars(s))
    return s, problems


def check_guide(p):
    f = p / "2_guide" / "discussion_guide.md"
    if not f.exists():
        return None, []
    t = f.read_text(encoding="utf-8")
    n = len(set(re.findall(r"^\W*Q(\d+)\b", t, re.M)))
    ex = len(re.findall(r"\[projective\]", t, re.I))
    pr = []
    if not 80 <= n <= 90:
        pr.append(f"guide has {n} questions; the method asks for 80 to 90")
    if ex < 6:
        pr.append(f"guide tags {ex} exercises [projective]; at least 6 are needed")
    return n, pr


def check(p, quiet=False):
    ins, a = check_insights(p)
    cod, b = check_codes(p)
    sur, c = check_survey(p)
    gd, d = check_guide(p)
    e = echoes(p) if jload(p / "project.json")["mode"] == "synthetic" else []
    e = [f"echo, the same words in {', '.join(v)}: '{g}'" for g, v in e]
    probs = a + b + c + d + e
    if not quiet:
        print(f"Insights {len(ins)} | coded inputs {cod['inputs']} | codes {cod['codes']} | "
              f"saturated: {'yes' if cod['saturated'] else 'no'}")
        for k, v in cod["themes"].items():
            print(f"  theme '{k}': {v['quotes']} quotes, {v['inputs']} inputs, "
                  f"{'triangulated' if v['triangulated'] else 'lead only'}")
        if sur:
            print(f"Survey: {len(sur['questions'])} questions, target sample {sur['target_n']}")
        print("Problems:" if probs else "No problems found.")
        for x in probs:
            print("  -", x)
    return {"insights": ins, "codes": cod, "survey": sur, "guide": gd, "problems": probs}


def status(p):
    pr, c = jload(p / "project.json"), check(p, quiet=True)
    real = pr["mode"] == "real"
    ins, gold, tg = c["insights"], pr.get("gold", {}), pr["targets"]
    src = lambda who, kinds: len({r["source_url"] or r["source_title"] for r in ins
                                 if (who is None or r["drawn_by"] == who) and r["source_type"] in kinds})
    sq = p / "2_guide" / "sample_questions.md"
    nsq = len(re.findall(r"^\s*\d+[.)]", sq.read_text(encoding="utf-8"), re.M)) if sq.exists() else 0
    hum = len({r["input_id"] for r in c["codes"]["rows"] if r["drawn_by"] == "human"})
    ni, nf = len(transcripts(p, "interviews")), len(transcripts(p, "focus_groups"))
    empty = [m for m in METHODS if not any(r["folder"] == m for r in ins)]
    data = p / "4_survey" / "responses.csv"
    n = sum(1 for _ in rows(data))
    L = [("Question and decision criteria", bool(pr["question"] and pr["decision_criteria"]), "write what must be true for a YES")]
    if real:
        a, b = src("human", {"podcast", "video"}), src("human", {"article"})
        L += [(f"YOU: podcasts or videos done by hand ({a}/{gold['podcasts']})", a >= gold["podcasts"], "unlocks AI on the next 30 or so"),
              (f"YOU: articles done by hand ({b}/{gold['articles']})", b >= gold["articles"], "unlocks AI on the next 300 or so")]
    L += [(f"Secondary research in all seven folders ({7 - len(empty)}/7)", not empty, "missing: " + ", ".join(empty))]
    if real:
        L += [(f"YOU: sample guide questions ({nsq}/{gold['sample_questions']})", nsq >= gold["sample_questions"], "2_guide/sample_questions.md")]
    guide_step = ("Discussion guide", bool(c["guide"] or pr["guide_url"]), "2_guide/discussion_guide.md or guide_url")
    if real:
        L += [guide_step]
    else:
        L += [("Personas", (p / "3_fieldwork" / "personas.json").exists(), "quotas.json, then: mr.py personas")]
    L += [(f"Interviews ({ni}/{tg['interviews']})", ni >= tg["interviews"], "3_fieldwork/interviews"),
          (f"Focus groups ({nf}/{tg['focus_groups']})", nf >= tg["focus_groups"], "3_fieldwork/focus_groups")]
    if real:
        L += [(f"YOU: interviews coded by hand ({hum}/{gold['interviews_coded']})", hum >= gold["interviews_coded"], "unlocks AI coding")]
    un = c["codes"]["uncoded"]
    L += [("Every transcript coded", bool(ni + nf) and not un, f"{len(un)} left" if ni + nf else "no transcripts yet")]
    if not real:
        L += [guide_step]
    s = c["survey"]
    L += [("Survey", bool(s), "4_survey/survey.json"),
          (f"Responses ({n}/{s['target_n'] if s else '?'})", bool(s and n >= s["target_n"]), "field it" if real else "mr.py simulate"),
          ("Dashboard", (p / "5_results" / "dashboard.html").exists(), "mr.py analyse")]
    print(f"{pr['name']} ({pr['mode'].upper()}): {pr['question']}\n")
    for name, ok, hint in L:
        print(f"  [{'x' if ok else ' '}] {name}" + ("" if ok else f"   <- {hint}"))
    nxt = next((x for x in L if not x[1]), None)
    print(f"\nNext: {nxt[0]}" if nxt else "\nAll steps done.")
    for x in c["problems"]:
        print("  ! ", x)
    return L


# ---------- synthetic: personas and answers ----------
def need_synthetic(p, what):
    if jload(p / "project.json")["mode"] != "synthetic":
        sys.exit(f"'{what}' only works in a synthetic project. A real project never holds made-up people.")


def personas(p, n, seed):
    """Demographics are drawn by quota, so the AI cannot make everyone a metro professional."""
    import numpy as np
    need_synthetic(p, "personas")
    q, rng = jload(p / "3_fieldwork" / "quotas.json"), np.random.default_rng(seed)

    def deal(opts, k):
        """k values in the quota's proportions, shuffled."""
        w = np.array(list(opts.values()), float)
        w /= w.sum()
        cnt = np.floor(w * k).astype(int)
        for i in np.argsort(-(w * k - cnt))[: k - cnt.sum()]:
            cnt[i] += 1
        return list(rng.permutation(np.repeat(np.array(list(opts), object), cnt)))

    out = [{"id": f"P{i + 1:03d}", "synthetic": True} for i in range(n)]
    for k, opts in q["quotas"].items():
        if isinstance(next(iter(opts.values())), dict):      # depends on age: {"18-21": {...}, "25-29": {...}}
            band = {}
            for r in out:
                band.setdefault(r["age"], []).append(r)
            for b, people in band.items():
                for r, v in zip(people, deal(opts[b], len(people))):
                    r[k] = v
        else:
            for r, v in zip(out, deal(opts, n)):
                r[k] = v
    for r in out:                                            # last, so the bands above can use it
        m = re.fullmatch(r"(\d+)-(\d+)", r["age"])
        r["age"] = int(rng.integers(int(m[1]), int(m[2]) + 1))
    jsave(p / "3_fieldwork" / "personas.json", out)
    print(f"{n} personas written (seed {seed}).")
    return out


def draw(s, m, n, rng, jitter=False):
    """One synthetic sample. jitter=True also shakes the assumptions, to see how much the answer leans on them."""
    import numpy as np, pandas as pd
    A, cons = m["archetypes"], m["constructs"]
    u = m.get("uncertainty", {"weights": 30, "means": .4, "outcome": .5})
    w = np.array([a["weight"] for a in A], float); w /= w.sum()
    mu = np.array([[a["means"][c] for c in cons] for a in A], float)
    beta = np.array([m["outcome_model"]["weights"].get(c, 0) for c in cons], float)
    b0 = m["outcome_model"]["intercept"]
    if jitter:
        w = rng.dirichlet(w * u["weights"])
        mu = mu + rng.normal(0, u["means"], mu.shape)
        b0 = b0 + rng.normal(0, u["outcome"])
        beta = beta * rng.uniform(.5, 1.5, beta.shape)
    arch = rng.choice(len(A), n, p=w)
    lat = mu[arch] + rng.normal(0, m.get("person_sd", .8), (n, len(cons)))
    style = rng.normal(0, .25, n)
    out, d = s["outcome"], {"respondent": [f"S{i + 1:05d}" for i in range(n)], "synthetic": 1,
                            "archetype": [A[i]["name"] for i in arch]}
    p_yes = 1 / (1 + np.exp(-(b0 + (lat - 3) @ beta)))
    yes = rng.random(n) < p_yes
    for q in s["questions"]:
        if q["type"] == "likert":
            x = lat[:, cons.index(q["construct"])]
            x = 6 - x if q.get("reverse") else x
            d[q["id"]] = np.clip(np.round(x + style + rng.normal(0, .7, n)), 1, 5).astype(int)
        elif q["type"] == "choice":
            opts = q["options"]
            pr = np.array([[a.get("choices", {}).get(q["id"], {}).get(o, 0) for o in opts] for a in A], float)
            pr[pr.sum(1) == 0] = 1
            pr = (pr / pr.sum(1, keepdims=True))[arch]
            if q["id"] == out["question"]:
                isy = np.array([o in out["yes"] for o in opts])
                pr = np.where(yes[:, None] == isy[None, :], np.maximum(pr, .01), 0)
                pr = pr / pr.sum(1, keepdims=True)
            idx = (rng.random(n)[:, None] > pr.cumsum(1)).sum(1).clip(0, len(opts) - 1)
            d[q["id"]] = np.array(opts, object)[idx]
        else:
            d[q["id"]] = ""
    return pd.DataFrame(d)


def share(df, c, qs):
    import pandas as pd
    x = df[c["question"]].dropna()
    if qs[c["question"]]["type"] == "likert":
        x = pd.to_numeric(x, errors="coerce").dropna()
        return x.ge(4).mean(), len(x)          # share who agree
    return x.isin(c["values"]).mean(), len(x)


def simulate(p, n, seed, runs=300):
    import numpy as np
    need_synthetic(p, "simulate")
    s, probs = check_survey(p)
    if not s or probs:
        sys.exit("Fix the survey first: " + "; ".join(probs or ["no survey.json"]))
    m, rng = jload(p / "4_survey" / "response_model.json"), np.random.default_rng(seed)
    miss = {q["construct"] for q in s["questions"] if q["type"] == "likert"} - set(m["constructs"])
    if miss:
        sys.exit(f"response_model.json has no construct called {sorted(miss)}")
    draw(s, m, n, rng).to_csv(p / "4_survey" / "responses.csv", index=False)
    qs = {q["id"]: q for q in s["questions"]}
    sims = [[share(d, c, qs)[0] for c in s["criteria"]] for d in (draw(s, m, 1000, rng, True) for _ in range(runs))]
    lo, hi = np.percentile(np.array(sims), [5, 95], axis=0)
    jsave(p / "4_survey" / "sensitivity.json", {"runs": runs, "seed": seed, "n": n,
          "criteria": {c["name"]: [round(float(a), 4), round(float(b), 4)] for c, a, b in zip(s["criteria"], lo, hi)}})
    print(f"{n} synthetic respondents written. Assumptions shaken {runs} times for the range.")


# ---------- real: Google Form ----------
def form(p):
    if jload(p / "project.json")["mode"] != "real":
        sys.exit("'form' is for real projects.")
    s, probs = check_survey(p)
    if not s or probs:
        sys.exit("Fix the survey first: " + "; ".join(probs or ["no survey.json"]))
    f = p / "4_survey" / "google_form.gs"
    f.write_text("// Paste into script.google.com, press Run. It makes the form and its answer sheet.\n"
        f"const S = {json.dumps({'title': s['title'], 'intro': s.get('intro', ''), 'questions': s['questions']}, ensure_ascii=False, indent=1)};\n"
        """function makeForm() {
  const f = FormApp.create(S.title).setDescription(S.intro);
  S.questions.forEach(q => {
    let i;
    if (q.type === 'likert') i = f.addScaleItem().setBounds(1, 5).setLabels('Strongly disagree', 'Strongly agree');
    else if (q.type === 'choice') i = f.addMultipleChoiceItem().setChoiceValues(q.options);
    else i = f.addParagraphTextItem();
    i.setTitle(q.text).setRequired(q.type !== 'text');
  });
  const sheet = SpreadsheetApp.create(S.title + ' (answers)');
  f.setDestination(FormApp.DestinationType.SPREADSHEET, sheet.getId());
  Logger.log('Share this: ' + f.getPublishedUrl());
  Logger.log('Answers: ' + sheet.getUrl());
}
""", encoding="utf-8")
    print(f"Wrote {f}")


# ---------- analysis ----------
def varimax(L, it=200, tol=1e-8):
    import numpy as np
    n, k = L.shape
    h = np.sqrt((L ** 2).sum(1, keepdims=True)); X = L / h
    R, d = np.eye(k), 0
    for _ in range(it):
        Y = X @ R
        u, s, vt = np.linalg.svd(X.T @ (Y ** 3 - Y @ np.diag((Y ** 2).sum(0)) / n))
        R = u @ vt
        if s.sum() < d * (1 + tol):
            break
        d = s.sum()
    return (X @ R) * h


def factors(X, items):
    import numpy as np
    from scipy import stats
    n, k = X.shape
    Z = (X - X.mean(0)) / X.std(0, ddof=1)
    R = np.corrcoef(Z.T); Ri = np.linalg.pinv(R)
    P = -Ri / np.sqrt(np.outer(np.diag(Ri), np.diag(Ri)))
    o = ~np.eye(k, dtype=bool)
    kmo = (R[o] ** 2).sum() / ((R[o] ** 2).sum() + (P[o] ** 2).sum())
    sign, ld = np.linalg.slogdet(R)
    chi = -(n - 1 - (2 * k + 5) / 6) * ld if sign > 0 else float("nan")
    ev, V = np.linalg.eigh(R)
    ev, V = ev[::-1], V[:, ::-1]
    m = max(1, int((ev > 1).sum()))
    L = V[:, :m] * np.sqrt(ev[:m])
    L = varimax(L) if m > 1 else L
    L = L * np.where(L[np.abs(L).argmax(0), range(m)] < 0, -1, 1)
    L = L[:, np.argsort(-(L ** 2).sum(0))]
    F = Z @ Ri @ L
    names = []
    for j in range(m):
        w = {}
        for i, q in enumerate(items):
            if np.abs(L[i]).argmax() == j:
                w[q["construct"]] = w.get(q["construct"], 0) + abs(L[i, j])
        nm = max(w, key=w.get) if w else f"Factor {j + 1}"
        names.append(nm if nm not in names else f"{nm} ({j + 1})")
    srt = np.sort(np.abs(L), axis=1)
    clean = (srt[:, -1] >= .5) & ((srt[:, -1] - srt[:, -2] > .05) if m > 1 else True)
    return F, {"kmo": round(float(kmo), 3), "bartlett_p": float(stats.chi2.sf(chi, k * (k - 1) / 2)),
               "eigenvalues": [round(float(x), 3) for x in ev], "variance_explained": round(float(ev[:m].sum() / k), 3),
               "usable": bool(kmo >= .6), "names": names,
               "loadings": [{"id": q["id"], "text": q["text"], "clean": bool(c), "values": [round(float(x), 2) for x in l]}
                            for q, l, c in zip(items, L, clean)]}


def wilson(ph, n, z=1.96):
    if not n:
        return 0.0, 1.0
    c, h = ph + z * z / (2 * n), z * ((ph * (1 - ph) + z * z / (4 * n)) / n) ** .5
    return (c - h) / (1 + z * z / n), (c + h) / (1 + z * z / n)


def load_answers(p, s, source):
    import pandas as pd
    df = pd.read_csv(source or p / "4_survey" / "responses.csv")
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={q["text"].strip(): q["id"] for q in s["questions"]})   # Google Forms headings
    miss = [q["id"] for q in survey_vars(s) if q["id"] not in df]
    if miss:
        sys.exit(f"These survey questions are missing from the data: {miss}")
    for q in s["questions"]:
        if q["type"] == "likert":
            v = pd.to_numeric(df[q["id"]], errors="coerce")
            df[q["id"]] = v.where(v.between(1, 5))
            if q.get("reverse"):
                df[q["id"]] = 6 - df[q["id"]]
    return df


def analyse(p, source=None, quiet=False):
    import numpy as np, pandas as pd, warnings
    from scipy import stats
    pr = jload(p / "project.json")
    syn = pr["mode"] == "synthetic"
    s, probs = check_survey(p)
    if not s or probs:
        sys.exit("Fix the survey first: " + "; ".join(probs or ["no survey.json"]))
    df = load_answers(p, s, source)
    flagged = "synthetic" in df and pd.to_numeric(df["synthetic"], errors="coerce").fillna(0).any()
    if flagged and not syn:
        sys.exit("Refused: this file holds synthetic respondents and the project is real.")
    qs, out = {q["id"]: q for q in s["questions"]}, s["outcome"]
    df = df[df[out["question"]].notna()].reset_index(drop=True)
    n, target = len(df), s["target_n"]
    if not n:
        sys.exit("No answers yet.")
    y = df[out["question"]].isin(out["yes"]).astype(int)
    res = {"project": pr["name"], "mode": pr["mode"], "question": pr["question"], "n": n, "target_n": target,
           "outcome": {"label": out["label"], "share": round(float(y.mean()), 4)}, "notes": []}

    # decision criteria
    sens = jload(p / "4_survey" / "sensitivity.json")["criteria"] if syn and (p / "4_survey" / "sensitivity.json").exists() else {}
    crit = []
    for c in s["criteria"]:
        v, m = share(df, c, qs)
        lo, hi = sens.get(c["name"]) or wilson(float(v), m)
        crit.append({"name": c["name"], "share": round(float(v), 4), "low": round(lo, 4), "high": round(hi, 4), "min": c["min_share"],
                     "result": "met" if lo >= c["min_share"] else "not met" if hi < c["min_share"] else "unclear"})
    r = [c["result"] for c in crit]
    ans = "NO" if "not met" in r else "YES" if all(x == "met" for x in r) else "UNCLEAR"
    stage = "synthetic" if syn else "confirmed" if n >= target else "exploratory"
    res["criteria"] = crit
    res["verdict"] = {"answer": ans, "label": {"synthetic": "SYNTHETIC HYPOTHESIS", "confirmed": "CONFIRMED", "exploratory": "TENTATIVE"}[stage],
                      "confidence_cap": CAP[stage]}
    res["notes"].append("Every respondent here is simulated. The ranges show how far the answer moves when the assumptions are shaken, "
                        "not sampling error. Factors, drivers and segments mostly hand back what was assumed, so read them as hypotheses."
                        if syn else "Ranges are 95% confidence intervals and assume the sample resembles the target market. "
                        "A sample of friends and classmates does not.")

    # answers by question
    res["answers"] = [{"id": q["id"], "text": q["text"], "options": (["1", "2", "3", "4", "5"] if q["type"] == "likert" else q["options"]),
                       "scale": q["type"] == "likert"} for q in survey_vars(s)]

    # chi-square, Holm-corrected
    chi = []
    for q in s["questions"]:
        if q["type"] != "choice" or q["id"] == out["question"]:
            continue
        t = pd.crosstab(df[q["id"]], y)
        if min(t.shape) < 2:
            continue
        x2, pv, dof, ex = stats.chi2_contingency(t)
        chi.append({"id": q["id"], "text": q["text"], "chi2": round(float(x2), 2), "p": float(pv),
                    "v": round(float((x2 / (t.values.sum() * (min(t.shape) - 1))) ** .5), 3), "thin": bool((ex < 5).mean() > .2)})
    run = 0
    for i, c in enumerate(sorted(chi, key=lambda c: c["p"])):
        run = max(run, min(1, c["p"] * (len(chi) - i))); c["p_adj"] = run; c["significant"] = bool(run < .05)
    res["chi_square"] = chi

    items = [q for q in s["questions"] if q["type"] == "likert"]
    ok = df[[q["id"] for q in items]].notna().all(axis=1).values
    X, clus = df.loc[ok, [q["id"] for q in items]].to_numpy(float), None
    if len(X) < max(50, 3 * len(items)) or (X.std(0) == 0).any():
        res["notes"].append(f"Only {len(X)} complete answers so far. Factors, drivers and segments start at {max(50, 3 * len(items))}.")
    else:
        F, fa = factors(X, items)
        res["factors"] = fa
        if not fa["usable"]:
            res["notes"].append(f"KMO is {fa['kmo']}, under 0.6, so the factors are not reliable.")
        yy, names = y.values[ok], fa["names"]
        # drivers
        if min(yy.sum(), len(yy) - yy.sum()) >= 10 * F.shape[1]:
            import statsmodels.api as sm
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("error")
                    fit = sm.Logit(yy, sm.add_constant(F)).fit(disp=0)
                ci = np.exp(fit.conf_int())
                res["drivers"] = {"pseudo_r2": round(float(fit.prsquared), 3), "rows": sorted(
                    [{"name": names[j], "odds": round(float(np.exp(fit.params[j + 1])), 2), "low": round(float(ci[j + 1][0]), 2),
                      "high": round(float(ci[j + 1][1]), 2), "p": float(fit.pvalues[j + 1])} for j in range(F.shape[1])],
                    key=lambda d: -abs(np.log(d["odds"])))}
            except Exception as e:
                res["notes"].append(f"Driver regression did not settle ({type(e).__name__}); collect more answers.")
        else:
            res["notes"].append("Too few people on one side of the outcome for the driver regression.")
        # 27 high/medium/low segments on the top three factors
        top = [names.index(d["name"]) for d in res.get("drivers", {}).get("rows", [])][:3]
        if len(top) == 3:
            H = pd.DataFrame({names[j]: pd.qcut(pd.Series(F[:, j]).rank(method="first"), 3, labels=["Low", "Medium", "High"]).astype(str) for j in top})
            g = H.assign(y=yy).groupby(list(H.columns))["y"].agg(["size", "mean"]).reset_index()
            g = g[g["size"] >= 30].sort_values("mean", ascending=False).head(5)
            res["hml"] = {"factors": list(H.columns), "rows": [{"levels": [r[c] for c in H.columns], "n": int(r["size"]), "share": round(float(r["mean"]), 3)} for _, r in g.iterrows()]}
        # clusters
        from sklearn.cluster import KMeans
        from sklearn.metrics import silhouette_score
        best = None
        for k in range(2, 7):
            km = KMeans(k, n_init=10, random_state=1).fit(F)
            sc = silhouette_score(F, km.labels_, sample_size=min(2000, len(F)), random_state=1)
            if best is None or sc > best[0]:
                best = (sc, km)
        clus = np.full(n, -1); clus[np.where(ok)[0]] = best[1].labels_
        C = []
        for k in range(best[1].n_clusters):
            i = best[1].labels_ == k; z = F[i].mean(0); hi = np.argsort(-np.abs(z))[:2]
            C.append({"id": k, "name": ", ".join(f"{'high' if z[j] > 0 else 'low'} {names[j]}" for j in hi).capitalize(),
                      "size": round(float(i.mean()), 3), "share": round(float(yy[i].mean()), 3),
                      "reach": round(float(i.mean() * yy[i].mean()), 3), "profile": [round(float(v), 2) for v in z]})
        C.sort(key=lambda c: -c["reach"]); C[0]["target"] = True
        res["clusters"] = {"silhouette": round(float(best[0]), 3), "rows": C}
        if best[0] < .25:
            res["notes"].append(f"Segments overlap a lot (silhouette {best[0]:.2f}). Treat them as shades, not separate groups.")

    groups = [("all", np.ones(n, bool))] + ([(str(c["id"]), clus == c["id"]) for c in res["clusters"]["rows"]] if clus is not None else [])
    for a in res["answers"]:
        col = df[a["id"]]
        col = col.map(lambda v: "" if pd.isna(v) else str(int(v))) if a["scale"] else col.fillna("").astype(str)
        a["shares"] = {g: [round(float((col[m] == o).mean()), 4) for o in a["options"]] for g, m in groups}

    cod, _ = check_codes(p)
    res["fieldwork"] = {"interviews": len(transcripts(p, "interviews")), "focus_groups": len(transcripts(p, "focus_groups")),
                        "saturated": cod["saturated"], "themes": [{"name": k, **v} for k, v in list(cod["themes"].items())[:8]]}
    res["insights"] = len(rows(p / "1_secondary" / "insights.csv"))
    jsave(p / "5_results" / "results.json", res)
    dashboard(p, res)
    if not quiet:
        v = res["verdict"]
        print(f"n={n} (target {target}) | {v['answer']} | {v['label']} | confidence cap {v['confidence_cap']}")
        for c in crit:
            print(f"  {c['name']}: {c['share']:.0%} (range {c['low']:.0%} to {c['high']:.0%}), needs {c['min']:.0%}: {c['result']}")
        for x in res["notes"]:
            print("  note:", x)
        print(f"Dashboard: {p / '5_results' / 'dashboard.html'}")
    return res


def dashboard(p, res, refresh=0):
    t = (HERE / "dashboard.template.html").read_text(encoding="utf-8")
    d = json.dumps(res, ensure_ascii=False).replace("<", "\\u003c")
    t = t.replace("<!--REFRESH-->", f'<meta http-equiv="refresh" content="{refresh}">' if refresh else "")
    (p / "5_results" / "dashboard.html").write_text(t.replace("/*DATA*/null", d), encoding="utf-8")


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = a.add_subparsers(dest="cmd", required=True)
    x = sub.add_parser("new"); x.add_argument("name"); x.add_argument("--mode", choices=["real", "synthetic"], required=True); x.add_argument("--question", required=True)
    for c in ("status", "check", "form"):
        sub.add_parser(c).add_argument("project")
    x = sub.add_parser("personas"); x.add_argument("project"); x.add_argument("-n", type=int, default=100); x.add_argument("--seed", type=int, default=7)
    x = sub.add_parser("simulate"); x.add_argument("project"); x.add_argument("-n", type=int, default=10000); x.add_argument("--seed", type=int, default=7)
    x = sub.add_parser("analyse"); x.add_argument("project"); x.add_argument("--data"); x.add_argument("--watch", type=int, default=0)
    o = a.parse_args(argv)
    if o.cmd == "new":
        return new(o.name, o.mode, o.question)
    p = pdir(o.project)
    if o.cmd in ("status", "check", "form"):
        return {"status": status, "check": check, "form": form}[o.cmd](p)
    if o.cmd == "personas":
        return personas(p, o.n, o.seed)
    if o.cmd == "simulate":
        return simulate(p, o.n, o.seed)
    while True:
        try:
            res = analyse(p, o.data)
            if not o.watch:
                return res
            dashboard(p, res, o.watch)
        except (SystemExit, OSError) as e:      # live mode survives an empty sheet or a dropped connection
            if not o.watch:
                raise
            print("waiting:", e)
        time.sleep(max(10, o.watch))


if __name__ == "__main__":
    main()

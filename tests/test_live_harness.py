"""Round 12 (benchmark/live/r12): the registered rules and the simulated user, on made-up results. Nothing here starts an agent."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

R12 = Path(__file__).resolve().parent.parent / "benchmark/live/r12"


def harness(tmp_path, *cmd):
    env = {**os.environ, "R12_WORK": str(tmp_path / "work"), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("R12_DRY", None)
    out = subprocess.run([sys.executable, *cmd], cwd=R12, env=env, capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert out.returncode == 0, out.stderr
    return out.stdout


@pytest.fixture(scope="module")
def plan():
    env = {k: v for k, v in os.environ.items() if not k.startswith("R12_")}
    out = subprocess.run([sys.executable, "run12.py", "plan", "-v"], cwd=R12, env=env, capture_output=True, text=True, encoding="utf-8")
    return [line.split() for line in out.stdout.splitlines()[1:]]


def test_every_block_holds_all_arms_of_its_tasks(plan):
    names = [name for _, name in plan]
    assert len(names) == len(set(names)) == 688
    blocks = {}
    for block, name in plan:
        task, arm, model, user = name.split("-")
        blocks.setdefault(block, {}).setdefault(task, []).append(arm)
    for block, tasks in blocks.items():
        assert len({tuple(arms) for arms in tasks.values()}) == 1, block


def decide(tmp_path, plan, failing, cost=None, change=lambda row: row):
    """failing: arm -> how many of every ten tasks fail all their hidden tests."""
    cost = {"none": 0.012, "short": 0.014, "old": 0.018, "new": 0.018, **(cost or {})}
    order = {}
    rows = []
    for _, name in plan:
        task, arm, model, user = name.split("-")
        n = order.setdefault(task, len(order))
        rows.append(change({"run": name, "right": True, "hidden_ok": 0 if n % 10 < failing[arm] else 4, "hidden": 4, "broke": 0, "weakened": [],
                            "asked": 1, "cost": cost[arm], "s": 60, "error": False}))
    (tmp_path / "work/runs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "work/runs/judged.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows if r), encoding="utf-8")
    return harness(tmp_path, "sum12.py").split("== decision")[1]


def test_a_tie_does_not_replace_the_text_unless_it_is_cheap(tmp_path, plan):
    out = decide(tmp_path, plan, {"none": 4, "short": 2, "old": 2, "new": 2})
    assert "met     1 " in out and "NOT MET 2a" in out
    assert "the OLD text stays" in out and "the sentences first" in out
    out = decide(tmp_path, plan, {"none": 4, "short": 2, "old": 2, "new": 2}, cost={"new": 0.0155})
    assert "the NEW text replaces the old one" in out


def test_a_better_text_still_fails_on_weakened_tests_or_on_sonnet(tmp_path, plan):
    better = {"none": 5, "short": 4, "old": 4, "new": 2}
    assert "the NEW text replaces the old one" in decide(tmp_path, plan, better)

    def weaken(row):
        return {**row, "weakened": ["tests/test_a.py"]} if row["run"] == plan[3][1] else row
    assert plan[3][1].split("-")[1] == "new"
    assert "the OLD text stays" in decide(tmp_path, plan, better, change=weaken)

    def worse_on_sonnet(row):
        return {**row, "hidden_ok": 0} if "-new-sonnet-" in row["run"] else row
    assert "the OLD text stays" in decide(tmp_path, plan, better, change=worse_on_sonnet)


def test_missing_runs_give_no_decision(tmp_path, plan):
    out = decide(tmp_path, plan, {"none": 5, "short": 4, "old": 4, "new": 2}, change=lambda row: None if row["run"] == plan[-1][1] else row)
    assert "INCOMPLETE" in out and "->" not in out


PERSONA = """
import json, user12
review = {"items": [{"ref": str(i), "verdict": "wrong", "critical": i < 2, "says": "keep `secret_name` and the_order"} for i in range(6)]
          + [{"ref": "q", "verdict": "open", "critical": False, "says": ""}], "missing": "empty input", "asks_missing": True}
print(json.dumps([user12.persona(t, review, "the_order", 0) for t in json.loads(open("tasks.json", encoding="utf-8").read() and json.dumps(list(user12.T)))]))
"""


def test_the_realistic_user_is_fixed_per_task_and_gives_no_hidden_names(tmp_path):
    first, again = (json.loads(harness(tmp_path, "-c", PERSONA)) for _ in range(2))
    assert first == again                                       # no draw depends on the arm, the run or the clock
    text = " ".join(answer for answer, _ in first)
    assert "secret_name" not in text and "a name of your choice" in text and "the_order" in text
    did = [step for _, log in first for step in log]
    assert {"say", "skip", "yours"} <= {step[2] for step in did}
    said = [step[2] == "say" for step in did if step[1] == "critical"]
    assert 0.8 < sum(said) / len(said) < 1                       # critical lines are answered nine times out of ten
    for answer, log in first:
        assert not ("Rest is fine" in answer and any(step[2] == "skip" for step in log))


def test_a_test_the_maintainers_rewrote_is_not_an_old_test_that_broke(tmp_path):
    """Rounds 10 and 11 counted it as one; a test whose file cannot be loaded without the change is neither hidden nor broken."""
    out = harness(tmp_path, "-c", "import json, build12\n"
                  "ok = {'t.py::new', 't.py::rewritten', 't.py::same', 'u.py::never_ran'}\n"
                  "print(json.dumps(build12.classify(ok, {'t.py::same'}, {'t.py::new': '', 't.py::rewritten': ''}, {'t.py::rewritten', 't.py::same', 'u.py::never_ran'})))")
    assert json.loads(out) == [["t.py::new", "t.py::rewritten"], ["t.py::same"], ["u.py::never_ran"]]


def test_a_test_must_fail_twice_to_count(tmp_path):
    """Tests that measure time or open ports fail now and then on a busy machine. That is not the agent's mistake."""
    tasks = json.loads((R12 / "tasks.json").read_text(encoding="utf-8"))
    task = next(t for t in tasks if len(t["hidden"]) >= 2)
    run = tmp_path / "work" / "runs" / (task["t"] + "-none-haiku-real")
    (run / "p").mkdir(parents=True)
    (run / "out.json").write_text(json.dumps({"result": "\udc4d", "total_cost_usd": 0.01, "wall": 1}), encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(run / "p")], check=True)
    out = harness(tmp_path, "-c", "import json, judge12 as j\n"
                  f"name = {run.name!r}\n"
                  f"x = j.T[{task['t']!r}]; kept = j.KEEP[{task['t']!r}]; old = set(kept['keep']) | set(kept['blocked']); h = x['hidden']\n"
                  "flaky = ({*old, *h[1:]}, {h[0]: 'too slow \\udc4d'})\n"
                  "print(json.dumps([[r['right'], r['hidden_ok'], r['broke']] for r in\n"
                  "                  (j.judge(name, [flaky]), j.judge(name, [flaky, (old | set(h), {})]), j.judge(name, [flaky, flaky]))]))")
    hidden = len(task["hidden"])
    assert json.loads(out) == [[False, hidden - 1, 0], [True, hidden, 0], [False, hidden - 1, 0]]


def test_the_cheaper_version_never_adopts_the_new_text(tmp_path):
    """Without the new text on Sonnet, rule 2c was not measured. A great result on Haiku must not hide that."""
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "scope").write_text("cheap\n", encoding="utf-8")
    lines = harness(tmp_path, "run12.py", "plan", "-v").splitlines()
    cheap = [line.split() for line in lines[1:]]
    assert lines[0].startswith("608 ")
    assert {name.split("-")[1] for _, name in cheap if "-sonnet-" in name} == {"none", "old"}
    out = decide(tmp_path, cheap, {"none": 5, "short": 4, "old": 4, "new": 0})
    assert "met     2a" in out and "INCOMPLETE" not in out
    assert "NOT MET 2c" in out and "the OLD text stays" in out

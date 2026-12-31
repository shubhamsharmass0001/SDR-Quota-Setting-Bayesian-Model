"""Build the public, server-free dashboard from saved synthetic forecasts only."""

import json
from pathlib import Path
import shutil

import pandas as pd

from src.app import demo, risk
from src.quota.assistant import answer_planning_question

APP = Path(__file__).resolve().parent
OUT = APP.parents[1] / ".cache" / "pages"
QUESTIONS = [
    "Which territories have the hardest targets?",
    "Which regions miss targets?",
    "How is previous sales volume associated with attainment?",
    "What changes if market potential gets 40% weight?",
    "Which targets warrant review?",
]


def encode(obj):
    return json.dumps(obj, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")


def generate():
    bundle = demo.read_reports()
    info = bundle["info"]
    assert info["source"] == "standalone_synthetic"
    (OUT / "reports").mkdir(parents=True, exist_ok=True)
    for q, base in bundle["reports"].items():
        samples = risk.samples(base)
        if not samples:
            raise ValueError(f"Missing joint forecast for {q}")
        (OUT / "reports" / f"{q}-joint.json").write_text(encode(samples))
        for name, weights in info["presets"].items():
            if weights == base["weights"]:
                report = base.copy()
                frame = pd.DataFrame(report["rows"])
            else:
                frame, report = demo.custom_plan(q, weights, base["goal"], base)
            report["calibration"] = risk.calibration(bundle["reports"], q)
            report["answers"] = {
                question: dict(answer_planning_question(question, frame, report["goal"], q, name),
                               question=question) for question in QUESTIONS
            }
            (OUT / "reports" / f"{q}-{name}.json").write_text(encode(report))
            if q == info["quarters"][-1] and name == "proposed_default":
                initial = report
        print(q, flush=True)
    for file in ("figtree.woff2", "Figtree-LICENSE.txt", "Lucide-LICENSE.txt"):
        shutil.copyfile(APP / "assets" / file, OUT / file)
    data = dict(info, icons=json.loads((APP / "assets/icons.json").read_text()),
                demoMode=True, staticDemo=True, questions=QUESTIONS)
    template = (APP / "pages.html").read_text()
    output = template.replace("/*STYLE*/", (APP / "workspace.css").read_text())
    output = output.replace("/*WORKSPACE*/", (APP / "risk.js").read_text() + (APP / "workspace.js").read_text())
    output = output.replace("/*INFO*/", encode(data)).replace("/*FIRST*/", encode(initial))
    (OUT / "index.html").write_text(output)
    (OUT / ".nojekyll").touch()


if __name__ == "__main__":
    generate()

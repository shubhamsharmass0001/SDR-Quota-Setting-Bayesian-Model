"""QuotaPlan — run with streamlit run src/app/dashboard.py."""

import base64
import json
import os
from importlib.util import find_spec
from pathlib import Path
import sys
from urllib.parse import urlsplit

import streamlit as st

APP = Path(__file__).resolve().parent
if str(APP.parents[1]) not in sys.path:
    sys.path.insert(0, str(APP.parents[1]))

from src.app import demo, risk

# Community Cloud mounts the checkout under /mount/src. During a rolling
# deployment the previous environment can still contain the sampler.
hostname = urlsplit(st.context.url or "").hostname or ""
DEMO_MODE = (
    Path("/mount/src") in APP.parents
    or hostname.endswith(".streamlit.app")
    or os.getenv("QUOTAPLAN_DEMO") == "1"
    or find_spec("pymc") is None
)

st.set_page_config(page_title="QuotaPlan · Sales planning", page_icon="📊", layout="wide")
assets = APP / "assets"
font = base64.b64encode((assets / "figtree.woff2").read_bytes()).decode()
st.html("""<style>
@font-face{font-family:Figtree;font-style:normal;font-weight:300 900;font-display:swap;
src:url(data:font/woff2;base64,""" + font + """) format('woff2')}
[data-testid="stHeader"],[data-testid="stToolbar"],[data-testid="stDecoration"]{display:none}
[data-testid="stMainBlockContainer"]{padding:0!important;max-width:none!important}
[data-testid="stAppViewContainer"]{background:#ded8d8}
[data-testid="stVerticalBlock"]{gap:0}
</style>""")


@st.cache_data(show_spinner=False, max_entries=4)
def panel(mode, version):
    from src.app.planning import load_panel
    return load_panel(mode)


@st.cache_resource(show_spinner=False, max_entries=1)
def reports(version):
    # Read-only public reports. Custom plans and uploads stay in session_state.
    return demo.read_reports()


def new_panel(mode):
    if DEMO_MODE:
        if mode not in ("auto", "synthetic"):
            raise FileNotFoundError("Only synthetic data is bundled.")
        return None, {**saved["info"], "mode": mode}

    from src.app.planning import source_version
    return panel(mode, source_version(mode))


def calculate(candidate, quarter, weights, goal=None, fit=False):
    ds, info = candidate
    if quarter not in info["quarters"][1:]:
        raise ValueError("Choose a quarter with prior sales.")
    if DEMO_MODE:
        if fit:
            raise ValueError("Model fitting is available in the full local installation.")
        report = saved["reports"][quarter]
        if weights == report["weights"] and goal in (None, report["goal"]):
            return None, report
        return demo.custom_plan(quarter, weights, goal, report)

    from src.app.planning import build_plan
    return build_plan(ds, quarter, weights, goal, fit=fit)


def receive():
    req = state.planner.request
    state.action = req


if DEMO_MODE:
    saved = reports(demo.SNAPSHOT.stat().st_mtime_ns)

state = st.session_state
if state.get("demo_mode") != DEMO_MODE:
    state.pop("panel", None)
    state.pop("answer", None)
    state.demo_mode = DEMO_MODE
req = state.pop("action", {})
kind = req.get("kind")
if "panel" not in state:
    try:
        state.panel = new_panel("auto")
    except (ValueError, FileNotFoundError):
        state.panel = new_panel("synthetic")
        state.source_error = "The project export could not be loaded. Using the standalone sample."
    ds, info = state.panel
    state.plan = calculate(state.panel, info["quarters"][-1], info["presets"]["proposed_default"])

ds, info = state.panel
frame, plan = state.plan
initial_view = "Risk lab" if st.query_params.get("view") == "risk" else "Dashboard"
response = {"page": req.get("page", initial_view), "error": state.pop("source_error", None)}
try:
    if kind in ("plan", "source", "quarter", "fit"):
        candidate = state.panel
        if kind == "source":
            mode = req["mode"]
            candidate = new_panel(mode)
        _, details = candidate
        quarter = details["quarters"][-1] if kind == "source" else req.get("quarter", plan["quarter"])
        weights = details["presets"]["proposed_default"] if kind == "source" else req.get("weights", plan["weights"])
        goal = plan["goal"] if kind == "fit" else req.get("goal")
        state.plan = calculate(candidate, quarter, weights, goal, fit=kind == "fit")
        state.panel = candidate
        state.pop("answer", None)
        response["notice"] = {"plan": "Allocation updated", "source": "Source updated",
                              "quarter": "Quarter updated", "fit": "Forecast complete"}[kind]
        if kind == "fit" and state.plan[1]["diagnostics"]["status"] == "UNAVAILABLE":
            response["error"] = state.plan[1]["diagnostics"]["reason"]
    elif kind == "ask":
        import pandas as pd
        from src.quota.assistant import answer_planning_question
        if frame is None:
            frame = pd.DataFrame(plan["rows"])
        state.answer = answer_planning_question(req["question"], frame, plan["goal"],
                                                plan["quarter"], method_label="active plan")
        state.answer["question"] = req["question"]
    elif kind == "upload":
        from src.app.planning import validate_preview
        state.preview = validate_preview(req)
except FileNotFoundError:
    response["error"] = "The sfe_v1 export is missing. The active data source has not changed."
except Exception as exc:
    response["error"] = str(exc) or "Could not process this request."

if state.panel[1]["source"] == "standalone_synthetic":
    archive = saved if DEMO_MODE else reports(demo.SNAPSHOT.stat().st_mtime_ns)
    active = state.plan[1]
    snapshot = archive["reports"].get(active["quarter"])
    if snapshot and (DEMO_MODE or active["diagnostics"].get("bundled_demo")):
        response["joint"] = risk.samples(snapshot)
        response["calibration"] = risk.calibration(archive["reports"], active["quarter"])

workspace = st.components.v2.component(
    "quota_workspace",
    html='<div id="quota"></div>',
    css=(APP / "workspace.css").read_text(),
    js=(APP / "risk.js").read_text() + (APP / "workspace.js").read_text(),
)
workspace(
    key="planner", on_request_change=receive,
    data={**state.panel[1], **state.plan[1], **response, "demoMode": DEMO_MODE, "answer": state.get("answer"),
          "preview": state.get("preview"), "icons": json.loads((assets / "icons.json").read_text())},
)

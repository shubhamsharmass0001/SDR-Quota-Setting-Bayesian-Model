"""QuotaPlan — run with streamlit run src/app/dashboard.py."""

import base64
import json
from pathlib import Path
import sys

import streamlit as st

APP = Path(__file__).resolve().parent
if str(APP.parents[1]) not in sys.path:
    sys.path.insert(0, str(APP.parents[1]))

from src.app.planning import build_plan, load_panel, source_version, validate_preview
from src.quota.assistant import answer_planning_question

st.set_page_config(page_title="QuotaPlan · Sales planning", page_icon="📊", layout="wide")
assets = APP / "assets"
font = base64.b64encode((assets / "figtree.woff2").read_bytes()).decode()
st.html("""<style>
@font-face{font-family:Figtree;font-style:normal;font-weight:300 900;font-display:swap;
src:url(data:font/woff2;base64,""" + font + """) format('woff2')}
[data-testid="stHeader"],[data-testid="stToolbar"],[data-testid="stDecoration"]{display:none}
[data-testid="stMainBlockContainer"]{padding:0!important;max-width:none!important}
[data-testid="stAppViewContainer"]{background:#eeeafa}
[data-testid="stVerticalBlock"]{gap:0}
</style>""")


@st.cache_data(show_spinner=False, max_entries=4)
def panel(mode, version):
    return load_panel(mode)


def receive():
    req = state.planner.request
    state.action = req


state = st.session_state
req = state.pop("action", {})
kind = req.get("kind")
if "panel" not in state:
    try:
        state.panel = panel("auto", source_version("auto"))
    except (ValueError, FileNotFoundError):
        state.panel = panel("synthetic", ())
        state.source_error = "The project export could not be loaded. Using the standalone sample."
    ds, info = state.panel
    state.plan = build_plan(ds, info["quarters"][-1], info["presets"]["proposed_default"])

ds, info = state.panel
frame, plan = state.plan
response = {"page": req.get("page", "Dashboard"), "error": state.pop("source_error", None)}
try:
    if kind in ("plan", "source", "quarter", "fit"):
        candidate = state.panel
        if kind == "source":
            mode = req["mode"]
            candidate = panel(mode, source_version(mode))
        dataset, details = candidate
        quarter = details["quarters"][-1] if kind == "source" else req.get("quarter", plan["quarter"])
        if quarter not in details["quarters"][1:]:
            raise ValueError("Choose a quarter with prior sales.")
        weights = details["presets"]["proposed_default"] if kind == "source" else req.get("weights", plan["weights"])
        goal = plan["goal"] if kind == "fit" else req.get("goal")
        state.plan = build_plan(dataset, quarter, weights, goal, fit=kind == "fit")
        state.panel = candidate
        state.pop("answer", None)
        response["notice"] = {"plan": "Allocation updated", "source": "Source updated",
                              "quarter": "Quarter updated", "fit": "Forecast complete"}[kind]
        if kind == "fit" and state.plan[1]["diagnostics"]["status"] == "UNAVAILABLE":
            response["error"] = state.plan[1]["diagnostics"]["reason"]
    elif kind == "ask":
        state.answer = answer_planning_question(req["question"], frame, plan["goal"],
                                                plan["quarter"], method_label="active plan")
        state.answer["question"] = req["question"]
    elif kind == "upload":
        state.preview = validate_preview(req)
except FileNotFoundError:
    response["error"] = "The sfe_v1 export is missing. The active data source has not changed."
except Exception as exc:
    response["error"] = str(exc) or "Could not process this request."

workspace = st.components.v2.component(
    "quota_workspace",
    html='<div id="quota"></div>',
    css=(APP / "workspace.css").read_text(),
    js=(APP / "workspace.js").read_text(),
)
workspace(
    key="planner", on_request_change=receive,
    data={**state.panel[1], **state.plan[1], **response, "answer": state.get("answer"),
          "preview": state.get("preview"), "icons": json.loads((assets / "icons.json").read_text())},
)

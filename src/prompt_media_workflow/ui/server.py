from __future__ import annotations

import html
import json
from typing import Any

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from prompt_media_workflow.config import apply_render_profile, load_dotenv, load_internal_config
from prompt_media_workflow.models import IntakeRequest
from prompt_media_workflow.orchestrator.runner import WorkflowRunner

load_dotenv()

app = FastAPI(title="Prompt Media Workflow UI")

ARTIFACTS_DIR = Path("artifacts")
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/artifacts", StaticFiles(directory=ARTIFACTS_DIR), name="artifacts")


def _run_pipeline(prompt: str, medium: str | None, answers: dict[str, str] | None, profile: str) -> dict[str, Any]:
    config = load_internal_config()
    apply_render_profile(config, profile)
    runner = WorkflowRunner(app_config=config)
    request = IntakeRequest(raw_prompt=prompt, user_medium_hint=medium)
    return runner.run_text_pipeline(request, answers=answers)


def _needs_clarification(result: dict[str, Any]) -> bool:
    analysis = result.get("analysis") or {}
    clarification = result.get("clarification") or {}
    return (
        analysis.get("next_action") == "ask"
        and bool(clarification.get("questions"))
    )


def _render_layout(body: str, prompt: str = "", answers_json: str = "{}", medium: str | None = None, quality: str = "fast") -> HTMLResponse:
    return HTMLResponse(
        f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Prompt Media Workflow</title>
  <style>
    body {{ font-family: sans-serif; margin: 2rem auto; max-width: 720px; background: #0f172a; color: #e2e8f0; }}
    a, button {{ cursor: pointer; }}
    .card {{ background: #1e293b; padding: 1.5rem; border-radius: 12px; box-shadow: 0 10px 30px rgba(0,0,0,0.3); }}
    .field {{ margin-bottom: 1rem; display: flex; flex-direction: column; }}
    label {{ font-weight: 600; margin-bottom: 0.25rem; }}
    input, select, textarea {{ border-radius: 8px; border: none; padding: 0.75rem; font-size: 1rem; background: #0f172a; color: #e2e8f0; }}
    textarea {{ min-height: 120px; }}
    .btn {{ padding: 0.75rem 1.5rem; border: none; border-radius: 999px; background: linear-gradient(135deg,#2563eb,#a855f7); color: white; font-weight: 600; }}
    .answers, .summary {{ margin-top: 1.5rem; }}
    .summary ul {{ padding-left: 1.25rem; }}
    .thumb img {{ width: 100%; max-width: 320px; border-radius: 10px; box-shadow: 0 8px 20px rgba(0,0,0,0.4); margin-top: 0.5rem; }}
    #progress {{ display:none; position:fixed; inset:0; background:rgba(15,23,42,0.9); color:#f8fafc; z-index:10; align-items:center; justify-content:center; flex-direction:column; gap:1rem; }}
    .bar {{ width:240px; height:10px; border-radius:999px; background:#1e293b; overflow:hidden; }}
    .bar span {{ display:block; width:60%; height:100%; background:linear-gradient(90deg,#2563eb,#a855f7); animation:pulse 1.5s infinite; }}
    @keyframes pulse {{ 0%{{transform:translateX(-100%);}} 50%{{transform:translateX(10%);}} 100%{{transform:translateX(200%);}} }}
  </style>
  <script>
    function attachProgress(formId){{
      const form = document.getElementById(formId);
      if(!form) return;
      form.addEventListener('submit', function() {{
        const overlay = document.getElementById('progress');
        if(overlay) overlay.style.display = 'flex';
      }});
    }}
    window.addEventListener('DOMContentLoaded', function() {{
      attachProgress('prompt-form');
      attachProgress('clarification-form');
    }});
  </script>
</head>
<body>
  <h1>Prompt Media Workflow</h1>
  <div id="progress">
    <div>Processing workflow...</div>
    <div class="bar"><span></span></div>
    <div style="font-size:0.9rem;opacity:0.8;">Large prompts may take a minute</div>
  </div>
  {body}
</body>
</html>""",
    )


def _render_prompt_form(prompt: str = "", medium: str | None = None, answers_json: str = "{}", quality: str = "fast") -> HTMLResponse:
    medium_options = "".join(
        f'<option value="{value}" {"selected" if medium == value else ""}>{label}</option>'
        for value, label in (("image", "Image"), ("video", "Video"))
    )
    quality_options = "".join(
        f'<option value="{value}" {"selected" if quality == value else ""}>{label}</option>'
        for value, label in (("fast", "Fast (SD-Turbo)"), ("high", "High Quality (SDXL-Turbo)"))
    )
    return _render_layout(
        f"""
        <div class="card">
          <form id="prompt-form" action="/workflow" method="post">
            <div class="field">
              <label for="prompt">Prompt</label>
              <textarea id="prompt" name="prompt" required>{html.escape(prompt)}</textarea>
            </div>
            <div class="field">
              <label for="medium">Medium</label>
              <select id="medium" name="medium">
                <option value="">Auto</option>
                {medium_options}
              </select>
            </div>
            <div class="field">
              <label for="quality">Render Profile</label>
              <select id="quality" name="quality">
                {quality_options}
              </select>
            </div>
            <input type="hidden" name="answers_json" value="{html.escape(answers_json)}" />
            <button class="btn" type="submit">Start Workflow</button>
          </form>
        </div>
        """,
        prompt=prompt,
        medium=medium,
        answers_json=answers_json,
        quality=quality,
    )


def _render_question_form(result: dict[str, Any], prompt: str, medium: str | None, answers: dict[str, str], quality: str) -> HTMLResponse:
    clarification = result.get("clarification") or {}
    questions = clarification.get("questions") or []
    questions_html = ""
    for question in questions:
        field = question.get("field")
        if not field:
            continue
        label = question.get("question") or field
        if field in answers:
            continue
        questions_html += f"""
        <div class="field">
          <label for="answer__{field}">{html.escape(label)}</label>
          <input type="text" id="answer__{field}" name="answer__{field}" />
        </div>
        """
    answer_list = "".join(f"<li><strong>{html.escape(k)}:</strong> {html.escape(v)}</li>" for k, v in answers.items())
    return _render_layout(
        f"""
        <div class="card">
          <h2>We need a bit more detail</h2>
          <form id="clarification-form" action="/workflow" method="post">
            {questions_html or "<p>All questions answered. Submit to continue.</p>"}
            <input type="hidden" name="prompt" value="{html.escape(prompt)}" />
            <input type="hidden" name="medium" value="{html.escape(medium or '')}" />
            <input type="hidden" name="answers_json" value="{html.escape(json.dumps(answers))}" />
            <input type="hidden" name="quality" value="{html.escape(quality)}" />
            <button class="btn" type="submit">Continue</button>
          </form>
          <div class="answers">
            <h3>Current answers</h3>
            <ul>{answer_list or "<li>None yet</li>"}</ul>
          </div>
        </div>
        """,
        prompt=prompt,
        medium=medium,
        answers_json=json.dumps(answers),
        quality=quality,
    )


def _render_summary(result: dict[str, Any], answers: dict[str, str], quality: str) -> HTMLResponse:
    workflow = result.get("workflow") or {}
    analysis = result.get("analysis") or {}
    brief = result.get("brief") or {}
    candidates = result.get("candidates") or []
    critic = result.get("critic") or {}
    answer_list = "".join(f"<li><strong>{html.escape(k)}:</strong> {html.escape(v)}</li>" for k, v in answers.items())
    candidate_list = ""
    for candidate in candidates:
        cid = candidate.get("candidate_id", "")
        asset = candidate.get("asset_uri", "")
        backend = candidate.get("backend") or "local"
        relative_asset = asset.lstrip("./")
        img_html = f'<div class="thumb"><img src="/{html.escape(relative_asset)}" alt="{html.escape(cid)}" /><div><a href="/{html.escape(relative_asset)}" download>Download</a></div></div>' if asset else ""
        candidate_list += f"<li><strong>{html.escape(cid)}:</strong> {html.escape(asset)} ({html.escape(backend)}) {img_html}</li>"
    summary_html = f"""
    <div class="card summary">
      <h2>Workflow Complete</h2>
      <p><strong>ID:</strong> {html.escape(workflow.get('workflow_id','n/a'))} &middot;
         <strong>Medium:</strong> {html.escape(analysis.get('medium','n/a'))} &middot;
         <strong>Use case:</strong> {html.escape(analysis.get('use_case','n/a'))} &middot;
         <strong>Profile:</strong> {html.escape(quality)}</p>
      <p><strong>Subject:</strong> {html.escape((brief.get('subject') or {}).get('description','n/a'))} &middot;
         <strong>Setting:</strong> {html.escape((brief.get('setting') or {}).get('location','n/a'))}</p>
      <div class="answers">
        <h3>Clarification Answers</h3>
        <ul>{answer_list or "<li>No extra details provided</li>"}</ul>
      </div>
      <div>
        <h3>Candidates</h3>
        <ul>{candidate_list or "<li>No candidates generated</li>"}</ul>
      </div>
      <div>
        <h3>Critic</h3>
        <p>{html.escape(critic.get('recommendation','n/a'))}: {html.escape(critic.get('refinement_instruction',''))}</p>
      </div>
      <div style="margin-top:1rem;">
        <a class="btn" href="/">Start another workflow</a>
      </div>
    </div>
    """
    return _render_layout(summary_html)


@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    return _render_prompt_form()


@app.post("/workflow", response_class=HTMLResponse)
async def workflow(request: Request) -> HTMLResponse:
    form = await request.form()
    quality = (form.get("quality") or "fast").strip() or "fast"
    prompt = (form.get("prompt") or "").strip()
    if not prompt:
        return _render_prompt_form(quality=quality)
    medium = (form.get("medium") or "").strip() or None
    answers_json = form.get("answers_json") or "{}"
    try:
        answers: dict[str, str] = json.loads(answers_json) if answers_json else {}
    except json.JSONDecodeError:
        answers = {}
    new_answers: dict[str, str] = {}
    for key, value in form.multi_items():
        if key.startswith("answer__"):
            field = key.split("answer__", 1)[1]
            text = value.strip()
            if field and text:
                new_answers[field] = text
    if new_answers:
        answers.update(new_answers)
    result = _run_pipeline(prompt, medium, answers or None, quality)
    if _needs_clarification(result):
        return _render_question_form(result, prompt, medium, answers, quality)
    return _render_summary(result, answers, quality)

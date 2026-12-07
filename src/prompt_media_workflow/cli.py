from __future__ import annotations

import argparse
import json

from prompt_media_workflow.config import apply_render_profile, load_dotenv, load_internal_config
from prompt_media_workflow.models import IntakeRequest
from prompt_media_workflow.orchestrator.runner import WorkflowRunner


def _collect_answers(clarification: dict, existing_answers: dict[str, str]) -> dict[str, str]:
    answers: dict[str, str] = {}
    questions = clarification.get("questions") or []
    if not questions:
        return answers
    print("Additional details needed before generating:")
    for question in questions:
        field = question.get("field")
        prompt = question.get("question") or ""
        if not field or not prompt:
            continue
        if field in existing_answers:
            print(f"- {prompt} (already provided: {existing_answers[field]})")
            continue
        user_input = input(f"- {prompt} ").strip()
        if user_input:
            answers[field] = user_input
    return answers


def _parse_seed_answers(pairs: list[str]) -> tuple[dict[str, str], list[tuple[str, str]]]:
    answers: dict[str, str] = {}
    history: list[tuple[str, str]] = []
    for pair in pairs:
        if "=" not in pair:
            print(f"Skipping answer '{pair}': expected FIELD=VALUE format")
            continue
        field, value = pair.split("=", 1)
        field = field.strip()
        value = value.strip()
        if not field or not value:
            print(f"Skipping answer '{pair}': empty field or value")
            continue
        answers[field] = value
        history.append((field, value))
    return answers, history


def _print_summary(result: dict, answer_history: list[tuple[str, str]]) -> None:
    analysis = result.get("analysis") or {}
    brief = result.get("brief") or {}
    workflow = result.get("workflow") or {}
    print("\n=== Workflow Summary ===")
    print(f"Workflow ID: {workflow.get('workflow_id')}")
    print(f"Medium: {analysis.get('medium')} | Use case: {analysis.get('use_case')} | Next action: {analysis.get('next_action')}")
    subject = (brief.get("subject") or {}).get("description")
    setting = (brief.get("setting") or {}).get("location")
    print(f"Brief subject: {subject or 'n/a'} | Setting: {setting or 'n/a'} | Mood: {brief.get('mood')}")
    if answer_history:
        print("Answered clarifications:")
        for field, value in answer_history:
            print(f"  - {field}: {value}")
    candidates = result.get("candidates") or []
    if candidates:
        print("Generated candidates:")
        for candidate in candidates:
            cid = candidate.get("candidate_id")
            asset = candidate.get("asset_uri")
            backend = candidate.get("backend") or "local"
            print(f"  - {cid}: {asset} ({backend})")
    critic = result.get("critic") or {}
    if critic:
        print("Critic recommendation:")
        print(f"  - {critic.get('recommendation')} -> {critic.get('refinement_instruction')}")


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Prompt media workflow prototype")
    parser.add_argument("prompt", help="Raw user prompt")
    parser.add_argument("--medium", choices=["image", "video"], default=None)
    parser.add_argument("--answer", action="append", default=[], metavar="FIELD=VALUE", help="Seed clarification answers")
    parser.add_argument("--quality", choices=["fast", "high"], default="fast", help="Render profile: fast (SD-Turbo) or high (SDXL-Turbo)")
    parser.add_argument("--raw-output", action="store_true", help="Print raw JSON output instead of summary")
    args = parser.parse_args()

    request = IntakeRequest(raw_prompt=args.prompt, user_medium_hint=args.medium)
    config = load_internal_config()
    apply_render_profile(config, args.quality)
    runner = WorkflowRunner(app_config=config)
    answers, answer_history = _parse_seed_answers(args.answer)
    answers = answers or None
    result: dict | None = None
    while True:
        result = runner.run_text_pipeline(request, answers=answers)
        analysis = (result or {}).get("analysis") or {}
        clarification = (result or {}).get("clarification")
        needs_answers = (
            analysis.get("next_action") == "ask"
            and clarification
            and (clarification.get("questions") or [])
        )
        if not needs_answers:
            break
        merged_answers = answers.copy() if isinstance(answers, dict) else {}
        collected = _collect_answers(clarification, merged_answers)
        if not collected:
            print("No clarification answers provided; continuing with existing information.")
            break
        merged_answers.update(collected)
        answers = merged_answers
        answer_history.extend(collected.items())
    if result is None:
        raise RuntimeError("Workflow runner did not produce a result")
    if args.raw_output:
        print(json.dumps(result, indent=2))
    else:
        _print_summary(result, answer_history)


if __name__ == "__main__":
    main()

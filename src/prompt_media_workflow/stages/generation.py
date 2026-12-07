from __future__ import annotations

from prompt_media_workflow.models import CandidateRecord, CreativeBrief, ShotPlan, WorkflowRecord
from prompt_media_workflow.tools.generate_image_candidates import generate_image_candidates


def generate_candidates(
    workflow: WorkflowRecord,
    brief: CreativeBrief,
    shot_plan: ShotPlan | None = None,
    candidate_count: int = 4,
    backend: str | None = None,
    model_name: str | None = None,
    width: int = 1024,
    height: int = 1024,
    quality: str | None = None,
    background: str | None = None,
    output_format: str | None = "png",
    diffusers_config: dict | None = None,
    default_negative_prompt: list[str] | None = None,
) -> list[CandidateRecord]:
    negative_terms: list[str] = []
    if brief.negative_prompt:
        negative_terms.extend(brief.negative_prompt)
    if default_negative_prompt:
        for term in default_negative_prompt:
            if term not in negative_terms:
                negative_terms.append(term)
    response = generate_image_candidates(
        workflow_id=workflow.workflow_id,
        brief_id=brief.brief_id,
        medium=brief.medium,
        candidate_count=candidate_count,
        prompt=brief.generation_prompt,
        negative_prompt=negative_terms,
        shot_plan_id=shot_plan.shot_plan_id if shot_plan else None,
        backend=backend,
        model=model_name,
        width=width,
        height=height,
        quality=quality,
        background=background,
        output_format=output_format,
        diffusers_config=diffusers_config,
    )
    candidates: list[CandidateRecord] = []
    for record in response.get("generated_candidates", []):
        candidates.append(
            CandidateRecord(
                candidate_id=record["candidate_id"],
                workflow_id=workflow.workflow_id,
                medium=brief.medium,
                brief_id=brief.brief_id,
                shot_plan_id=shot_plan.shot_plan_id if shot_plan else None,
                parent_candidate_id=record.get("parent_candidate_id"),
                prompt_version=workflow.current_prompt_version,
                generation_stage="initial",
                input_references=record.get("input_references", []),
                asset_uri=record["asset_uri"],
                thumbnail_uri=record.get("thumbnail_uri"),
                seed=record.get("seed"),
                backend=record.get("backend"),
                model=record.get("model"),
                critic_score=None,
                status="generated",
            )
        )
    return candidates

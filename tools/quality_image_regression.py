"""Create private, offline real-image regression journals; never generate images.

Use the actual backend submission, local image and SHA-bound human observations.
A historical score is not a hard-goal observation or proof of improvement.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def read_json(path):
    from ds.core.json_input import strict_json_loads
    return strict_json_loads(Path(path).read_text(encoding="utf-8"))


def historical_records(directory):
    directory = Path(directory)
    prompts = {(r["task_id"], r["variant"]): r for r in read_json(directory / "prompts.json")["images"]}
    reveal = read_json(directory / "reveal.json")
    observations = {r["id"]: r for r in read_json(directory / "review.json")["blind_observations"]}
    records = []
    score_totals = {"baseline": 0, "coordinated": 0}
    task_scores = {}
    for row in reveal["records"]:
        key = (row["task_id"], row["variant"])
        prompt, observation = prompts[key], observations[row["anonymous_id"]]
        score_totals[row["variant"]] += observation["total"]
        task_scores.setdefault(row["task_id"], {})[row["variant"]] = observation["total"]
        records.append({
            "task_id": row["task_id"], "variant": row["variant"], "anonymous_id": row["anonymous_id"],
            "generator": reveal["generator"], "date": reveal["date"], "backend_parameters": None,
            "seed_control": reveal["seed_control"], "compiler_commit": None, "compiled_prompt": prompt["prompt"],
            "actual_prompt": None, "artifact_sha256": None, "image_url": row["url"],
            "reported_image_size": row["actual_size"], "observation": observation,
            "hard_goals": "unknown",
        })
    wins = {"baseline": 0, "coordinated": 0, "tie": 0}
    for scores in task_scores.values():
        diff = scores["coordinated"] - scores["baseline"]
        wins["coordinated" if diff > 0 else "baseline" if diff < 0 else "tie"] += 1
    return {"schema_version": 1, "scope": "historical_single_sample_manual_review",
            "selection_policy": reveal["selection_policy"], "records": records,
            "score_totals": score_totals, "wins": wins, "conclusion": "insufficient_for_stable_improvement"}


def record_run(*, task, variant, attempt, compiler_commit, backend, parameters, reviewer,
               scene, handoff, image, actual_prompt, observations, measurements=None, artifact_aspect="exact",
               backend_profile=None):
    """Validate observations against the existing review, not a second scoring system."""
    from ds.frame_review import review_frame
    if not re.fullmatch(r"[0-9a-f]{40}", compiler_commit):
        raise ValueError("compiler commit must be the exact 40-character Git SHA used for generation")
    if any(not isinstance(value, str) or not value.strip()
           for value in (task, variant, attempt, backend, reviewer)):
        raise ValueError("task, variant, attempt, backend and reviewer must be explicit")
    if parameters is not None and not isinstance(parameters, dict):
        raise ValueError("backend parameters must be an object or null (unknown)")
    if backend_profile is not None and not isinstance(backend_profile, dict):
        raise ValueError("backend profile must be the original JSON object used by compile --backend")
    # Read the bytes supplied explicitly by the operator, including line endings.
    prompt_bytes = Path(actual_prompt).read_bytes()
    prompt = prompt_bytes.decode("utf-8")
    if not prompt.strip():
        raise ValueError("actual submitted prompt must not be empty")
    reviewed = review_frame(scene, observations, handoff=handoff, artifact_image=image,
                            artifact_aspect=artifact_aspect, measurements=measurements, backend_profile=backend_profile)
    if reviewed.get("observation_binding") != "local_digest_match":
        raise ValueError("observations must bind the actual local image SHA")
    # An issue (e.g. wrong size) is retained as a failed delivery record, not
    # excluded from the journal; only missing/stale identity is rejected.
    return {"schema_version": 1, "scope": "manual_actual_image_regression_record",
            "provenance": "operator_supplied_backend_submission_not_backend_attestation",
            "task_id": task, "variant": variant, "attempt": attempt, "reviewer": reviewer,
            "compiler_commit": compiler_commit, "generator": backend, "backend_parameters": parameters,
            "backend_profile_sha256": (handoff["backend_profile_sha256"]
                                       if reviewed["handoff_admission"]["preflight_replayed"] else None),
            "source_scene_sha256": handoff["source_scene_sha256"],
            "handoff_sha256": reviewed["handoff_admission"]["receipt_sha256"],
            "compiled_prompt": handoff.get("prompt"), "actual_prompt": prompt,
            "actual_prompt_sha256": sha256(prompt_bytes).hexdigest(),
            "actual_prompt_matches_handoff": prompt == handoff.get("prompt"),
            "artifact_file": str(image), "artifact_sha256": reviewed["artifact"]["sha256"],
            "artifact": reviewed["artifact"], "observations": observations, "review": reviewed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    historical = sub.add_parser("historical", help="join existing historical observations without inventing missing data")
    historical.add_argument("--directory", type=Path, default=ROOT / "evaluation/blind-review")
    record = sub.add_parser("record", help="record one actual generated image (including failed/incomplete reviews)")
    for flag in ("task", "variant", "attempt", "compiler-commit", "backend", "reviewer",
                 "scene", "handoff", "image", "actual-prompt", "observations"):
        record.add_argument("--" + flag, required=True)
    record.add_argument("--backend-profile", help="Original JSON profile used for compile --backend; separate from generator label")
    record.add_argument("--parameters", help="JSON file of actual backend parameters; omit if not available")
    record.add_argument("--artifact-aspect", choices=("exact", "nearest-pixel"), default="exact")
    group = record.add_mutually_exclusive_group()
    group.add_argument("--measure", help="same JSON file used for frame-review")
    group.add_argument("--measure-figures", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "historical":
            result = historical_records(args.directory)
        else:
            backend_profile = read_json(args.backend_profile) if args.backend_profile else None
            if args.backend_profile and not isinstance(backend_profile, dict):
                raise ValueError("backend profile must be the original JSON object used by compile --backend")
            result = record_run(task=args.task, variant=args.variant, attempt=args.attempt,
                                compiler_commit=args.compiler_commit, backend=args.backend,
                                parameters=read_json(args.parameters) if args.parameters else None,
                                reviewer=args.reviewer, scene=read_json(args.scene), handoff=read_json(args.handoff),
                                image=args.image, actual_prompt=args.actual_prompt, observations=read_json(args.observations),
                                measurements="figures" if args.measure_figures else read_json(args.measure) if args.measure else None,
                                artifact_aspect=args.artifact_aspect, backend_profile=backend_profile)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"record error: {error}\n")


if __name__ == "__main__":
    main()

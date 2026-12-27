"""Prepare/collect offline blinded original-image pairs. Never call a renderer.

Existing frame-review / quality_image_regression remain the acceptance contract.
This companion only locks a common benchmark, creates exact CLI submissions,
blind IDs and manual common review, and reports non-compensatory comparisons.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import re
import secrets
import shutil
import subprocess
import sys

VARIANTS = ('baseline', 'candidate')
AXES = ('准确', '协调', '克制', '生动', '独特')
HARD = ('作者事实与景别', '头脚及指定边界完整', '人体比例与接触', '光影物理关系', '首读与视觉主次', '画幅')
TERMINAL = {'compile_blocked', 'generation_failed', 'generated'}


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def dump(path, value, *, replace=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not replace:
        with path.open('x', encoding='utf-8') as f:
            json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write('\n')
    else:
        tmp = path.with_suffix('.tmp')
        with tmp.open('x', encoding='utf-8') as f:
            json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write('\n')
        tmp.replace(path)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def git(checkout, *args):
    return subprocess.check_output(['git', *args], cwd=checkout, text=True).strip()


def checkout_identity(path):
    path = Path(path).resolve(strict=True)
    if git(path, 'status', '--porcelain'):
        raise ValueError(f'checkout is not clean: {path}')
    commit = git(path, 'rev-parse', 'HEAD')
    if not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError('exact checkout commit required')
    return {'path': str(path), 'commit': commit}


def ds_run(identity, args, out):
    """Bind exact checkout; don't let editable package point elsewhere."""
    checkout = identity['path']
    if checkout_identity(checkout) != identity:
        raise ValueError('compiler checkout moved')
    proc = subprocess.run([sys.executable, '-m', 'ds', *map(str, args)], cwd=checkout,
                          env=dict(os.environ, PYTHONPATH=os.pathsep.join([checkout, os.environ.get("PYTHONPATH", "")])),
                          capture_output=True, timeout=120)
    Path(out).write_bytes(proc.stdout)
    Path(out).with_suffix('.stderr').write_bytes(proc.stderr)
    try:
        data = json.loads(proc.stdout)
    except (UnicodeDecodeError, ValueError):
        data = None
    return proc.returncode, data


def compile_task(task, identity, dest):
    """No manual edits, overrides, fallback choose or accept-prose."""
    dest.mkdir(parents=True, exist_ok=False)
    report, scene, handoff = [dest / n for n in ('create-report.json', 'scene.json', 'handoff.json')]
    args = ('create', task['brief'], '--count', '3', '--json', '--out', report)
    try:
        rc, response = ds_run(identity, args, dest / 'create.stdout.json')
        if rc != 0 or not report.exists():
            return {'status': 'blocked', 'stage': 'create', 'returncode': rc,
                    'response': response, 'dir': str(dest)}
        created = load(report)
        if created.get('delivery_status') != 'ready':
            return {'status': 'blocked', 'stage': 'create', 'delivery_status': created.get('delivery_status'),
                    'dir': str(dest)}
        rc, response = ds_run(identity, ('choose', report, '--number', '1', '--json', '--out', scene),
                              dest / 'choose.stdout.json')
        if rc != 0 or not scene.exists():
            return {'status': 'blocked', 'stage': 'choose', 'returncode': rc, 'response': response, 'dir': str(dest)}
        rc, response = ds_run(identity, ('compile', scene, '--delivery', '--require-coordination', '--handoff', '--json', '--out', handoff),
                              dest / 'compile.stdout.json')
        if rc != 0 or not handoff.exists():
            return {'status': 'blocked', 'stage': 'compile', 'returncode': rc, 'response': response, 'dir': str(dest)}
        value = load(handoff)
        if value.get('status') != 'admitted' or not value.get('ok') or not isinstance(value.get('prompt'), str) or not value['prompt']:
            return {'status': 'blocked', 'stage': 'compile_admission', 'dir': str(dest)}
        prompt = dest / 'compiled-prompt.txt'
        prompt.write_bytes(value['prompt'].encode('utf-8'))
        if value.get('aspect_ratio') != task['aspect_ratio']:
            return {'status': 'blocked', 'stage': 'brief_aspect_mismatch', 'actual_declared_aspect': value.get('aspect_ratio'), 'dir': str(dest)}
        return {'status': 'admitted', 'dir': str(dest), 'prompt_path': str(prompt),
                'prompt_sha256': digest(prompt), 'scene_sha256': digest(scene), 'handoff_sha256': digest(handoff)}
    except subprocess.TimeoutExpired:
        return {'status': 'blocked', 'stage': 'compiler_timeout', 'dir': str(dest)}


def make_slots(tasks, attempts, blind_seed, backend_seed_base=None):
    """Random pair order, randomized within-pair arms; no seed claims for renderer."""
    rng = random.Random(blind_seed)
    pairs = [(task['id'], n) for task in tasks for n in range(1, attempts + 1)]
    rng.shuffle(pairs)
    slots = []
    for task, n in pairs:
        variants = list(VARIANTS)
        rng.shuffle(variants)
        for variant in variants:
            slots.append({'id': f'V{len(slots)+1:03d}', 'task_id': task, 'attempt': n,
                          'variant': variant, 'backend_seed': None if backend_seed_base is None else backend_seed_base + pairs.index((task, n)),
                          'status': 'awaiting_generation'})
    return slots


def review_template(slots, tasks):
    by_id = {row['id']: row for row in tasks}
    # Public IDs, source task and original pixels only; no version, options, prompt, or ranking.
    return {'schema_version': 'r26-review-v1', 'reviewer': '', 'blind_confirmed': False,
            'items': [{'id': slot['id'], 'task': by_id[slot['task_id']], 'artifact_sha256': None,
                       'hard': {key: {'state': 'unknown', 'note': ''} for key in HARD},
                       'scores': {axis: None for axis in AXES}, 'visible_note': ''}
                      for slot in slots]}


def prepare(args):
    tasks_path = Path(args.tasks).resolve(strict=True)
    data = load(tasks_path)
    tasks = data['tasks']
    if len(tasks) < 20 or len({t['id'] for t in tasks}) != len(tasks):
        raise ValueError('at least twenty unique frozen tasks required')
    settings = load(args.settings)
    if not isinstance(settings, dict) or 'seed' in settings:
        raise ValueError('settings must be a common JSON object; use backend-seed-base for explicit seeds')
    if not args.backend.strip():
        raise ValueError('backend identity required')
    identities = {name: checkout_identity(getattr(args, name)) for name in VARIANTS}
    root = Path(args.output).resolve()
    root.mkdir(parents=True, exist_ok=False)
    private = root / 'private'
    private.mkdir(mode=0o700)
    (root / 'review' / 'images').mkdir(parents=True)
    seed = args.blind_seed if args.blind_seed is not None else secrets.randbits(128)
    slots = make_slots(tasks, args.attempts, seed, args.backend_seed_base)
    manifest = {'schema_version': 'r26-private-v1', 'tasks_sha256': digest(tasks_path), 'tasks': tasks,
                'checkouts': identities, 'backend': args.backend, 'backend_settings': settings,
                'backend_seed_control': 'unavailable_or_unreported' if args.backend_seed_base is None else 'operator_requested_equal_pair_seed_not_attested',
                'blind_seed': seed, 'attempts': args.attempts, 'artifact_aspect': args.artifact_aspect,
                'slots': slots, 'compiled': {}}
    # Save freeze receipt before touching the compiler. A failure is retained.
    dump(private / 'manifest.json', manifest)
    for task in tasks:
        result = {}
        for variant in VARIANTS:
            dest = private / 'compiles' / task['id'] / variant
            result[variant] = compile_task(task, identities[variant], dest)
        manifest['compiled'][task['id']] = result
        # Preserve both compiler outcome rows; don't spend image quota on an unpaired task.
        if any(r['status'] != 'admitted' for r in result.values()):
            for slot in slots:
                if slot['task_id'] == task['id']:
                    slot['status'] = 'compile_blocked'
        dump(private / 'manifest.json', manifest, replace=True)
    review = review_template(slots, tasks)
    dump(root / 'review' / 'ratings-template.json', review)
    return generation_queue(root)


def generation_queue(root):
    manifest = load(Path(root) / 'private' / 'manifest.json')
    queue = []
    for slot in manifest['slots']:
        if slot['status'] != 'awaiting_generation':
            continue
        compiles = manifest['compiled'].get(slot['task_id'], {})
        if any(compiles.get(variant, {}).get('status') != 'admitted' for variant in VARIANTS):
            continue
        row = compiles[slot['variant']]
        params = {**manifest['backend_settings']}
        if slot['backend_seed'] is not None:
            params['seed'] = slot['backend_seed']
        queue.append({'id': slot['id'], 'backend': manifest['backend'], 'settings': params,
                      'prompt_path': row['prompt_path'], 'prompt_sha256': row['prompt_sha256']})
    return {'scope': 'private_renderer_queue_not_review', 'remaining': len(queue), 'queue': queue,
            'slot_status': dict(Counter(s['status'] for s in manifest['slots']))}


def _slot(manifest, slot_id):
    found = [row for row in manifest['slots'] if row['id'] == slot_id]
    if len(found) != 1 or found[0]['status'] != 'awaiting_generation':
        raise ValueError('slot is absent or already terminal; no rerolls/overwrite')
    if manifest['compiled'][found[0]['task_id']][found[0]['variant']]['status'] != 'admitted':
        raise ValueError('slot has no admitted compile')
    return found[0]


def collect(args):
    root = Path(args.run).resolve(strict=True)
    mp = root / 'private' / 'manifest.json'
    manifest = load(mp)
    slot = _slot(manifest, args.id)
    compiled = manifest['compiled'][slot['task_id']][slot['variant']]
    proof = root / 'private' / 'attempts' / slot['id']
    proof.mkdir(parents=True, exist_ok=False)
    actual_prompt = proof / 'actual-prompt.txt'
    shutil.copyfile(Path(args.actual_prompt).resolve(strict=True), actual_prompt)
    slot['actual_prompt_sha256'] = digest(actual_prompt)
    slot['actual_prompt_matches_handoff'] = slot['actual_prompt_sha256'] == compiled['prompt_sha256']
    slot['backend_returned_metadata'] = load(args.metadata) if args.metadata else None
    if args.failure:
        slot['status'] = 'generation_failed'
        slot['failure'] = args.failure
    else:
        source = Path(args.image).resolve(strict=True)
        from PIL import Image  # inspect native dimensions, never transform image
        with Image.open(source) as image:
            width, height = image.size
            fmt = image.format
        extension = {'PNG': '.png', 'JPEG': '.jpg', 'WEBP': '.webp'}.get(fmt)
        if extension is None:
            raise ValueError(f'unsupported native still image: {fmt}')
        raw_hash = digest(source)
        if raw_hash in {r.get('artifact_sha256') for r in manifest['slots']}:
            raise ValueError('duplicate image bytes detected; do not reuse an image across slots')
        blind_path = root / 'review' / 'images' / (slot['id'] + extension)
        if blind_path.exists():
            raise ValueError('blind file already exists; no overwrite')
        shutil.copyfile(source, blind_path)
        if digest(blind_path) != raw_hash:
            raise ValueError('original bytes changed')
        from ds.delivery_contract import geometry_mismatch
        task = next(t for t in manifest['tasks'] if t['id'] == slot['task_id'])
        aspect = tuple(map(int, task['aspect_ratio'].split(':')))
        aspect_ok = geometry_mismatch({}, aspect, width, height, pixel_rounding=manifest['artifact_aspect']=='nearest-pixel') is None
        slot.update(status='generated', artifact_path=str(blind_path), artifact_sha256=raw_hash,
                    actual_size=[width, height], actual_aspect_pass=aspect_ok,
                    artifact_source='operator_supplied_original_not_renderer_attestation')
        # Existing authoritative plan kept PRIVATE until common visual review locked.
        directory = Path(compiled['dir'])
        plan_path = proof / 'frame-review-plan.json'
        rc, body = ds_run(manifest['checkouts'][slot['variant']], ('frame-review', directory/'scene.json', '--handoff', directory/'handoff.json', '--artifact-image', blind_path, '--artifact-aspect', manifest['artifact_aspect'], '--json'), plan_path)
        if rc == 0 and isinstance(body, dict) and isinstance(body.get('observation_template'), dict):
            dump(proof / 'observations.json', body['observation_template'])
            slot['frame_review_plan'] = str(plan_path)
            slot['artifact_delivery_issues'] = body.get('artifact_issues')
        else:
            slot['frame_review_plan_error'] = {'returncode': rc, 'path': str(plan_path)}
    dump(mp, manifest, replace=True)
    # A new fresh blank review can be made when all images are collected. This is
    # deliberately not a rating mutation: never overwrite somebody's review.
    return {'id': slot['id'], 'status': slot['status'], 'remaining': len(generation_queue(root)['queue'])}


def ready_review(root, output):
    root = Path(root).resolve(strict=True)
    manifest = load(root/'private'/'manifest.json')
    if any(r['status'] not in TERMINAL for r in manifest['slots']):
        raise ValueError('all planned slots must be terminal before common review')
    result = review_template(manifest['slots'], manifest['tasks'])
    slots = {r['id']: r for r in manifest['slots']}
    for row in result['items']:
        slot = slots[row['id']]
        row['artifact_sha256'] = slot.get('artifact_sha256')
        row['actual_size'] = slot.get('actual_size')
        row['actual_aspect_pass'] = slot.get('actual_aspect_pass')
        row['image'] = Path(slot['artifact_path']).name if slot['status'] == 'generated' else None
    dump(output, result)
    return {'review_file': str(output), 'scope': 'review_original_pixels_only_not_variant'}


def hard_state(item):
    hard = item.get('hard', {})
    if set(hard) != set(HARD):
        raise ValueError('missing or extra hard checks')
    states = []
    for key in HARD:
        row = hard[key]
        state = row.get('state')
        if state not in ('pass', 'fail', 'unknown'):
            raise ValueError('invalid hard state')
        if state != 'unknown' and not str(row.get('note', '')).strip():
            raise ValueError('visible evidence note required')
        states.append(state)
    return 'failed' if 'fail' in states else 'incomplete' if 'unknown' in states else 'passed'


def total(item):
    scores = item.get('scores', {})
    if set(scores) != set(AXES):
        raise ValueError('rating axes mismatch')
    if any(v is not None and (type(v) is not int or not 1 <= v <= 5) for v in scores.values()):
        raise ValueError('rating must be integer 1..5 or unknown null')
    if any(v is not None for v in scores.values()) and not str(item.get('visible_note', '')).strip():
        raise ValueError('ratings need a visible note')
    return None if any(v is None for v in scores.values()) else sum(scores.values())


def summarize(manifest, review):
    """Pure descriptive reveal; aesthetic total never overrides a hard failure."""
    if not review.get('blind_confirmed') or not str(review.get('reviewer', '')).strip():
        raise ValueError('reviewer identity and blind confirmation required')
    if any(s['status'] not in TERMINAL for s in manifest['slots']):
        raise ValueError('cannot reveal before all precommitted slots are terminal')
    items = {r['id']: r for r in review['items']}
    if len(items) != len(review['items']) or set(items) != {r['id'] for r in manifest['slots']}:
        raise ValueError('review must include every unique precommitted slot')
    by_pair, counts = {}, {variant: Counter() for variant in VARIANTS}
    for slot in manifest['slots']:
        item = items[slot['id']]
        row = {'status': slot['status'], 'hard': 'not_measured', 'score': None}
        if slot['status'] == 'generated':
            if item['artifact_sha256'] != slot['artifact_sha256'] or digest(slot['artifact_path']) != slot['artifact_sha256']:
                raise ValueError('review does not bind original image bytes')
            row['hard'] = hard_state(item)
            # The shared visual ratio gate uses actual dimensions, not a rating.
            if slot.get('actual_aspect_pass') is False:
                row['hard'] = 'failed'
            elif slot.get('actual_aspect_pass') is None and row['hard'] == 'passed':
                row['hard'] = 'incomplete'
            # Production-size/file issues remain separate from artistic comparison.
            # A nearest-pixel acceptable visual aspect never cancels exact delivery failures.
            issues = slot.get('artifact_delivery_issues')
            row['artifact_delivery_metadata'] = 'unknown' if issues is None else 'failed' if issues else 'passed'
            counts[slot['variant']][f"artifact_metadata_{row['artifact_delivery_metadata']}"] += 1
            row['score'] = total(item)
            if not slot['actual_prompt_matches_handoff']:
                row['status'] = 'submission_mismatch'
        elif any(v is not None for v in item.get('scores', {}).values()):
            raise ValueError('a non-image slot cannot be aesthetically scored')
        counts[slot['variant']][row['status']] += 1
        counts[slot['variant']][f"hard_{row['hard']}"] += 1
        by_pair.setdefault((slot['task_id'], slot['attempt']), {})[slot['variant']] = row
    outcomes, pairs = Counter(), []
    for (task, n), variants in sorted(by_pair.items()):
        a, b = (variants[v] for v in VARIANTS)
        winner = 'not_comparable'
        if a['status'] == b['status'] == 'generated':
            if a['hard'] == b['hard'] == 'passed' and a['score'] is not None and b['score'] is not None:
                winner = 'candidate' if b['score'] > a['score'] else 'baseline' if a['score'] > b['score'] else 'tie'
            elif a['hard'] == 'passed' and b['hard'] == 'failed':
                winner = 'baseline_hard_only'
            elif b['hard'] == 'passed' and a['hard'] == 'failed':
                winner = 'candidate_hard_only'
            elif a['hard'] == b['hard'] == 'failed':
                winner = 'both_hard_failed'
        outcomes[winner] += 1
        pairs.append({'task_id': task, 'attempt': n, 'outcome': winner, **variants})
    return {'scope': 'descriptive_human_blind_review_not_stable_improvement_claim', 'reviewer': review['reviewer'],
            'all_variant_slots': {v: dict(c) for v,c in counts.items()}, 'pair_outcomes': dict(outcomes), 'pairs': pairs,
            'limitations': ['Comparison is conditional on both original artifacts and exact submissions.', 'Hard failures cannot be canceled by ratings.', 'Unknown never passes.', 'Renderer seed, backend attestation and reliability require separate evidence.']}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    prep = sub.add_parser('prepare')
    prep.add_argument('--tasks', default=str(Path(__file__).resolve().parents[1]/'evaluation/blind-review/r26-tasks.json'))
    for arg in ('baseline','candidate','output','backend','settings'):
        prep.add_argument('--'+arg, required=True)
    prep.add_argument('--attempts', type=int, choices=(1,3), required=True)
    prep.add_argument('--blind-seed', type=int)
    prep.add_argument('--backend-seed-base', type=int)
    prep.add_argument('--artifact-aspect', choices=('exact','nearest-pixel'), required=True)
    q = sub.add_parser('queue'); q.add_argument('--run', required=True)
    c = sub.add_parser('collect')
    for arg in ('run','id','actual-prompt'):
        c.add_argument('--'+arg, required=True)
    out = c.add_mutually_exclusive_group(required=True)
    out.add_argument('--image'); out.add_argument('--failure')
    c.add_argument('--metadata')
    rv = sub.add_parser('review-ready'); rv.add_argument('--run', required=True); rv.add_argument('--output', required=True)
    sm = sub.add_parser('reveal'); sm.add_argument('--run', required=True); sm.add_argument('--review', required=True)
    args = p.parse_args()
    try:
        if args.command == 'prepare':
            result = prepare(args)
        elif args.command == 'queue':
            result = generation_queue(args.run)
        elif args.command == 'collect':
            result = collect(args)
        elif args.command == 'review-ready':
            result = ready_review(args.run, args.output)
        else:
            result = summarize(load(Path(args.run)/'private'/'manifest.json'), load(args.review))
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError) as error:
        p.exit(2, f'blind visual error: {error}\n')


if __name__ == '__main__':
    main()

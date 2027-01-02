"""The DS public CLI, limited to making and checking aesthetic decisions."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from .. import __version__
from ..decision_catalog import AXES, catalog
from ..aesthetic_templates import templates
from ..visual_relations import relation_catalog
from ..visual_precision import AXIS_CONTROLS
from ..decision_engine import design, validate, issue


class Parser(argparse.ArgumentParser):
    def error(self, message):
        write({'status':'invalid','issues':[issue('USAGE_ERROR','cli',message)]})
        raise SystemExit(2)


def write(value):
    print(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False))


def _duplicate_free(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError(f'重复 JSON 字段：{k}')
        out[k]=v
    return out


def _bad_constant(value):
    raise ValueError(f'非法 JSON 数值：{value}')


def load(path):
    text=sys.stdin.read() if path=='-' else Path(path).read_text(encoding='utf-8')
    return json.loads(text,object_pairs_hook=_duplicate_free,parse_constant=_bad_constant)


def main(argv=None):
    p=Parser(prog='ds',description='离线审美决策：主次、构图、空间、机位、焦域、光影、色彩、质感、成像与运动。')
    p.add_argument('--version',action='version',version=__version__)
    commands=p.add_subparsers(dest='command',required=True)
    d=commands.add_parser('design',help='应用明确选定的审美模板或手动视觉设计。')
    d.add_argument('brief',nargs='?',help='视觉约束 JSON 路径，- 为 stdin。')
    d.add_argument('--template',help='从实图排序模板库选择 ID。')
    c=commands.add_parser('catalog',help='检索统一审美技法目录。')
    c.add_argument('--axis',choices=AXES);c.add_argument('--id',dest='identity')
    c.add_argument('--query',help='按技法名、别名及可见效果检索，只列目录，不自动选用。')
    c.add_argument('--templates',action='store_true',help='查看按实图人工评估排序的模板。');c.add_argument('--template',help='查看具体模板。')
    c.add_argument('--relations',action='store_true',help='查看统一视觉关系字段及角色。')
    v=commands.add_parser('validate',help='复验一份已输出的审美决策，不相信已有验收标记。')
    v.add_argument('decision',help='设计方案或包含 options 的设计报告 JSON；- 为 stdin。')
    args=p.parse_args(argv)
    try:
        if args.command=='design':
            brief=load(args.brief) if args.brief else {}
            if args.template is not None:
                if not isinstance(brief,dict):raise ValueError('视觉约束须为对象。')
                if 'template' in brief and brief['template']!=args.template:raise ValueError('模板选择冲突。')
                brief={**brief,'template':args.template}
            out=design(brief);code=2 if out['status']=='invalid' else 0
        elif args.command=='catalog' and args.relations:
            if args.templates or args.template is not None or args.axis or args.identity or args.query is not None:
                raise ValueError('视觉关系、技法和模板目录分别查看。')
            out=relation_catalog();code=0
        elif args.command=='catalog' and (args.templates or args.template is not None):
            if args.axis or args.identity or args.query is not None:raise ValueError('技法目录和模板目录须分别查看。')
            rows=templates(args.template)
            if args.template is not None and not rows:out={'status':'invalid','issues':[issue('UNKNOWN_TEMPLATE','template','未知模板。')]};code=2
            else:out={'kind':'aesthetic_templates','templates':rows,'count':len(rows),'ranking_scope':'observed_review_within_family_only'};code=0
        elif args.command=='catalog':
            rows=catalog(args.axis,args.identity,args.query)
            if args.identity and not rows:out={'status':'invalid','issues':[issue('UNKNOWN_TECHNIQUE','id','未知审美技法。')]};code=2
            else:
                axes={row['axis'] for row in rows}
                out={'kind':'aesthetic_catalog','techniques':rows,'count':len(rows),
                     'precision_controls':{k:list(v) for k,v in AXIS_CONTROLS.items() if k in axes},
                     'image_quality':'not_inspected'};code=0
        else:
            source=load(args.decision)
            if isinstance(source,dict) and isinstance(source.get('options'),list) and 'decisions' not in source:
                results=[validate(o) for o in source['options']]
                status='invalid' if not results or any(x['status']=='invalid' for x in results) else 'conditional' if any(x['status']=='conditional' for x in results) else 'valid'
                out={'status':status,'options':results,'image_quality':'not_inspected'}
            else:out=validate(source)
            code=2 if out['status']=='invalid' else 0
    except (OSError,ValueError,UnicodeError) as exc:
        out={'status':'invalid','issues':[issue('INPUT_ERROR','input',str(exc))]};code=2
    write(out);return code

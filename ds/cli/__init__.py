"""The DS public CLI, limited to making and checking aesthetic decisions."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from .. import __version__
from ..decision_catalog import AXES, catalog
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
    d=commands.add_parser('design',help='由结构化视觉目标与明确约束生成协同审美决策。')
    d.add_argument('brief',nargs='?',help='视觉目标 JSON 路径，- 为 stdin；省略则使用默认视觉目标。')
    c=commands.add_parser('catalog',help='检索统一审美技法目录。')
    c.add_argument('--axis',choices=AXES);c.add_argument('--id',dest='identity')
    v=commands.add_parser('validate',help='复验一份已输出的审美决策，不相信已有验收标记。')
    v.add_argument('decision',help='设计方案或包含 options 的设计报告 JSON；- 为 stdin。')
    args=p.parse_args(argv)
    try:
        if args.command=='design': out=design(load(args.brief)) if args.brief else design();code=2 if out['status']=='invalid' else 0
        elif args.command=='catalog':
            rows=catalog(args.axis,args.identity)
            if args.identity and not rows:out={'status':'invalid','issues':[issue('UNKNOWN_TECHNIQUE','id','未知审美技法。')]};code=2
            else:out={'kind':'aesthetic_catalog','techniques':rows,'count':len(rows),'image_quality':'not_inspected'};code=0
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

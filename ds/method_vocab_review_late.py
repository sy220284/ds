"""Frozen R10 late-method vocabulary evidence, not a pixel result.

A full recipe digest includes the original type/default/domain, template,
checks, requirements, and writes. Every parameter/choice also has its own
digest; changed recipes cannot inherit an earlier semantic disposition.
"""
import json
from hashlib import sha256
from functools import lru_cache
from importlib.resources import files


def digest(value):
    return sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


@lru_cache(maxsize=1)
def review_data():
    return json.loads(files('ds').joinpath('review_data','method_vocab_late.json').read_text(encoding='utf-8'))


def reviewed_method_vocabulary_rows(methods=None):
    from .methods import load_methods
    methods=load_methods() if methods is None else methods
    result={}
    for row in review_data()['methods']:
        mid=row['id'];method=methods.get(mid)
        method_exact=bool(method and digest(method)==row['digest'])
        result[('method',mid)]={'audit_state':'reviewed' if method_exact else 'changed_needs_review',
                               'review_basis':row['disposition'],'actual_image':'not_inspected'}
        for k,pr in row['parameters'].items():
            real=(method or {}).get('params',{}).get(k)
            exact=bool(method_exact and real and digest(real)==pr['digest'])
            result[('method_param',mid+':'+k)]={'audit_state':'reviewed' if exact else 'changed_needs_review',
                                              'review_basis':pr['disposition'],'actual_image':'not_inspected'}
            for i,choice in enumerate(pr.get('choices',[])):
                ok=bool(exact and i<len(real.get('choices',[])) and digest(real['choices'][i])==choice[0])
                result[('enum_choice',mid+':'+k+':'+str(i))]={'audit_state':'reviewed' if ok else 'changed_needs_review',
                                                          'review_basis':choice[1],'actual_image':'not_inspected'}
    return result

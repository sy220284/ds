"""Exact typed appearance method values mapped to established semantic facts.

Keys are field, real write-label, and complete choice. This is not a source-ID
heuristic: a manually authored identical typed value has the same meaning.
Choices asserting only local shape/degree can be left without a whole-feature
fact. No claim is made about pixels or unspecified subparameters.
"""
from functools import lru_cache

@lru_cache(maxsize=1)
def _registry():
    """Freeze choice-to-fact values in JSON; runtime checks against actual values."""
    import json
    from importlib.resources import files
    source=files('ds').joinpath('review_data','method_appearance_facts.json')
    data=json.loads(source.read_text(encoding='utf-8'))
    return {(r['field'],r['label'],r['value']):tuple(tuple(f) for f in r['facts']) for r in data}


def typed_method_appearance_facts(field:str,value:dict):
    if not isinstance(value,dict):return
    for label,choice in value.items():
        if isinstance(choice,str):
            yield from _registry().get((field,label,choice),())

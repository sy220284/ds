"""Exact source-qualified linked recipe consistency, without prose inference.

Only bundled method provenance and a canonical template roundtrip provide
numeric evidence here. A stale or unverifiable linked method is not silently
rewritten. No new fields, parameter guesses, or model-side text substitutions.
"""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
from fractions import Fraction
from string import Formatter
import math
import re

from .methods import MethodError, _method_index, _validate_value, render_method

LINKED_REVIEW_CODES = frozenset({"METHOD_LINKED_VALUE_CONFLICT", "METHOD_LINKED_RECIPE_REVIEW_REQUIRED"})
_ACTIVE = {"specified", "inherited", "variable"}
_MAX_TEXT = 20000
_MAX_STATES = 512
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]{0,16})(?:\.[0-9]{1,24})?(?:e[+-]?[0-9]{1,3})?\Z")


@lru_cache(maxsize=1)
def _linked_index():
    return {identity:method for identity,method in _method_index().items() if method.get("writes")}


def _linked_record(identity):
    return _linked_index().get(identity)


@lru_cache(maxsize=32)
def _tokens(identity, *, all_methods=False):
    """Reuse the registry's already validated literal format template."""
    method = _method_index().get(identity) if all_methods else _linked_record(identity)
    if method is None:
        return ()
    parts = []
    for literal, param, _, _ in Formatter().parse(method["template"]):
        if literal:
            if parts and parts[-1][0] == "literal":
                parts[-1] = ("literal", parts[-1][1] + literal)
            else:
                parts.append(("literal", literal))
        if param is not None:
            parts.append(("param", param))
    return tuple(parts)


def _decode(identity, key, raw, spec):
    kind = spec["type"]
    if kind in {"integer", "number"}:
        if not _NUMBER.fullmatch(raw):
            return None
        if kind == "integer" and ("." in raw or "e" in raw):
            return None
        value = float(raw) if "." in raw or "e" in raw else int(raw)
    elif kind == "boolean":
        value = {"是":True,"否":False}.get(raw)
    else:
        value = raw
    try:
        _validate_value(key,value,spec,identity)
    except MethodError:
        return None
    return value


def _matches(identity, text, *, parameters=False):
    """Find complete exact rendered clauses at canonical append boundaries.

    Delimiter choices are bounded and all candidates must roundtrip through
    render_method. Ambiguous or clipped parsing never invents a parameter.
    """
    method = _method_index().get(identity) if parameters else _linked_record(identity)
    parts = _tokens(identity, all_methods=parameters)
    if (not isinstance(text,str) or len(text)>_MAX_TEXT or not parts or parts[0][0]!="literal"
            or parts[-1][0]!="literal" or any(parts[i-1][0]==part[0]=="param" for i,part in enumerate(parts) if i)):
        return [],False
    from .core.literal_text import _unquoted_characters
    outside = {offset for offset, _ in _unquoted_characters(text)}
    matches=[];states=0;complete=True

    def visit(index,pos,values,start):
        nonlocal states,complete
        states+=1
        if states>_MAX_STATES:
            complete=False
            return
        if index==len(parts):
            if pos<len(text) and (text[pos]!="；" or pos not in outside):
                return
            try:
                rendered=render_method(identity,values)
            except MethodError:
                return
            if rendered["instruction"]==text[start:pos]:
                match=(start,pos,rendered["parameters"] if parameters else rendered["writes"])
                if match not in matches:
                    matches.append(match)
            return
        kind,token=parts[index]
        if kind=="literal":
            if text.startswith(token,pos):
                visit(index+1,pos+len(token),values,start)
            return
        next_literal=parts[index+1][1]
        end=text.find(next_literal,pos+1)
        while end>=0 and complete:
            states+=1
            if states>_MAX_STATES:
                complete=False
                return
            raw=text[pos:end]
            value=_decode(identity,token,raw,method["params"][token])
            if value is not None and (token not in values or type(values[token]) is type(value) and values[token]==value):
                visit(index+1,end,{**values,token:value},start)
            end=text.find(next_literal,end+1)

    first=parts[0][1]
    start=text.find(first)
    while start>=0 and complete:
        if start in outside and (start==0 or (text[start-1]=="；" and start-1 in outside)):
            visit(0,start,{},start)
        start=text.find(first,start+1)
    return matches,complete


def _value(fields,path):
    row=fields.get(path,{})
    if isinstance(row,dict) and row.get("status") in _ACTIVE:
        return row.get("value")
    return None


def _description(entry):
    value=entry.get("value")
    return value.get("description") if isinstance(value,dict) else value


def _issue(code,primary,linked,identity,**details):
    note = ("该来源限定的手法文字与当前联动字段无法核对一致。"
            "请用 ds method render 查看配方，再用 ds revise 同时明确修订相关文字和实际参数，"
            "或明确替换旧手法；不会猜测原参数或擅自改写。")
    return {"severity":"error","code":code,"path":primary,"related_path":linked,"method_id":identity,
            "message":f"{primary} 的手法 {identity} 与 {linked}：{note}",**details}


def _actual_path(path,primary,record):
    if "{subject}" not in path:
        return path
    if "{subject}" not in record["target"]:
        return None
    return path.replace("{subject}",primary.split(".")[1])


def _equal_ratio(a,b):
    try:
        return Fraction(*map(int,a.split(":")))==Fraction(*map(int,b.split(":")))
    except (AttributeError,TypeError,ValueError,ZeroDivisionError):
        return a==b


def linked_method_issues(fields):
    """Prove stale linkage using registry writes plus exact source/recipe evidence."""
    if not isinstance(fields,dict):
        return []
    issues=[];camera=None
    for primary,entry in fields.items():
        if not isinstance(entry,dict) or entry.get("status") not in _ACTIVE:
            continue
        source=entry.get("source")
        if not isinstance(source,str) or "method:" not in source:
            continue
        # Walk the complete source chain without accumulating unrelated or
        # unknown IDs. The set of recognized linked methods is finite.
        index=_linked_index()
        ids=Counter(identity for token in source.split(" + ")
                    if token.startswith("method:") and (identity:=token.removeprefix("method:")) in index)
        for identity,count in ids.items():
            record=_linked_record(identity)
            if not record:
                continue
            target=record["target"]
            if "{subject}" in target:
                if not primary.startswith("subjects.") or target.replace("{subject}",primary.split(".")[1])!=primary:
                    continue
            elif target!=primary:
                continue
            matches,complete=_matches(identity,_description(entry))
            # Multiple overlapping decodes with different writes cannot prove
            # which parameter was authored. Disjoint repeated recipes are real
            # appended instructions and must each agree with the linked field.
            ambiguous=any(a[0]<b[1] and b[0]<a[1] and a[2]!=b[2]
                          for i,a in enumerate(matches) for b in matches[i+1:])
            if not complete or len({(m[0],m[1]) for m in matches})<count or ambiguous:
                for path in record["writes"]:
                    if (linked:=_actual_path(path,primary,record)) is not None:
                        issues.append(_issue("METHOD_LINKED_RECIPE_REVIEW_REQUIRED",primary,linked,identity,
                                             verification="source_not_exactly_reconstructible",authored_value=_value(fields,linked)))
                continue
            for _,_,writes in matches:
                for path,expected in writes.items():
                    linked=_actual_path(path,primary,record)
                    if linked is None:
                        continue
                    actual=_value(fields,linked)
                    details={"recipe_value":expected,"authored_value":actual,"verification":"canonical_template_roundtrip"}
                    code="METHOD_LINKED_VALUE_CONFLICT"
                    if linked=="camera.lens_mm" and "全画幅等效" in record["template"]:
                        # The recipe describes equivalent focal length, the
                        # field is actual focal length. Only a declared
                        # effective sensor and canonical optics allow comparison.
                        if camera is None:
                            from .optics import camera_report
                            camera=camera_report(fields)
                        equivalent=camera["focal_length_35mm_eq"]
                        if equivalent is not None:
                            details["actual_equivalent_mm"]=equivalent
                            details["verification"]="declared_effective_sensor_and_canonical_template"
                            # Registered equivalent focal knobs are integers;
                            # accept rounding to the nearest indicated mm.
                            if isinstance(expected,(int,float)) and math.isclose(equivalent,expected,abs_tol=.5,rel_tol=0):
                                continue
                        else:
                            # Preserve unchanged legacy linkage as recorded;
                            # without a sensor we cannot claim physical equality.
                            if actual==expected:
                                continue
                            code="METHOD_LINKED_RECIPE_REVIEW_REQUIRED"
                            details["verification"]="effective_sensor_equivalence_unavailable"
                    elif linked=="aspect_ratio" and _equal_ratio(actual,expected):
                        continue
                    elif actual==expected:
                        continue
                    row=_issue(code,primary,linked,identity,**details)
                    if row not in issues:
                        issues.append(row)
    return issues

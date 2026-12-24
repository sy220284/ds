"""Optional registered style bounds/preferences for the existing adaptive solver."""
from __future__ import annotations

from copy import deepcopy
from .methods import MethodError, _validate_value

_NUMERIC = {"number", "integer"}


def validate_domain_policy(method, policy):
    """Validate a finite, non-executable intersection over registered inputs."""
    if policy is None:
        return {}
    identity = method["id"]
    def invalid(key, message):
        raise MethodError("INVALID_DOMAIN_POLICY", message, key, identity)
    if type(policy) is not dict or policy.keys() - method["params"].keys():
        invalid("domain_policy", "参数策略必须是已登记参数名到策略的对象。")
    for key, rule in policy.items():
        spec = method["params"][key]
        if type(rule) is not dict or not rule or rule.keys() - {"fixed", "allowed", "min", "max", "prefer"}:
            invalid(key, "只允许 fixed/allowed/min/max/prefer。")
        if spec["type"] not in _NUMERIC | {"enum", "boolean"}:
            invalid(key, "自由文字必须显式绑定，不作为风格策略默认填入。")
        if {"min", "max"} & rule.keys() and spec["type"] not in _NUMERIC:
            invalid(key, "仅数值域支持 min/max。")
        if "allowed" in rule and (spec["type"] not in {"enum", "boolean"} or type(rule["allowed"]) is not list or not rule["allowed"]):
            invalid(key, "allowed 仅接受非空枚举或布尔列表。")
        def check(value):
            try:
                _validate_value(key, value, spec, identity)
            except MethodError as exc:
                invalid(key, str(exc))
        for prop in ("fixed", "min", "max"):
            if prop in rule:
                check(rule[prop])
        for value in rule.get("allowed", []):
            check(value)
        if "allowed" in rule and len(rule["allowed"]) != len(set(rule["allowed"])):
            invalid(key, "allowed 不得重复。")
        if "min" in rule and "max" in rule and rule["min"] > rule["max"]:
            invalid(key, "min 不能大于 max。")
        if "fixed" in rule and not policy_accepts(rule, rule["fixed"]):
            invalid(key, "固定值与策略硬域冲突。")
        if "prefer" in rule:
            prefer = rule["prefer"]
            if type(prefer) is dict:
                if spec["type"] not in _NUMERIC or not prefer or prefer.keys() - {"target", "min", "max"}:
                    invalid(key, "数值软偏好使用 target/min/max。")
                for value in prefer.values():
                    check(value)
                if "min" in prefer and "max" in prefer and prefer["min"] > prefer["max"]:
                    invalid(key, "软偏好 min 不能大于 max。")
            else:
                check(prefer)
    return deepcopy(policy)


def policy_accepts(rule, value):
    return (("fixed" not in rule or rule["fixed"] == value)
            and ("allowed" not in rule or value in rule["allowed"])
            and ("min" not in rule or value >= rule["min"])
            and ("max" not in rule or value <= rule["max"]))


def preference_values(rule, domain):
    """Prefer a real attainable value; bounds remain hard, preferences do not."""
    if "prefer" not in rule:
        return []
    raw = rule["prefer"]
    if not isinstance(raw, dict):
        return [raw] if domain.contains(raw) else []
    choices = []
    if "target" in raw:
        choices.append(raw["target"])
    if "min" in raw and "max" in raw:
        value = (raw["min"] + raw["max"]) / 2
        choices.append(round(value) if domain.spec["type"] == "integer" else value)
    choices += [raw[k] for k in ("min", "max") if k in raw]
    return [v for v in choices if domain.contains(v)]


def intersect_policy(domains, policy, selected):
    """Narrow actual Domain instances, never replace fixed authored selections."""
    issues = []
    for key, rule in policy.items():
        domain = domains[key]
        reason = {"code": "STYLE_DOMAIN_RESTRICTED", "path": f"params.{key}",
                  "message": "登记风格硬约束限制了此参数的可选域。",
                  "domain_policy": deepcopy({k:v for k,v in rule.items() if k != "prefer"})}
        conflict = {**reason,"code":"STYLE_PARAMETER_CONFLICT","message":"当前登记风格硬域与已选值、场景约束没有交集。"}
        if key in selected and not policy_accepts(rule, selected[key]):
            issues.append({**conflict, "selected": selected[key]})
        if "min" in rule:
            domain.tighten(rule["min"], True, True, reason)
        if "max" in rule:
            domain.tighten(rule["max"], True, False, reason)
        if "allowed" in rule:
            for v in list(domain.values or []):
                if v not in rule["allowed"]:
                    domain.remove(v, reason)
        if "fixed" in rule:
            if domain.contains(rule["fixed"]):
                domain.fixed(rule["fixed"])
                if reason not in domain.reasons:
                    domain.reasons.append(reason)
            elif conflict not in issues:
                issues.append(conflict)
        if domain.impossible() and conflict not in issues:
            issues.append(conflict)
    return issues

# 四层实施计划
Base 72c48b5；spec ../specs/2026-12-25-portrait-fact-motion-review-design.md。
1. 解析：tests/test_portrait_fact_motion_review.py 先复现 labeled scene 后 compound actor controls、落地瞬间、双手空、明确否定、反例含环境名词/引用；修改 intent_planner._standalone_control_axes/_parse_text 和事实核销。验证用户真实 create/plan，下游裁切不把场景文字当动作；不误伤既有 label comma list。
2. 默认：增加测试覆盖普通全身/动作/半身/特写/远景与显式 props、否定、身份锁/参考。调整 composition_policy 的分轴可见性、proposal/retirement，维持作者优先。测试字段和 compact prompt，防止潜在写入现有手势/衣物/身份。
3. 动作：tests 先锁支撑脚、后撤脚、姿态语义、已定义脚步显式保护；portrait_motion 共享相位解释、人体比例兼容、投影及 shot receipt 必须一致。没有作者可见事实不要推断具体左右、不强制姿势。
4. 验收：先测试 frame-review 新标准及 evidence_required pass/unknown，兼容 generic and series review。复用来源投影/动作解释、可见性与图像状态；对不适用检查不生成。光影检查限明确摄影可执行约束。
5. 全套测试、packaged inventory/import/smoke、静态/type、diff 自审、独立 PR based on #29，不 merge。ImageGen before-after 相同 wrapper、保存图在 repo 外，无法固定 seed；按明确失败项只声明观察到的差异。

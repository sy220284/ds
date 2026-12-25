# 执行计划

设计：../specs/2026-12-25-cli-closed-loop-design.md。基线 54f1724，隔离分支。每个阶段添加合成回归用例，先运行观察失败，再修复；避免扩大自由文本推断。全量 2080 基线及新增回归必须通过后才准备 PR，不直接改 main。

- [x] 1a 自然语言事实：goal_claims.py / intent_planner.py / composition_policy.py / shot_options.py / portrait_motion.py；精确 5%、85% 原样入框；头身比不当画幅；单独疑问不变成确定值，不取消其他明确动作；双脚/半身互斥；小人物细节提醒；准备、起跳、落地、坐姿可见性。
- [x] 1b 跨入口几何：default_lifecycle.py / scene_templates.py / frame_visibility.py / catalog_semantic_guards.py / identity_contract.py / scene_visual_effects.py / assets.py。画幅改变不保留无效框；模板不得新增第二个全身框；出画眼睛不进入模型文字；全身/半身混用拦；档案优先明确默认；夜间不采用默认天光；姿态资产更新/拒绝旧框。
- [x] 2 同帧约束：readiness.py / reference_edit.py / optics.py / global_layout_controls.py / global_scene_controls.py / action_stages.py / blocking_contract.py / face_guards.py / global_look_controls.py / production.py / relations.py。审计对应合成 fixture 编译严格失败或明确一致后成功，确保适用和合理正向组合保留。
- [x] 3 事务验收：workflow.py / cli / frame_review.py / frame_measurements.py / validation/scene_validation.py / series_receipt.py / light_study.py。严格候选、测量轴合理性/零值/容差、复查反馈、能力与真实调用一致、系列提示绑定、光型可辨性与禁止字段。
- [x] 4 使用入口：rounds.py / cli / catalog.py / wardrobe_items.py / discovery.py。round goal 互斥、reject ignored --limit、stdin 验证、count partial 状态、目录加载错误、手表材质不能绕过位置、精确负向问题映射。
- [ ] 5 整体门禁：全量 unittest、pyflakes、mypy、72 入口与方法/素材代表性闭环及定向用例；记录真实通过和未完成项；检查当前上游及 PR 变化后再提交。

## 执行记录
- 阶段 1–4 的具体变更及与审计 A1–A39 对照见 [验收对照](2026-12-25-cli-closed-loop-acceptance.md)。
- 合成定向回归新增 26 个测试（含多项子用例），先见历史错误再推进修复。旧眼睑冲突用例的宽松断言按新一致性契约收紧；schema 指纹仅因新增动作阶段手数契约更新。
- 运行时回归发现并修复两个跨入口边界：移除唯一的可选倒影框不得造成空布局格式化异常；风格推荐保留共享机位校验并补充原预设专属诊断。
- 第二轮全量 2105 测试通过；在其后增加末轮作用域动作及系列投影来源，相关 87 个定向测试通过。最终一轮完整测试按冻结代码执行。
- 149 个运行时 Python 模块、43 份 JSON 数据的 wheel 与独立安装清单一致。审计命令矩阵 148 次 JSON 均可解析，原始 3 条不符合预设的用例为素材冲突/尚未声明尺寸；使用兼容素材基底与明确 1024×1280 交付尺寸复测均成功。18 条路线/风格见证全链通过。
- 目录复测：362 方法均可枚举；代表性基底上新增 5 项改画幅手法需要明确 reframe（不再返回旧画幅框），姿态原子素材的历史应用后交付失败已变为成功。三人手法需三人基底，不计单人基底失败为产品问题。
- 第三轮发现“明确主体+动作”识别扩展误吞旧银发老人复合描述（3 个旧测试）；收窄到确切的「在/正在」动作并保留原明确身份线索，旧用例及新后退用例 21/21通过；第四轮只验证冻结修订，不再混用测试版本。

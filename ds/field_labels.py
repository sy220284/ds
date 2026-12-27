"""Explicit field-label registry; documented contextual discovery exceptions."""
INTENT_LABELS = {
    '场景':'scene', '环境':'scene', '地点':'scene', '天气':'atmosphere', '空气层次':'atmosphere', '构图':'composition', '景别':'framing', '画幅':'aspect_ratio', '实际画幅':'aspect_ratio',
    '宽高比':'aspect_ratio', '比例':'aspect_ratio', '画面比例':'aspect_ratio', '光线':'light', '光影':'light', '配色':'palette', '材质':'material',
    '纹理':'texture', '画面质感':'texture', '画面材质':'texture', '实物材质':'material', '画风':'style', '风格':'style', '审美':'aesthetics', '机位':'camera.angle', '机位高度':'camera.angle', '相机高度':'camera.angle', '镜头俯仰':'camera.angle', '俯仰角':'camera.angle',
    '服装':'clothing', '服饰':'clothing', '服装材质':'garment_material', '服装面料':'garment_material', '衣料':'garment_material', '发型':'hair', '外貌':'appearance', '主体':'appearance', '人物':'appearance', '姿势':'pose', '姿态':'pose', '动作':'action',
    '服装轮廓':'silhouette', '服装结构':'clothing_detail', '领肩袖':'clothing_detail',
    '服装配色':'garment_palette', '衣服配色':'garment_palette', '服装纹样':'garment_pattern', '服装图案':'garment_pattern',
    '面料工艺':'garment_finish', '后整理':'garment_finish', '材质搭配':'garment_pairing', '服装材质搭配':'garment_pairing', '配饰':'ornament',
    '神情':'expression', '神态':'expression', '表情':'expression', '眼神':'gaze_expression', '视线':'gaze', '生理':'physiology',
    '手势':'hand_gesture', '手部动作':'hand_gesture',
    '重心':'body_balance', '身体重心':'body_balance', '重心与支撑':'body_balance',
    '身体朝向':'body_orientation', '躯干朝向':'body_orientation', '头颈':'head_pose',
    '脚步':'footwork', '步态':'footwork', '腿部动作':'footwork',
    '焦距':'camera.lens_mm', '镜头':'camera.lens_mm', '实际焦距':'camera.lens_mm', '物理焦距':'camera.lens_mm',
    '等效焦距':'camera.equivalent_focal_mm', '全画幅等效焦距':'camera.equivalent_focal_mm', '全画幅等效':'camera.equivalent_focal_mm', '35mm等效焦距':'camera.equivalent_focal_mm', '35毫米等效焦距':'camera.equivalent_focal_mm', '商品':'product', '产品':'product', '时段':'time_of_day', '前后景':'depth', '排除项':'negative', '排除':'negative', '负面提示':'negative',
    '笑容':'mouth_expression', '嘴部状态':'mouth_expression', '口部状态':'mouth_expression', '嘴角':'mouth_expression',
    '唇态':'mouth_expression', '嘴唇动态':'mouth_expression', '眼睑':'eyelids', '眼皮':'eyelids', '眼睑开合':'eyelids',
}

# A catalogue search for a generic lens describes visual angle of view. A
# numeric authored lens declaration is instead a physical measurement unless
# the author explicitly says equivalent. Specific labels retain their axes.
DISCOVERY_LABEL_OVERRIDES = {
    '镜头': 'camera.equivalent_focal_mm',
}

# Delivery is a separate production contract, not a SceneSpec field or asset dimension.
DELIVERY_LABELS = {'分辨率': 'dimensions', '输出分辨率': 'dimensions', '像素尺寸': 'dimensions'}

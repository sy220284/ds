"""Visible instantaneous phases; opt-in, with no automatic emotion or physiology."""
EVERYDAY_PHASES = {
 'open_close': {
  'opening':'活动边已离开闭合位置，停在打开途中的一个角度',
  'open':'开口已经打开，活动边不再同时贴合闭合位置',
  'closing':'活动边朝闭合位置靠近，仍留可见间隙',
  'closed':'开口已合拢，边缘相接'},
 'fold_unfold': {
  'folding':'一片边缘翻向另一片，折线处形成弯折，尚未完全压平',
  'folded':'折叠层已经叠合，折线处保留清晰厚度',
  'unfolding':'叠合的两层已分开，停在展开途中，旧折痕仍可见'},
 'wrap_tie': {
  'wrapping':'带状部分沿物件外侧绕合，尾端仍在手边而未收紧',
  'tying':'两段带尾已经交叉，结扣尚未完全收紧',
  'secured':'结扣已收拢，带尾自然垂落，不再同时处于绕行阶段'},
 'insert_remove': {
  'aligning':'窄端对准开口，二者之间仍有间隙，尚未插入',
  'inserting':'窄端只有一部分进入开口，外露长度明确',
  'seated':'插入部分已经到位，没有同时悬在开口外',
  'removing':'窄端正在离开开口，仍有部分保持在内'},
 'button_knob': {
  'pressing':'指腹压向按钮表面，接触处停在按下瞬间',
  'turning':'指尖围住旋钮边缘，停在旋转途中的位置',
  'released':'指尖已经离开按钮或旋钮，保留清楚间隙'},
 'hand_transfer': {
  'offering':'递出手仍主要持住物件，接入手靠近但未接触',
  'shared':'同一人物的两只手同时接触物件，停在换手交接中',
  'received':'物件已由接入手持稳，递出手已经松开'},
 'tool_action': {
  'approach':'工具工作端靠近目标表面，但仍未相触',
  'working':'工具工作端接触目标表面，停在这一处操作瞬间',
  'withdraw':'工具工作端已经离开目标表面，留出明确间隙'},
 'small_addition': {
  'ready':'小量添加物停在容器或工具边缘，尚未落下',
  'liquid':'少量液体在源口与接收处之间形成短细液线，不出现大面积飞溅',
  'solid':'少量颗粒或小块停在离开源口、到达接收处之前的瞬间',
  'settled':'添加物已落入接收处，空中没有同时保留液线或颗粒'},
}

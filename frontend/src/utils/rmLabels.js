const actionLabels = {
  none: '暂不联系',
  phone_interview: '电话了解需求',
  onsite_diagnosis: '上门了解经营情况',
  product_briefing: '介绍合适方案',
  financing_plan: '一起测算资金方案',
  material_coaching: '协助准备材料',
  approval_support: '跟进办理进度',
}

const outcomeLabels = {
  no_response: '暂未联系上',
  rejected: '明确拒绝',
  deferred: '暂时不考虑',
  interested: '有兴趣',
  meeting_booked: '约好沟通',
  materials_agreed: '同意准备材料',
  applied: '已经申请',
  approved: '已经通过',
  completed: '已经办理',
}

const scoreLabels = {
  brec_score: '同类客户常见选择',
  cohort_score: '相似企业参考',
  trigger_score: '近期经营变化',
  business_score: '当前阶段重点',
}

export function actionLabel(code) { return actionLabels[code] || code || '未记录' }
export function outcomeLabel(code) { return outcomeLabels[code] || code || '未记录' }
export function scoreLabel(code) { return scoreLabels[code] || code }

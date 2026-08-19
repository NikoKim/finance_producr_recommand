# RM-NBB FastAPI 后端

## 结构

```text
app/
  main.py                 FastAPI 入口与 CORS
  db.py                   SQLite 表结构和事务辅助
  seed.py                 固定随机口径的合成演示数据
  auth.py                 Demo 身份与角色校验
  routers/rm.py           客户经理 API、客户归属和跟进状态机
  routers/admin.py        数据、节点、训练、模型、推荐和日志 API
  services/nodes.py       动态业务编码发现与节点 Upsert
  services/recommendation.py  规则过滤、优先级和机会 Upsert
  services/training.py    sklearn 训练、校准、评估与模型落盘
config/settings.yaml      推荐阈值、权重、冷却期和业务规则
tests/                    API、权限、状态机、动态节点和训练测试
```

## 单独启动后端

从项目根目录执行：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --reload
```

重置演示数据：

```powershell
Set-Location backend
..\.venv\Scripts\python.exe scripts\init_db.py --reset
```

SQLite 默认保存在 `backend/data/rm_nbb.sqlite3`，训练模型保存在 `backend/models/*.joblib`。二者均可通过 `.env.example` 中的环境变量覆盖。

## 关键行为

- 客户经理只能读取当前有效负责人关系下的客户与机会。
- 客户转交在一个 SQLite 事务中关闭旧关系、建立新关系，未完成机会随客户归属自动迁移。
- 机会按 `客户 + 来源业务 + 目标业务` 唯一 Upsert。
- 跟进提交支持 `requestId` 幂等键，并校验机会状态机。
- 新业务从导入记录、持有、事件和转移关系中发现；样本不足时标记 `cold_start`。
- 模型类别与当前可训练节点不一致时，启用接口返回 `409`。
- sklearn 不可用或模型文件缺失时，推荐服务仍使用持久化马尔可夫转移概率。

## V2 管理接口

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/admin/customer-profiles/{customer_id}` | 画像标签、事实和行为分组 |
| `GET` | `/api/admin/business-nodes/{business_code}` | 节点详情及入向、出向关系 |
| `GET` | `/api/admin/business-flow` | 全量流程节点和迁移边 |
| `POST` | `/api/admin/business-flow/transitions` | 新增人工迁移关系 |
| `PATCH` | `/api/admin/business-flow/transitions/{transition_id}` | 更新次数、概率、来源或状态 |
| `DELETE` | `/api/admin/business-flow/transitions/{transition_id}` | 删除人工迁移关系 |
| `POST` | `/api/admin/models/{model_id}/activate` | 校验活动节点后切换模型 |

自动发现的迁移关系只能通过 `PATCH` 设置 `enabled=false`，不能物理删除。来源节点和目标节点不可通过更新接口修改。

## V3 接口

- 管理员列表统一支持 `page`、`pageSize`，响应包含 `pagination`。
- 训练任务保存并返回 `modelName` 和 `mode`。
- `GET /api/admin/models/compare` 对比两个模型的 Accuracy、Recall@3 和 LogLoss。
- `DELETE /api/admin/models/{model_id}` 删除非启用模型及模型文件。
- 模型切换只校验启用且可训练的业务节点；冷启动节点不再错误阻止历史模型切换。
- `GET /api/rm/customers/{customer_id}/related-recommendations` 查询后续业务。
- `POST /api/rm/opportunities/{opportunity_id}/business-progress` 持久化办理结果、写入新持有业务并创建后续机会。

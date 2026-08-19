# 客户经理下一业务机会推荐 Demo 前端

## 启动

```bash
npm install
npm run dev
```

默认访问 `http://localhost:5173`。前端默认通过 Vite 代理连接 `http://127.0.0.1:8000` 的 FastAPI 后端。

需要独立演示前端静态数据时，可以设置 `VITE_USE_MOCK=true`，切回 `src/api/mock.js`。

## 对接后端

设置环境变量后切换到真实 FastAPI：

```bash
VITE_API_BASE_URL=http://localhost:8000/api npm run dev
```

接口调用统一位于 `src/api/rm.js`、`src/api/admin.js`，路径与方案文档保持一致：

- `/api/rm/dashboard`
- `/api/rm/opportunities`
- `/api/rm/customers/{customerId}`
- `/api/rm/opportunities/{opportunityId}/followups`
- `/api/admin/datasets`
- `/api/admin/business-nodes`
- `/api/admin/training-jobs`
- `/api/admin/models`
- `/api/admin/logs`

后端接入时只需要保持这些响应字段，页面不直接拼接 URL，也不承载推荐算法逻辑。

# 机械设备租赁企业下一业务推荐平台

项目使用 Vue 3、FastAPI、SQLite、PyTorch 和 scikit-learn，实现机械设备租赁企业的生命周期识别、未来90天多标签产品推荐和客户经营活动价值评估。

核心链路包括：

- 企业月度经营快照与12类银行产品持有序列
- 自动生命周期识别及阶段迁移概率
- 多标签 BRec Transformer
- 相似生命周期与主要客户类型的冷启动迁移
- 设备采购、应收、授信、员工和资金余额 Trigger
- 产品准入、风险名单、行业及授信规则
- 以“未触达”为对照组的六类固定活动 Uplift
- 客户经理新增企业、登记业务及活动反馈
- CSV 校验、预览、上传、模型训练、评估和推荐刷新后台

## 初始化与启动

首次安装或需要清除全部演示数据时：

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe backend\scripts\reset_demo_data.py
```

重置脚本会同时训练并启用 BRec、Uplift 模型及刷新全量推荐；仅需重建数据时可添加 `--skip-training`。

然后运行：

```powershell
.\start.ps1
```

- 前端：http://localhost:5173
- OpenAPI：http://localhost:8000/docs
- 健康检查：http://localhost:8000/api/health

## 演示账号

| 角色 | 用户名 | 密码 |
|---|---|---|
| 客户经理 | `linxiaoyu` | `demo123` |
| 客户经理 | `zhouning` | `demo123` |
| 客户经理 | `chenyu` | `demo123` |
| 模型维护员 | `admin` | `admin123` |

系统使用12小时服务端会话令牌，并对客户经理与维护后台 API 做角色隔离。

## 数据集

维护后台可下载 CSV 模板并执行预校验、预览和上传。完整格式见 [机械设备租赁企业数据集格式](./docs/机械设备租赁企业数据集格式.md)。

算法全流程、冷启动与已有客户推荐、训练发布、指标解释和验证折线见 [完整算法讲解与验证报告](./docs/完整算法讲解与验证报告.md)。

## 验证

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -q
.\.venv\Scripts\ruff.exe check backend\app backend\tests backend\scripts
npm --prefix frontend test
npm --prefix frontend run build
```

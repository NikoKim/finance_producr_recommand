from __future__ import annotations

import uuid
from datetime import datetime, timezone

from ..db import connect
from .brec import train_brec
from .recommendation import generate_recommendations
from .uplift import train_uplift


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create_training_job(model_type: str, epochs: int) -> str:
    job_id = f"JOB-{uuid.uuid4().hex[:12]}"
    with connect() as connection:
        connection.execute("INSERT INTO training_jobs VALUES (?, ?, 'pending', 0, '等待执行', ?, NULL, NULL)",
            (job_id, model_type, _now()))
        connection.commit()
    return job_id


def _progress(job_id: str, progress: int, stage: str, status: str = "running", error: str | None = None) -> None:
    with connect() as connection:
        connection.execute("UPDATE training_jobs SET progress=?,progress_stage=?,status=?,error_message=? WHERE id=?",
            (progress, stage, status, error, job_id))
        connection.commit()


def run_training(job_id: str, model_type: str, epochs: int) -> None:
    try:
        results = {}
        if model_type in ("brec", "all"):
            _progress(job_id, 10, "构造企业月度滑动窗口")
            results["brec"] = train_brec(epochs, job_id)
            _progress(job_id, 62 if model_type == "all" else 85, "BRec Transformer训练与时间切分评估完成")
        if model_type in ("uplift", "all"):
            _progress(job_id, 68 if model_type == "all" else 20, "训练多活动T-learner与未触达对照组")
            results["uplift"] = train_uplift(job_id)
            _progress(job_id, 85, "Uplift策略评估完成")
        _progress(job_id, 90, "使用新模型生成全量推荐")
        generate_recommendations()
        with connect() as connection:
            connection.execute("UPDATE training_jobs SET status='completed',progress=100,progress_stage='完成',completed_at=? WHERE id=?", (_now(), job_id))
            connection.execute("INSERT INTO runtime_logs(created_at,level,event,message,trace_id) VALUES (?, 'INFO', 'training.completed', ?, ?)",
                (_now(), f"{model_type} 模型训练、评估、启用及推荐刷新完成", job_id))
            connection.commit()
    except Exception as exc:
        _progress(job_id, 100, "训练失败", "failed", str(exc))
        raise


def start_training_scheduler() -> None:
    with connect() as connection:
        connection.execute("UPDATE training_jobs SET status='failed',progress=100,progress_stage='服务重启导致任务中断',completed_at=? WHERE status IN ('pending','running')", (_now(),))
        connection.commit()


def stop_training_scheduler() -> None:
    return None

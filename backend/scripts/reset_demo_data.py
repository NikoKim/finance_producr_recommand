from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.config import get_database_path, get_model_dir  # noqa: E402
from app.db import initialize_database  # noqa: E402
from app.seed import seed_database  # noqa: E402
from app.services.brec import train_brec  # noqa: E402
from app.services.recommendation import generate_recommendations  # noqa: E402
from app.services.uplift import train_uplift  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="清理并重建机械设备租赁企业演示数据")
    parser.add_argument("--skip-training", action="store_true", help="只生成数据，不训练和刷新推荐")
    args = parser.parse_args()
    database = get_database_path()
    for path in (database, Path(str(database) + "-wal"), Path(str(database) + "-shm")):
        path.unlink(missing_ok=True)
    training = BACKEND / "data" / "training"
    if training.exists():
        shutil.rmtree(training)
    training.mkdir(parents=True, exist_ok=True)
    model_dir = get_model_dir()
    for artifact in model_dir.iterdir():
        if artifact.is_file():
            artifact.unlink()
    initialize_database()
    seed_database()
    print("已清除旧数据并生成10,000家机械设备租赁企业。", flush=True)
    if not args.skip_training:
        brec = train_brec(6)
        uplift = train_uplift()
        recommendations = generate_recommendations()
        print(f"已训练并启用 {brec['version']} 与 {uplift['version']}。", flush=True)
        print(f"已生成 {recommendations['recommendationCount']} 条未来90天推荐。", flush=True)


if __name__ == "__main__":
    main()

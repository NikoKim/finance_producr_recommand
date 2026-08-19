import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import initialize_database  # noqa: E402
from app.seed import seed_database  # noqa: E402

initialize_database()
seed_database()
print("机械设备租赁企业推荐数据库已就绪。")

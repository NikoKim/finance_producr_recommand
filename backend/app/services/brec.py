from __future__ import annotations

import json
import math
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ..config import get_model_dir
from ..db import connect
from ..domain import LIFECYCLE_STAGES, PRODUCT_COLUMNS

NUMERIC_COLUMNS = [
    "company_age_months", "employee_count", "registered_capital", "monthly_revenue",
    "revenue_growth_3m", "revenue_growth_6m", "customer_count", "customer_growth",
    "customer_concentration", "supplier_count", "receivables", "receivables_growth",
    "equipment_count", "equipment_value", "equipment_growth", "equipment_purchase_amount",
    "equipment_utilization", "repair_expense", "inflow", "outflow", "avg_balance",
    "engineering_income", "equipment_payment", "salary_outflow", "risk_rating", "credit_utilization",
]
SCALES = np.array([240, 500, 5000, 3000, 100, 100, 100, 100, 1, 50, 8000, 100,
                   300, 20000, 100, 3000, 100, 500, 4000, 4000, 1500, 3000, 2000, 500, 5, 100], dtype=np.float32)
INPUT_DIM = len(NUMERIC_COLUMNS) + 4 + 2 + 12
MAX_SEQUENCE = 12


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def encode_row(row) -> np.ndarray:
    values = np.array([float(row[column]) for column in NUMERIC_COLUMNS], dtype=np.float32) / SCALES
    stage = np.zeros(4, dtype=np.float32)
    if row["lifecycle_stage"] in LIFECYCLE_STAGES:
        stage[LIFECYCLE_STAGES.index(row["lifecycle_stage"])] = 1
    month = int(str(row["snapshot_month"])[5:7])
    time_features = np.array([math.sin(month / 12 * math.tau), math.cos(month / 12 * math.tau)], dtype=np.float32)
    products = np.array([float(row[column]) for column in PRODUCT_COLUMNS], dtype=np.float32)
    return np.concatenate([values, stage, time_features, products])


def build_samples(max_samples: int = 50_000):
    with connect() as connection:
        rows = connection.execute("SELECT * FROM enterprise_monthly_snapshots ORDER BY enterprise_id, snapshot_month").fetchall()
    groups: dict[str, list] = defaultdict(list)
    for row in rows:
        groups[row["enterprise_id"]].append(row)
    samples = []
    for enterprise_id, history in groups.items():
        for target_index in range(6, len(history)):
            start = max(0, target_index - MAX_SEQUENCE)
            sequence_rows = history[start:target_index]
            current = np.array([history[target_index - 1][column] for column in PRODUCT_COLUMNS], dtype=np.float32)
            horizon = history[target_index:min(len(history), target_index + 3)]
            if not horizon:
                continue
            future = np.maximum.reduce([np.array([row[column] for column in PRODUCT_COLUMNS], dtype=np.float32) for row in horizon])
            target = np.clip(future - current, 0, 1)
            sequence = np.stack([encode_row(row) for row in sequence_rows])
            samples.append((sequence, target, history[target_index]["snapshot_month"], enterprise_id))
    if len(samples) > max_samples:
        indices = np.linspace(0, len(samples) - 1, max_samples, dtype=int)
        samples = [samples[index] for index in indices]
    return samples


def _metrics(probabilities: np.ndarray, targets: np.ndarray) -> dict:
    positive_mask = targets.sum(axis=1) > 0
    ranking_probabilities = probabilities[positive_mask]
    ranking_targets = targets[positive_mask]
    if not len(ranking_targets):
        ranking_probabilities, ranking_targets = probabilities, targets
    order = np.argsort(-ranking_probabilities, axis=1)
    top1 = order[:, :1]
    top3 = order[:, :3]
    p1 = np.take_along_axis(ranking_targets, top1, axis=1).mean()
    p3 = np.take_along_axis(ranking_targets, top3, axis=1).mean()
    positives = ranking_targets.sum(axis=1)
    hits3 = np.take_along_axis(ranking_targets, top3, axis=1).sum(axis=1)
    recall3 = np.mean(np.divide(hits3, positives, out=np.zeros_like(hits3), where=positives > 0))
    discounts = np.array([1, 1 / math.log2(3), 1 / math.log2(4)])
    dcg = (np.take_along_axis(ranking_targets, top3, axis=1) * discounts).sum(axis=1)
    ideal = np.array([sum(discounts[:min(3, int(value))]) for value in positives])
    ndcg3 = np.mean(np.divide(dcg, ideal, out=np.zeros_like(dcg), where=ideal > 0))
    coverage = len(np.unique(top3)) / 12
    return {"precisionAt1": round(float(p1), 4), "precisionAt3": round(float(p3), 4),
            "recallAt3": round(float(recall3), 4), "ndcgAt3": round(float(ndcg3), 4),
            "coverage": round(float(coverage), 4), "sampleCount": int(len(targets)),
            "positiveSampleCount": int(positive_mask.sum())}


def train_brec(epochs: int = 5, job_id: str | None = None) -> dict:
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, TensorDataset

    torch.manual_seed(20260819)
    np.random.seed(20260819)
    samples = build_samples()
    if len(samples) < 100:
        raise RuntimeError("可训练的企业月度序列不足")
    dates = sorted({sample[2] for sample in samples})
    validation_start = dates[max(1, int(len(dates) * .70))]
    test_start = dates[max(2, int(len(dates) * .85))]

    def pack(selected):
        x = np.zeros((len(selected), MAX_SEQUENCE, INPUT_DIM), dtype=np.float32)
        mask = np.ones((len(selected), MAX_SEQUENCE), dtype=bool)
        y = np.stack([sample[1] for sample in selected]).astype(np.float32)
        for index, sample in enumerate(selected):
            sequence = sample[0][-MAX_SEQUENCE:]
            x[index, -len(sequence):] = sequence
            mask[index, -len(sequence):] = False
        return torch.tensor(x), torch.tensor(mask), torch.tensor(y)

    train = [sample for sample in samples if sample[2] < validation_start]
    validation = [sample for sample in samples if validation_start <= sample[2] < test_start]
    test = [sample for sample in samples if sample[2] >= test_start]
    if not validation or not test:
        cut1, cut2 = int(len(samples) * .7), int(len(samples) * .85)
        train, validation, test = samples[:cut1], samples[cut1:cut2], samples[cut2:]
    x_train, mask_train, y_train = pack(train)
    x_validation, mask_validation, y_validation = pack(validation)
    x_test, mask_test, y_test = pack(test)

    model = BRecTransformer()
    positive = y_train.sum(dim=0)
    pos_weight = torch.clamp((len(y_train) - positive) / torch.clamp(positive, min=1), 1, 12)
    criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    optimizer = torch.optim.AdamW(model.parameters(), lr=8e-4, weight_decay=1e-4)
    loader = DataLoader(TensorDataset(x_train, mask_train, y_train), batch_size=256, shuffle=True)
    best_state, best_loss = None, float("inf")
    validation_history: list[float] = []
    for _ in range(epochs):
        model.train()
        for batch_x, batch_mask, batch_y in loader:
            optimizer.zero_grad()
            loss = criterion(model(batch_x, batch_mask), batch_y)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
        model.eval()
        with torch.no_grad():
            validation_loss = float(criterion(model(x_validation, mask_validation), y_validation))
        validation_history.append(round(validation_loss, 5))
        if validation_loss < best_loss:
            best_loss = validation_loss
            best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}
    model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        probabilities = torch.sigmoid(model(x_test, mask_test)).numpy()
    metrics = _metrics(probabilities, y_test.numpy())
    metrics["validationLoss"] = round(best_loss, 5)
    metrics["validationLossHistory"] = validation_history
    metrics["timeSplit"] = {"validationStart": validation_start, "testStart": test_start}
    version = f"brec-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    artifact = get_model_dir() / f"{version}.pt"
    torch.save({"state_dict": best_state, "input_dim": INPUT_DIM, "max_sequence": MAX_SEQUENCE, "metrics": metrics}, artifact)
    with connect() as connection:
        connection.execute("UPDATE models SET status = 'archived' WHERE model_type = 'brec' AND status = 'active'")
        connection.execute("INSERT INTO models VALUES (?, ?, 'brec', 'active', ?, ?, ?, ?)",
            (f"MODEL-{uuid.uuid4().hex[:12]}", version, _now(), str(artifact), json.dumps(metrics, ensure_ascii=False),
             json.dumps({"dModel": 64, "heads": 4, "layers": 2, "epochs": epochs,
                         "predictionHorizonDays": 90, "trainingJobId": job_id}, ensure_ascii=False)))
        connection.commit()
    return {"version": version, "artifactPath": str(artifact), "metrics": metrics}


class BRecTransformer:
    def __new__(cls):
        import torch
        from torch import nn

        class Network(nn.Module):
            def __init__(self):
                super().__init__()
                self.projection = nn.Linear(INPUT_DIM, 64)
                self.positions = nn.Parameter(torch.zeros(1, MAX_SEQUENCE, 64))
                layer = nn.TransformerEncoderLayer(d_model=64, nhead=4, dim_feedforward=256,
                    dropout=.15, batch_first=True, norm_first=True, activation="gelu")
                self.encoder = nn.TransformerEncoder(layer, num_layers=2)
                self.norm = nn.LayerNorm(64)
                self.output = nn.Linear(64, 12)

            def forward(self, x, padding_mask):
                encoded = self.encoder(self.projection(x) + self.positions, src_key_padding_mask=padding_mask)
                valid = (~padding_mask).unsqueeze(-1)
                pooled = (encoded * valid).sum(dim=1) / valid.sum(dim=1).clamp(min=1)
                return self.output(self.norm(pooled))
        return Network()


def load_active_brec():
    import torch
    with connect() as connection:
        row = connection.execute("SELECT * FROM models WHERE model_type = 'brec' AND status = 'active' ORDER BY created_at DESC LIMIT 1").fetchone()
    if not row or not row["artifact_path"] or not Path(row["artifact_path"]).exists():
        return None, None
    payload = torch.load(row["artifact_path"], map_location="cpu", weights_only=True)
    model = BRecTransformer()
    model.load_state_dict(payload["state_dict"])
    model.eval()
    return model, row["version"]


def predict_sequences(histories: list[list]) -> np.ndarray:
    model, _ = load_active_brec()
    if model is None:
        return np.full((len(histories), 12), .2, dtype=np.float32)
    import torch
    x = np.zeros((len(histories), MAX_SEQUENCE, INPUT_DIM), dtype=np.float32)
    mask = np.ones((len(histories), MAX_SEQUENCE), dtype=bool)
    for index, rows in enumerate(histories):
        sequence = np.stack([encode_row(row) for row in rows[-MAX_SEQUENCE:]])
        x[index, -len(sequence):] = sequence
        mask[index, -len(sequence):] = False
    outputs = []
    with torch.no_grad():
        for start in range(0, len(histories), 512):
            logits = model(torch.tensor(x[start:start + 512]), torch.tensor(mask[start:start + 512]))
            outputs.append(torch.sigmoid(logits).numpy())
    return np.concatenate(outputs)

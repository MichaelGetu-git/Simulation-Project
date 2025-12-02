from __future__ import annotations

import os
from typing import Dict, List

import pandas as pd
from tqdm import tqdm

from config import (
    BASELINE_CONFIG,
    SimulationConfig,
    all_experiment_configs,
)
from metrics import aggregate_replications
from simulation import run_single_replication


def run_config(config: SimulationConfig, base_seed: int = 42) -> List[Dict]:
    summaries: List[Dict] = []
    for rep in range(config.num_replications):
        seed = base_seed + rep
        summary = run_single_replication(config, seed=seed)
        summary["replication"] = rep
        summaries.append(summary)
    return summaries


def save_results(config: SimulationConfig, rep_summaries: List[Dict]) -> None:
    raw_dir = os.path.join("data", "raw_results", config.name)
    os.makedirs(raw_dir, exist_ok=True)

    df = pd.DataFrame(rep_summaries)
    df.to_csv(os.path.join(raw_dir, "replication_summaries.csv"), index=False)

    agg = aggregate_replications(rep_summaries)
    agg_df = pd.DataFrame([agg])

    proc_dir = os.path.join("data", "processed")
    os.makedirs(proc_dir, exist_ok=True)

    out_path = os.path.join(proc_dir, "summary_metrics.csv")
    if os.path.exists(out_path):
        existing = pd.read_csv(out_path)
        # drop any rows with same config first
        existing = existing[existing["config"] != agg["config"]]
        combined = pd.concat([existing, agg_df], ignore_index=True)
        combined.to_csv(out_path, index=False)
    else:
        agg_df.to_csv(out_path, index=False)


def run_all_experiments() -> None:
    configs = all_experiment_configs()

    for cfg in tqdm(configs, desc="Scenarios"):
        rep_summaries = run_config(cfg)
        save_results(cfg, rep_summaries)


def run_baseline_only() -> None:
    rep_summaries = run_config(BASELINE_CONFIG)
    save_results(BASELINE_CONFIG, rep_summaries)




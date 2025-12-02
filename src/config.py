from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass
class SimulationConfig:
    """Configuration for a single simulation scenario."""

    name: str
    num_web: int = 4
    num_app: int = 4
    num_db: int = 50
    cache_hit_ratio: float = 0.70

    # traffic
    base_arrival_rate: float = 100.0  # req/s
    load_multiplier: float = 1.0

    # service times (ms)
    web_service_mean: float = 50.0
    web_service_std: float = 10.0
    app_service_mean: float = 100.0
    app_service_std: float = 30.0
    db_service_mean: float = 200.0
    cache_service_mean: float = 10.0
    cache_service_std: float = 2.0

    # simulation horizon (seconds)
    warmup_duration: float = 3600.0
    run_duration: float = 86400.0

    # replications
    num_replications: int = 10

    # cost parameters ($/hour)
    cost_web_server: float = 0.10
    cost_app_server: float = 0.15
    cost_db_connection: float = 0.01

    def to_dict(self) -> Dict:
        return self.__dict__.copy()


BASELINE_CONFIG = SimulationConfig(name="baseline")

# Quick test config for development (memory-optimized)
TEST_CONFIG = SimulationConfig(
    name="test",
    base_arrival_rate=2.0,   # 2 req/s (very low for quick testing)
    warmup_duration=180.0,   # 3 minutes warmup
    run_duration=600.0,      # 10 minutes run time
    num_replications=2,      # 2 replications for speed
)

# Practical baseline for report generation (reduce by factor of 10)
BASELINE_TEST_CONFIG = SimulationConfig(
    name="baseline_test",
    base_arrival_rate=10.0,  # 10 req/s instead of 100 (scale factor)
    warmup_duration=3600.0,  # 1 hour warmup
    run_duration=8640.0,     # 2.4 hours instead of 24 hours
    num_replications=5,      # 5 replications instead of 10
)

# Mini baseline for testing (reduce by 10x)
MINI_BASELINE_CONFIG = SimulationConfig(
    name="mini_baseline",
    base_arrival_rate=10.0,  # 10 req/s instead of 100
    warmup_duration=3600.0,  # 1 hour (same)
    run_duration=3600.0,     # 1 hour instead of 24 hours
    num_replications=5,      # 5 replications instead of 10
)


def web_scaling_configs() -> List[SimulationConfig]:
    configs: List[SimulationConfig] = []
    for n in (2, 4, 6, 8):
        cfg = SimulationConfig(
            name=f"web_scaling_{n}",
            num_web=n,
            num_app=BASELINE_CONFIG.num_app,
            num_db=BASELINE_CONFIG.num_db,
            cache_hit_ratio=BASELINE_CONFIG.cache_hit_ratio,
        )
        configs.append(cfg)
    return configs


def app_scaling_configs() -> List[SimulationConfig]:
    configs: List[SimulationConfig] = []
    for n in (2, 4, 6, 8):
        cfg = SimulationConfig(
            name=f"app_scaling_{n}",
            num_web=BASELINE_CONFIG.num_web,
            num_app=n,
            num_db=BASELINE_CONFIG.num_db,
            cache_hit_ratio=BASELINE_CONFIG.cache_hit_ratio,
        )
        configs.append(cfg)
    return configs


def cache_impact_configs() -> List[SimulationConfig]:
    configs: List[SimulationConfig] = []
    for ratio in (0.0, 0.5, 0.7, 0.9):
        cfg = SimulationConfig(
            name=f"cache_{int(ratio * 100)}",
            num_web=BASELINE_CONFIG.num_web,
            num_app=BASELINE_CONFIG.num_app,
            num_db=BASELINE_CONFIG.num_db,
            cache_hit_ratio=ratio,
        )
        configs.append(cfg)
    return configs


def load_multiplier_configs() -> List[SimulationConfig]:
    configs: List[SimulationConfig] = []
    for mult in (1.0, 2.0, 3.0):
        cfg = SimulationConfig(
            name=f"load_{mult:.1f}x",
            num_web=BASELINE_CONFIG.num_web,
            num_app=BASELINE_CONFIG.num_app,
            num_db=BASELINE_CONFIG.num_db,
            cache_hit_ratio=BASELINE_CONFIG.cache_hit_ratio,
            load_multiplier=mult,
        )
        configs.append(cfg)
    return configs


def optimal_candidate_configs() -> List[SimulationConfig]:
    """A small set of hand-picked candidate configs for optimal search."""
    return [
        SimulationConfig(name="opt_A_4W4A_70C"),
        SimulationConfig(name="opt_B_6W4A_70C", num_web=6),
        SimulationConfig(name="opt_C_4W6A_70C", num_app=6),
        SimulationConfig(name="opt_D_4W4A_90C", cache_hit_ratio=0.9),
    ]


def all_experiment_configs() -> List[SimulationConfig]:
    configs: List[SimulationConfig] = [BASELINE_CONFIG]
    configs.extend(web_scaling_configs())
    configs.extend(app_scaling_configs())
    configs.extend(cache_impact_configs())
    configs.extend(load_multiplier_configs())
    configs.extend(optimal_candidate_configs())
    # De-duplicate by name
    unique: Dict[str, SimulationConfig] = {cfg.name: cfg for cfg in configs}
    return list(unique.values())




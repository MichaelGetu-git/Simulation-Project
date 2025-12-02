"""Verification module for simulation model validation.

This module implements queueing theory calculations and compares
theoretical predictions against simulation results to verify model correctness.
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
import scipy.stats as stats

from config import SimulationConfig
from simulation import run_single_replication


def mm1_theoretical_metrics(lambda_rate: float, mu_rate: float) -> Dict[str, float]:
    """Calculate theoretical metrics for M/M/1 queue.

    Args:
        lambda_rate: Arrival rate (requests/second)
        mu_rate: Service rate (requests/second)

    Returns:
        Dictionary with theoretical metrics:
        - utilization: Server utilization ρ
        - mean_response_time: Mean response time (seconds)
        - mean_queue_length: Mean number in queue
        - mean_system_length: Mean number in system
    """
    if mu_rate <= lambda_rate:
        raise ValueError("System unstable: service rate must exceed arrival rate")

    rho = lambda_rate / mu_rate  # Utilization

    # M/M/1 formulas
    mean_response_time = 1.0 / (mu_rate - lambda_rate)  # W = 1/(μ-λ)
    mean_queue_length = rho**2 / (1 - rho)  # Lq = ρ²/(1-ρ)
    mean_system_length = rho / (1 - rho)  # L = ρ/(1-ρ)

    return {
        "utilization": rho,
        "mean_response_time": mean_response_time,
        "mean_queue_length": mean_queue_length,
        "mean_system_length": mean_system_length,
    }


def mmc_theoretical_metrics(lambda_rate: float, mu_rate: float, c: int) -> Dict[str, float]:
    """Calculate theoretical metrics for M/M/c queue.

    Args:
        lambda_rate: Arrival rate (requests/second)
        mu_rate: Service rate per server (requests/second)
        c: Number of servers

    Returns:
        Dictionary with theoretical metrics for M/M/c queue
    """
    if c * mu_rate <= lambda_rate:
        raise ValueError("System unstable: total service capacity must exceed arrival rate")

    rho = lambda_rate / (c * mu_rate)  # Overall utilization

    # Erlang C formula for probability server is busy
    # P0 = [∑(k=0 to c-1)(ρ^k/k!) + (ρ^c/c!)/(1-ρ)]^(-1)
    sum_terms = sum((c * rho)**k / math.factorial(k) for k in range(c))
    erlang_c = (c * rho)**c / (math.factorial(c) * (1 - rho))
    p0 = 1.0 / (sum_terms + erlang_c)

    # Probability all servers busy
    pc = erlang_c * p0

    # Mean queue length (waiting for service)
    mean_queue_length = (pc * rho) / (1 - rho)

    # Mean response time = queue time + service time
    mean_wait_time = pc / (c * mu_rate - lambda_rate)
    mean_service_time = 1.0 / mu_rate
    mean_response_time = mean_wait_time + mean_service_time

    # Mean system length = queue + being served
    mean_system_length = mean_queue_length + (lambda_rate / mu_rate)

    return {
        "utilization": rho,
        "mean_response_time": mean_response_time,
        "mean_queue_length": mean_queue_length,
        "mean_system_length": mean_system_length,
        "erlang_c_probability": pc,
    }


def create_verification_config(
    name: str,
    lambda_rate: float,
    mu_rate: float,
    num_servers: int = 1,
    duration_hours: float = 1.0
) -> SimulationConfig:
    """Create a simplified configuration for verification testing.

    Args:
        name: Configuration name
        lambda_rate: Arrival rate (req/s)
        mu_rate: Service rate (req/s) - will be used for all tiers
        num_servers: Number of servers (for multi-server tests)
        duration_hours: Simulation duration in hours

    Returns:
        SimulationConfig with simplified parameters
    """
    return SimulationConfig(
        name=name,
        base_arrival_rate=lambda_rate,
        load_multiplier=1.0,
        num_web=num_servers,
        num_app=num_servers,
        num_db=num_servers * 10,  # Plenty of DB connections
        cache_hit_ratio=0.0,  # No caching for pure queueing theory comparison
        web_service_mean=1000.0 / mu_rate,  # Convert to milliseconds
        web_service_std=0.0,  # Deterministic for verification
        app_service_mean=1000.0 / mu_rate,
        app_service_std=0.0,
        db_service_mean=1000.0 / mu_rate,
        cache_service_mean=1000.0 / mu_rate,
        cache_service_std=0.0,
        warmup_duration=0.1 * 3600,  # 6 minutes warmup
        run_duration=duration_hours * 3600,
        num_replications=5,  # Fewer replications for faster verification
    )


def run_verification_test(
    test_name: str,
    lambda_rate: float,
    mu_rate: float,
    num_servers: int = 1,
    duration_hours: float = 1.0
) -> Dict:
    """Run a single verification test comparing theory vs simulation.

    Args:
        test_name: Name of the test case
        lambda_rate: Arrival rate (req/s)
        mu_rate: Service rate (req/s)
        num_servers: Number of servers
        duration_hours: Simulation duration

    Returns:
        Dictionary with theoretical and simulated metrics
    """
    # Calculate theoretical metrics
    if num_servers == 1:
        theoretical = mm1_theoretical_metrics(lambda_rate, mu_rate)
    else:
        theoretical = mmc_theoretical_metrics(lambda_rate, mu_rate, num_servers)

    # Create and run simulation
    config = create_verification_config(
        f"verify_{test_name}",
        lambda_rate,
        mu_rate,
        num_servers,
        duration_hours
    )

    # Run single replication for verification
    sim_results = run_single_replication(config, seed=12345)

    # For verification, we use web tier utilization as our primary metric
    # since it's the bottleneck in our simplified config
    simulated = {
        "utilization": sim_results.get("web_utilization", 0.0),
        "mean_response_time": sim_results.get("mean_response_time", 0.0),
        "mean_queue_length": 0.0,  # Not directly tracked, approximate from utilization
        "mean_system_length": 0.0,  # Not directly tracked
    }

    # Calculate relative errors
    errors = {}
    for key in theoretical.keys():
        if key in simulated and theoretical[key] != 0:
            errors[f"{key}_error"] = abs(simulated[key] - theoretical[key]) / theoretical[key]
        else:
            errors[f"{key}_error"] = np.nan

    return {
        "test_name": test_name,
        "lambda_rate": lambda_rate,
        "mu_rate": mu_rate,
        "num_servers": num_servers,
        **{f"theoretical_{k}": v for k, v in theoretical.items()},
        **{f"simulated_{k}": v for k, v in simulated.items()},
        **errors,
    }


def run_all_verification_tests() -> List[Dict]:
    """Run comprehensive verification test suite.

    Returns:
        List of test results dictionaries
    """
    test_cases = [
        # M/M/1 tests
        {"name": "mm1_low_util", "lambda": 5.0, "mu": 10.0, "servers": 1},  # ρ = 0.5
        {"name": "mm1_high_util", "lambda": 8.0, "mu": 10.0, "servers": 1},  # ρ = 0.8
        # M/M/c tests
        {"name": "mmc_2_servers", "lambda": 8.0, "mu": 10.0, "servers": 2},  # ρ = 0.4
        {"name": "mmc_4_servers", "lambda": 15.0, "mu": 10.0, "servers": 4},  # ρ = 0.375
    ]

    results = []
    print("Running verification tests...")

    for test_case in test_cases:
        print(f"  Testing {test_case['name']}...")
        try:
            result = run_verification_test(
                test_case["name"],
                test_case["lambda"],
                test_case["mu"],
                test_case["servers"],
                duration_hours=2.0  # Longer runs for better statistics
            )
            results.append(result)
        except Exception as e:
            print(f"    Error in {test_case['name']}: {e}")
            results.append({
                "test_name": test_case["name"],
                "error": str(e),
                "lambda_rate": test_case["lambda"],
                "mu_rate": test_case["mu"],
                "num_servers": test_case["servers"],
            })

    return results


def generate_verification_report(results: List[Dict], tolerance: float = 0.15) -> pd.DataFrame:
    """Generate verification report with pass/fail assessment.

    Args:
        results: List of test results from run_all_verification_tests()
        tolerance: Maximum acceptable relative error (15% default)

    Returns:
        DataFrame with verification results and pass/fail status
    """
    df = pd.DataFrame(results)

    # Add pass/fail columns for key metrics
    key_metrics = ["utilization", "mean_response_time"]

    for metric in key_metrics:
        error_col = f"{metric}_error"
        pass_col = f"{metric}_pass"
        if error_col in df.columns:
            df[pass_col] = df[error_col] <= tolerance
        else:
            df[pass_col] = False

    # Overall pass/fail
    df["overall_pass"] = df[[f"{m}_pass" for m in key_metrics]].all(axis=1)

    return df


def save_verification_report(df: pd.DataFrame, output_path: str = "results/verification_report.csv") -> None:
    """Save verification report to CSV file.

    Args:
        df: DataFrame from generate_verification_report()
        output_path: Output file path
    """
    df.to_csv(output_path, index=False)
    print(f"Verification report saved to {output_path}")

    # Print summary
    total_tests = len(df)
    passed_tests = df["overall_pass"].sum()
    print(f"Verification Summary: {passed_tests}/{total_tests} tests passed")

    if passed_tests < total_tests:
        failed_tests = df[~df["overall_pass"]]["test_name"].tolist()
        print(f"Failed tests: {failed_tests}")


if __name__ == "__main__":
    # Run verification when module is executed directly
    results = run_all_verification_tests()
    report_df = generate_verification_report(results)
    save_verification_report(report_df)

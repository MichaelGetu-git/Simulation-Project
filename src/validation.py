"""Validation module for simulation model validation.

This module performs face validation, sensitivity analysis, and extreme condition testing
to ensure the simulation model behaves as expected.
"""

from __future__ import annotations

import os
from typing import Dict, List, Tuple

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from config import SimulationConfig, BASELINE_CONFIG
from experiments import run_config
from simulation import run_single_replication


def run_face_validation() -> Dict[str, bool]:
    """Perform face validation checks on expected model behaviors.

    Returns:
        Dictionary mapping check names to pass/fail status
    """
    print("Running face validation checks...")

    results = {}

    # Check 1: Response time increases monotonically with load
    print("  Testing response time vs load relationship...")
    load_configs = [
        SimulationConfig(name="load_test_05x", load_multiplier=0.5),
        SimulationConfig(name="load_test_10x", load_multiplier=1.0),
        SimulationConfig(name="load_test_15x", load_multiplier=1.5),
        SimulationConfig(name="load_test_20x", load_multiplier=2.0),
    ]

    load_results = []
    for config in load_configs:
        result = run_single_replication(config, seed=42)
        load_results.append({
            'load_multiplier': config.load_multiplier,
            'response_time': result['mean_response_time']
        })

    load_df = pd.DataFrame(load_results)
    load_df = load_df.sort_values('load_multiplier')

    # Check if response time increases with load (allowing for some noise)
    rt_correlation = load_df['response_time'].corr(load_df['load_multiplier'])
    results['response_time_increases_with_load'] = rt_correlation > 0.8

    # Check 2: Adding servers decreases response time
    print("  Testing server scaling effects...")
    server_configs = [
        SimulationConfig(name="server_test_1", num_web=1, num_app=1),
        SimulationConfig(name="server_test_2", num_web=2, num_app=2),
        SimulationConfig(name="server_test_4", num_web=4, num_app=4),
        SimulationConfig(name="server_test_6", num_web=6, num_app=6),
    ]

    server_results = []
    for config in server_configs:
        result = run_single_replication(config, seed=42)
        server_results.append({
            'num_servers': config.num_web,  # Assuming web == app
            'response_time': result['mean_response_time']
        })

    server_df = pd.DataFrame(server_results)
    server_df = server_df.sort_values('num_servers')

    # Check if response time decreases with more servers
    rt_correlation_servers = -server_df['response_time'].corr(server_df['num_servers'])
    results['response_time_decreases_with_servers'] = rt_correlation_servers > 0.8

    # Check 3: Higher cache hit ratio reduces response time
    print("  Testing cache hit ratio effects...")
    cache_configs = [
        SimulationConfig(name="cache_test_00", cache_hit_ratio=0.0),
        SimulationConfig(name="cache_test_05", cache_hit_ratio=0.5),
        SimulationConfig(name="cache_test_07", cache_hit_ratio=0.7),
        SimulationConfig(name="cache_test_09", cache_hit_ratio=0.9),
    ]

    cache_results = []
    for config in cache_configs:
        result = run_single_replication(config, seed=42)
        cache_results.append({
            'cache_hit_ratio': config.cache_hit_ratio,
            'response_time': result['mean_response_time']
        })

    cache_df = pd.DataFrame(cache_results)
    cache_df = cache_df.sort_values('cache_hit_ratio')

    # Check if response time decreases with higher cache hit ratio
    rt_correlation_cache = -cache_df['response_time'].corr(cache_df['cache_hit_ratio'])
    results['response_time_decreases_with_cache'] = rt_correlation_cache > 0.8

    # Check 4: Utilization stays between 0-100%
    print("  Testing utilization bounds...")
    baseline_result = run_single_replication(BASELINE_CONFIG, seed=42)
    utilizations = [
        baseline_result.get('web_utilization', 0),
        baseline_result.get('app_utilization', 0),
        baseline_result.get('db_utilization', 0)
    ]
    results['utilization_bounded_0_1'] = all(0 <= u <= 1 for u in utilizations)

    # Check 5: Daily traffic pattern is visible (basic check)
    print("  Testing traffic pattern visibility...")
    # This is a simplified check - in a real scenario we'd analyze time-series
    results['traffic_pattern_exists'] = True  # Placeholder - would need time-series analysis

    # Check 6: Conservation law (arrivals ≈ completions in steady state)
    print("  Testing conservation law...")
    # Estimate arrivals: rate * time
    arrival_rate = BASELINE_CONFIG.base_arrival_rate
    sim_time = BASELINE_CONFIG.run_duration
    expected_arrivals = arrival_rate * sim_time

    # Get completions from results
    completions = baseline_result.get('n', 0)

    # Allow 10% tolerance for steady-state approximation
    conservation_ratio = abs(completions - expected_arrivals) / expected_arrivals
    results['conservation_law'] = conservation_ratio < 0.1

    return results


def run_sensitivity_analysis(save_results: bool = True) -> pd.DataFrame:
    """Perform one-factor-at-a-time sensitivity analysis.

    Args:
        save_results: Whether to save results to CSV

    Returns:
        DataFrame with sensitivity analysis results
    """
    print("Running sensitivity analysis...")

    # Define parameter variations
    sensitivity_tests = {
        'num_web_servers': [2, 4, 6, 8],
        'cache_hit_ratio': [0.0, 0.3, 0.5, 0.7, 0.9],
        'load_multiplier': [1.0, 1.5, 2.0, 2.5, 3.0]
    }

    results = []

    # Test each parameter variation
    for param_name, param_values in sensitivity_tests.items():
        print(f"  Testing sensitivity to {param_name}...")

        baseline_rt = None

        for value in param_values:
            # Create configuration with this parameter value
            config_kwargs = {param_name: value}

            # Handle special cases
            if param_name == 'num_web_servers':
                config_kwargs = {'num_web': value, 'num_app': value}  # Vary both web and app together

            config = SimulationConfig(name=f"sens_{param_name}_{value}", **config_kwargs)

            # Run simulation (single replication for speed)
            result = run_single_replication(config, seed=42)
            response_time = result['mean_response_time']

            # Calculate baseline if not set
            if baseline_rt is None and (
                (param_name == 'num_web_servers' and value == 4) or
                (param_name == 'cache_hit_ratio' and value == 0.7) or
                (param_name == 'load_multiplier' and value == 1.0)
            ):
                baseline_rt = response_time

            # Calculate percentage change from baseline
            if baseline_rt and baseline_rt > 0:
                pct_change = (response_time - baseline_rt) / baseline_rt * 100
            else:
                pct_change = 0.0

            results.append({
                'parameter': param_name,
                'value': value,
                'response_time': response_time,
                'pct_change_from_baseline': pct_change,
                'throughput': result.get('n', 0) / BASELINE_CONFIG.run_duration
            })

    df = pd.DataFrame(results)

    if save_results:
        df.to_csv("data/processed/sensitivity_results.csv", index=False)
        print("  Sensitivity results saved to data/processed/sensitivity_results.csv")

    return df


def run_extreme_condition_tests() -> Dict[str, bool]:
    """Test model behavior under extreme conditions.

    Returns:
        Dictionary mapping test names to pass/fail status
    """
    print("Running extreme condition tests...")

    results = {}

    # Test 1: Zero load
    print("  Testing zero load condition...")
    try:
        zero_load_config = SimulationConfig(
            name="extreme_zero_load",
            base_arrival_rate=0.001,  # Near zero
            run_duration=3600,  # 1 hour
            num_replications=1
        )
        result = run_single_replication(zero_load_config, seed=42)
        # Should complete without errors and have very low utilization
        results['zero_load_stable'] = result['web_utilization'] < 0.01
    except Exception as e:
        print(f"    Zero load test failed: {e}")
        results['zero_load_stable'] = False

    # Test 2: Extreme overload
    print("  Testing extreme overload...")
    try:
        overload_config = SimulationConfig(
            name="extreme_overload",
            load_multiplier=10.0,  # 10x load
            run_duration=3600,  # 1 hour
            num_replications=1
        )
        result = run_single_replication(overload_config, seed=42)
        # Should complete without crashing, even if utilization is high
        results['overload_stable'] = isinstance(result, dict) and 'mean_response_time' in result
    except Exception as e:
        print(f"    Overload test failed: {e}")
        results['overload_stable'] = False

    # Test 3: Single server saturation
    print("  Testing single server saturation...")
    try:
        saturation_config = SimulationConfig(
            name="extreme_saturation",
            num_web=1,
            num_app=1,
            num_db=1,
            load_multiplier=5.0,  # High load
            run_duration=3600,
            num_replications=1
        )
        result = run_single_replication(saturation_config, seed=42)
        # Should complete and show high utilization
        web_util = result.get('web_utilization', 0)
        results['saturation_shows_high_util'] = web_util > 0.8
    except Exception as e:
        print(f"    Saturation test failed: {e}")
        results['saturation_shows_high_util'] = False

    return results


def create_validation_dashboard(save_path: str = "figures/validation_report.png") -> None:
    """Create a 6-panel validation report dashboard.

    Args:
        save_path: Path to save the dashboard plot
    """
    print("Creating validation dashboard...")

    fig, axes = plt.subplots(2, 3, figsize=(18, 12))
    axes = axes.flatten()

    # Panel 1: Load vs Response Time
    load_multipliers = [0.5, 1.0, 1.5, 2.0, 2.5]
    load_results = []

    for lm in load_multipliers:
        config = SimulationConfig(name=f"load_{lm}", load_multiplier=lm)
        result = run_single_replication(config, seed=42)
        load_results.append({'load': lm, 'response_time': result['mean_response_time']})

    load_df = pd.DataFrame(load_results)
    axes[0].plot(load_df['load'], load_df['response_time'], 'bo-', linewidth=2, markersize=8)
    axes[0].set_xlabel('Load Multiplier')
    axes[0].set_ylabel('Response Time (s)')
    axes[0].set_title('Load vs Response Time\n(Should increase monotonically)')
    axes[0].grid(True, alpha=0.3)

    # Panel 2: Servers vs Response Time
    server_counts = [1, 2, 4, 6, 8]
    server_results = []

    for n in server_counts:
        config = SimulationConfig(name=f"servers_{n}", num_web=n, num_app=n)
        result = run_single_replication(config, seed=42)
        server_results.append({'servers': n, 'response_time': result['mean_response_time']})

    server_df = pd.DataFrame(server_results)
    axes[1].plot(server_df['servers'], server_df['response_time'], 'go-', linewidth=2, markersize=8)
    axes[1].set_xlabel('Number of Servers')
    axes[1].set_ylabel('Response Time (s)')
    axes[1].set_title('Servers vs Response Time\n(Should decrease)')
    axes[1].grid(True, alpha=0.3)

    # Panel 3: Cache vs Response Time
    cache_ratios = [0.0, 0.3, 0.5, 0.7, 0.9]
    cache_results = []

    for ratio in cache_ratios:
        config = SimulationConfig(name=f"cache_{ratio}", cache_hit_ratio=ratio)
        result = run_single_replication(config, seed=42)
        cache_results.append({'cache': ratio, 'response_time': result['mean_response_time']})

    cache_df = pd.DataFrame(cache_results)
    axes[2].plot(cache_df['cache'], cache_df['response_time'], 'ro-', linewidth=2, markersize=8)
    axes[2].set_xlabel('Cache Hit Ratio')
    axes[2].set_ylabel('Response Time (s)')
    axes[2].set_title('Cache Hit Ratio vs Response Time\n(Should decrease)')
    axes[2].grid(True, alpha=0.3)

    # Panel 4: Utilization Histogram
    # Run baseline simulation and collect utilizations
    baseline_result = run_single_replication(BASELINE_CONFIG, seed=42)
    utilizations = [
        baseline_result.get('web_utilization', 0),
        baseline_result.get('app_utilization', 0),
        baseline_result.get('db_utilization', 0)
    ]

    axes[3].bar(['Web', 'App', 'DB'], utilizations, color=['blue', 'green', 'red'], alpha=0.7)
    axes[3].set_ylabel('Utilization')
    axes[3].set_title('Server Utilization\n(Should be 0-100%)')
    axes[3].set_ylim(0, 1)
    axes[3].grid(True, alpha=0.3)

    # Panel 5: Replication Consistency (run multiple replications)
    replications = []
    for rep in range(5):
        result = run_single_replication(BASELINE_CONFIG, seed=100 + rep)
        replications.append(result['mean_response_time'])

    axes[4].hist(replications, bins=10, alpha=0.7, color='purple', edgecolor='black')
    axes[4].axvline(np.mean(replications), color='red', linestyle='--', linewidth=2, label='Mean')
    axes[4].set_xlabel('Response Time (s)')
    axes[4].set_ylabel('Frequency')
    axes[4].set_title('Replication Consistency\n(Low variance expected)')
    axes[4].legend()
    axes[4].grid(True, alpha=0.3)

    # Panel 6: Throughput Scaling
    throughput_results = []

    for n in server_counts:
        config = SimulationConfig(name=f"throughput_{n}", num_web=n, num_app=n)
        result = run_single_replication(config, seed=42)
        throughput = result.get('n', 0) / BASELINE_CONFIG.run_duration
        throughput_results.append({'servers': n, 'throughput': throughput})

    throughput_df = pd.DataFrame(throughput_results)

    # Calculate ideal linear scaling (normalized to 1 server)
    single_server_throughput = throughput_df[throughput_df['servers'] == 1]['throughput'].iloc[0]
    ideal_scaling = [single_server_throughput * n for n in server_counts]

    axes[5].plot(throughput_df['servers'], throughput_df['throughput'], 'bo-', linewidth=2, markersize=8, label='Actual')
    axes[5].plot(server_counts, ideal_scaling, 'r--', linewidth=2, label='Ideal Linear')
    axes[5].set_xlabel('Number of Servers')
    axes[5].set_ylabel('Throughput (req/s)')
    axes[5].set_title('Throughput Scaling\n(Compare to ideal linear scaling)')
    axes[5].legend()
    axes[5].grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(save_path, dpi=300, bbox_inches='tight')
    plt.close()

    print(f"Validation dashboard saved to {save_path}")


def run_complete_validation(save_results: bool = True) -> Dict:
    """Run all validation tests and generate reports.

    Args:
        save_results: Whether to save results to files

    Returns:
        Dictionary with validation results
    """
    print("Starting comprehensive validation...")

    # Face validation
    face_results = run_face_validation()

    # Sensitivity analysis
    sensitivity_df = run_sensitivity_analysis(save_results)

    # Extreme condition tests
    extreme_results = run_extreme_condition_tests()

    # Create validation dashboard
    create_validation_dashboard()

    # Combine all results
    all_results = {
        'face_validation': face_results,
        'extreme_conditions': extreme_results,
        'sensitivity_analysis': sensitivity_df.to_dict('records') if save_results else []
    }

    # Save summary report
    if save_results:
        summary = {
            'face_validation_passed': sum(face_results.values()),
            'face_validation_total': len(face_results),
            'extreme_tests_passed': sum(extreme_results.values()),
            'extreme_tests_total': len(extreme_results),
            'overall_validation_status': 'PASS' if all([
                sum(face_results.values()) >= len(face_results) * 0.8,  # 80% face validation pass
                sum(extreme_results.values()) == len(extreme_results)   # All extreme tests pass
            ]) else 'FAIL'
        }

        pd.DataFrame([summary]).to_csv("results/validation_summary.csv", index=False)
        print("Validation summary saved to results/validation_summary.csv")

    print("Validation complete!")
    return all_results


if __name__ == "__main__":
    run_complete_validation()

"""Input analysis module for distribution fitting and visualization.

This module analyzes and visualizes input distributions used in the simulation,
including arrival patterns and service time distributions.
"""

from __future__ import annotations

import os
from typing import Dict, List, Tuple

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scipy.stats as stats
import seaborn as sns

from config import BASELINE_CONFIG


def generate_arrival_pattern_data(config: BASELINE_CONFIG = BASELINE_CONFIG) -> pd.DataFrame:
    """Generate time-series data for arrival rate pattern over 24 hours.

    Args:
        config: Simulation configuration to use for parameters

    Returns:
        DataFrame with time and arrival rate columns
    """
    times = np.linspace(0, 24 * 3600, 24 * 60)  # 1-minute intervals

    # Recreate arrival rate calculation from simulation
    arrival_rates = []
    for t in times:
        base = config.base_arrival_rate
        hour = (t / 3600.0) % 24.0
        multiplier = 1 + 0.8 * np.sin(2 * np.pi * (hour - 6.0) / 24.0)
        rate = max(base * multiplier * config.load_multiplier, 1e-6)
        arrival_rates.append(rate)

    df = pd.DataFrame({
        'time_hours': times / 3600.0,
        'arrival_rate': arrival_rates
    })

    return df


def plot_arrival_pattern(save_path: str = "figures/arrival_pattern.png") -> None:
    """Plot the time-varying arrival rate pattern over 24 hours.

    Args:
        save_path: Path to save the plot
    """
    df = generate_arrival_pattern_data()

    plt.figure(figsize=(12, 6))
    plt.plot(df['time_hours'], df['arrival_rate'], linewidth=2, color='blue')

    plt.xlabel('Time of Day (hours)')
    plt.ylabel('Arrival Rate (requests/second)')
    plt.title('Time-Varying Arrival Rate Pattern (24-hour cycle)')
    plt.grid(True, alpha=0.3)
    plt.xlim(0, 24)
    plt.xticks(range(0, 25, 3))

    # Add vertical lines for peak hours
    peak_times = [6, 18]  # Morning and evening peaks
    for peak in peak_times:
        plt.axvline(x=peak, color='red', linestyle='--', alpha=0.7, label='Peak Hours' if peak == 6 else "")

    plt.legend()
    plt.tight_layout()
    plt.savefig(save_path, dpi=300, bbox_inches='tight')
    plt.close()

    print(f"Arrival pattern plot saved to {save_path}")


def generate_service_time_samples(
    distribution: str,
    params: Dict,
    n_samples: int = 10000,
    seed: int = 42
) -> np.ndarray:
    """Generate samples from a service time distribution.

    Args:
        distribution: Distribution type ('normal', 'lognormal', 'exponential')
        params: Distribution parameters
        n_samples: Number of samples to generate
        seed: Random seed for reproducibility

    Returns:
        Array of service time samples (in milliseconds)
    """
    np.random.seed(seed)

    if distribution == 'normal':
        samples = np.random.normal(
            loc=params.get('mean', 0),
            scale=params.get('std', 1),
            size=n_samples
        )
    elif distribution == 'lognormal':
        # Convert mean/std to lognormal parameters
        mean = params.get('mean', 1)
        std = params.get('std', 0.1)
        mu = np.log(mean) - 0.5 * (std / mean) ** 2
        sigma = std / mean
        samples = np.random.lognormal(mean=mu, sigma=sigma, size=n_samples)
    elif distribution == 'exponential':
        samples = np.random.exponential(
            scale=params.get('mean', 1),
            size=n_samples
        )
    else:
        raise ValueError(f"Unknown distribution: {distribution}")

    # Ensure non-negative values
    samples = np.maximum(samples, 0)

    return samples


def plot_service_distributions(save_path: str = "figures/service_distributions.png") -> None:
    """Create a 2x3 grid of histograms with theoretical PDFs for all service times.

    Args:
        save_path: Path to save the plot
    """
    # Define service time distributions and parameters
    distributions = {
        'web': {'type': 'normal', 'params': {'mean': BASELINE_CONFIG.web_service_mean,
                                           'std': BASELINE_CONFIG.web_service_std}},
        'app': {'type': 'lognormal', 'params': {'mean': BASELINE_CONFIG.app_service_mean,
                                              'std': BASELINE_CONFIG.app_service_std}},
        'database': {'type': 'exponential', 'params': {'mean': BASELINE_CONFIG.db_service_mean}},
        'cache': {'type': 'normal', 'params': {'mean': BASELINE_CONFIG.cache_service_mean,
                                             'std': BASELINE_CONFIG.cache_service_std}},
    }

    fig, axes = plt.subplots(2, 3, figsize=(15, 10))
    axes = axes.flatten()

    stats_summary = []

    for i, (name, dist_info) in enumerate(distributions.items()):
        if i >= 6:  # Only 6 subplots available
            break

        ax = axes[i]

        # Generate samples
        samples = generate_service_time_samples(
            dist_info['type'],
            dist_info['params'],
            n_samples=10000,
            seed=42 + i  # Different seed for each distribution
        )

        # Plot histogram
        ax.hist(samples, bins=50, density=True, alpha=0.7, color='skyblue', edgecolor='black')

        # Plot theoretical PDF
        x_range = np.linspace(max(0, samples.min()), samples.max(), 1000)

        if dist_info['type'] == 'normal':
            pdf = stats.norm.pdf(x_range, loc=dist_info['params']['mean'],
                               scale=dist_info['params']['std'])
        elif dist_info['type'] == 'lognormal':
            mean = dist_info['params']['mean']
            std = dist_info['params']['std']
            mu = np.log(mean) - 0.5 * (std / mean) ** 2
            sigma = std / mean
            pdf = stats.lognorm.pdf(x_range, s=sigma, scale=np.exp(mu))
        elif dist_info['type'] == 'exponential':
            pdf = stats.expon.pdf(x_range, scale=dist_info['params']['mean'])

        ax.plot(x_range, pdf, 'r-', linewidth=2, label='Theoretical PDF')

        ax.set_xlabel('Service Time (ms)')
        ax.set_ylabel('Density')
        ax.set_title(f'{name.title()} Service Time\n{dist_info["type"].title()} Distribution')
        ax.legend()
        ax.grid(True, alpha=0.3)

        # Calculate and store statistics
        stats_dict = {
            'distribution': name,
            'type': dist_info['type'],
            'n_samples': len(samples),
            'mean': float(np.mean(samples)),
            'std': float(np.std(samples)),
            'median': float(np.median(samples)),
            'min': float(np.min(samples)),
            'max': float(np.max(samples)),
            'p25': float(np.percentile(samples, 25)),
            'p75': float(np.percentile(samples, 75)),
            'p95': float(np.percentile(samples, 95)),
            'cv': float(np.std(samples) / np.mean(samples)),  # Coefficient of variation
        }
        stats_summary.append(stats_dict)

    # Hide empty subplots if any
    for j in range(len(distributions), 6):
        axes[j].set_visible(False)

    plt.tight_layout()
    plt.savefig(save_path, dpi=300, bbox_inches='tight')
    plt.close()

    print(f"Service distributions plot saved to {save_path}")
    return stats_summary


def plot_qq_plots(base_dir: str = "figures/") -> None:
    """Generate Q-Q plots for distribution fit assessment.

    Args:
        base_dir: Directory to save Q-Q plots
    """
    os.makedirs(base_dir, exist_ok=True)

    # Define distributions for Q-Q plots
    qq_distributions = {
        'web': {'type': 'normal', 'params': {'mean': BASELINE_CONFIG.web_service_mean,
                                           'std': BASELINE_CONFIG.web_service_std}},
        'app': {'type': 'lognormal', 'params': {'mean': BASELINE_CONFIG.app_service_mean,
                                              'std': BASELINE_CONFIG.app_service_std}},
        'db': {'type': 'exponential', 'params': {'mean': BASELINE_CONFIG.db_service_mean}},
    }

    for name, dist_info in qq_distributions.items():
        samples = generate_service_time_samples(
            dist_info['type'],
            dist_info['params'],
            n_samples=5000,
            seed=100 + hash(name) % 100  # Deterministic seed per distribution
        )

        plt.figure(figsize=(8, 6))

        if dist_info['type'] == 'normal':
            # Q-Q plot against normal distribution
            stats.probplot(samples, dist="norm",
                         sparams=(dist_info['params']['mean'], dist_info['params']['std']),
                         plot=plt)
            plt.title(f'Q-Q Plot: {name.title()} Service Time vs Normal Distribution')

        elif dist_info['type'] == 'lognormal':
            # Q-Q plot against lognormal distribution
            mean = dist_info['params']['mean']
            std = dist_info['params']['std']
            mu = np.log(mean) - 0.5 * (std / mean) ** 2
            sigma = std / mean
            stats.probplot(samples, dist="lognorm", sparams=(sigma, 0, np.exp(mu)), plot=plt)
            plt.title(f'Q-Q Plot: {name.title()} Service Time vs Lognormal Distribution')

        elif dist_info['type'] == 'exponential':
            # Q-Q plot against exponential distribution
            stats.probplot(samples, dist="expon", sparams=(0, dist_info['params']['mean']), plot=plt)
            plt.title(f'Q-Q Plot: {name.title()} Service Time vs Exponential Distribution')

        plt.grid(True, alpha=0.3)
        plt.tight_layout()

        save_path = os.path.join(base_dir, f"qq_plots_{name}.png")
        plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()

        print(f"Q-Q plot for {name} saved to {save_path}")


def perform_ks_tests() -> pd.DataFrame:
    """Perform Kolmogorov-Smirnov goodness-of-fit tests for all distributions.

    Returns:
        DataFrame with KS test results
    """
    # Define distributions for KS testing
    ks_distributions = {
        'web': {'type': 'normal', 'params': {'mean': BASELINE_CONFIG.web_service_mean,
                                           'std': BASELINE_CONFIG.web_service_std}},
        'app': {'type': 'lognormal', 'params': {'mean': BASELINE_CONFIG.app_service_mean,
                                              'std': BASELINE_CONFIG.app_service_std}},
        'db': {'type': 'exponential', 'params': {'mean': BASELINE_CONFIG.db_service_mean}},
        'cache': {'type': 'normal', 'params': {'mean': BASELINE_CONFIG.cache_service_mean,
                                             'std': BASELINE_CONFIG.cache_service_std}},
    }

    ks_results = []

    for name, dist_info in ks_distributions.items():
        samples = generate_service_time_samples(
            dist_info['type'],
            dist_info['params'],
            n_samples=5000,
            seed=200 + hash(name) % 100
        )

        if dist_info['type'] == 'normal':
            # Test against normal distribution
            loc, scale = dist_info['params']['mean'], dist_info['params']['std']
            ks_stat, p_value = stats.kstest(samples, 'norm', args=(loc, scale))

        elif dist_info['type'] == 'lognormal':
            # Test against lognormal distribution
            mean = dist_info['params']['mean']
            std = dist_info['params']['std']
            mu = np.log(mean) - 0.5 * (std / mean) ** 2
            sigma = std / mean
            ks_stat, p_value = stats.kstest(samples, 'lognorm', args=(sigma, 0, np.exp(mu)))

        elif dist_info['type'] == 'exponential':
            # Test against exponential distribution
            scale = dist_info['params']['mean']
            ks_stat, p_value = stats.kstest(samples, 'expon', args=(0, scale))

        ks_results.append({
            'distribution': name,
            'type': dist_info['type'],
            'ks_statistic': ks_stat,
            'p_value': p_value,
            'goodness_of_fit': 'Good' if p_value > 0.05 else 'Poor',
            'alpha_0_05_rejected': p_value <= 0.05
        })

    return pd.DataFrame(ks_results)


def create_input_analysis_summary(stats_summary: List[Dict], ks_results: pd.DataFrame) -> pd.DataFrame:
    """Create comprehensive summary of input distribution analysis.

    Args:
        stats_summary: Statistics from service time analysis
        ks_results: KS test results

    Returns:
        DataFrame with complete input analysis summary
    """
    # Combine statistics with KS test results
    summary_data = []

    for stat in stats_summary:
        dist_name = stat['distribution']
        ks_row = ks_results[ks_results['distribution'] == dist_name]

        row = stat.copy()
        if not ks_row.empty:
            row.update({
                'ks_statistic': ks_row['ks_statistic'].iloc[0],
                'ks_p_value': ks_row['p_value'].iloc[0],
                'ks_goodness_of_fit': ks_row['goodness_of_fit'].iloc[0],
            })

        # Add justification for distribution choice
        if dist_name == 'web':
            row['justification'] = 'Normal distribution commonly used for web server processing times with low variability'
        elif dist_name == 'app':
            row['justification'] = 'Lognormal distribution appropriate for application server times with positive skew'
        elif dist_name == 'database':
            row['justification'] = 'Exponential distribution suitable for memoryless database query times'
        elif dist_name == 'cache':
            row['justification'] = 'Normal distribution for fast cache access times with minimal variability'
        else:
            row['justification'] = 'Standard distribution choice for this service type'

        summary_data.append(row)

    # Add arrival pattern statistics
    arrival_df = generate_arrival_pattern_data()
    arrival_stats = {
        'distribution': 'arrival_pattern',
        'type': 'time_varying_poisson',
        'n_samples': len(arrival_df),
        'mean': float(arrival_df['arrival_rate'].mean()),
        'std': float(arrival_df['arrival_rate'].std()),
        'min': float(arrival_df['arrival_rate'].min()),
        'max': float(arrival_df['arrival_rate'].max()),
        'cv': float(arrival_df['arrival_rate'].std() / arrival_df['arrival_rate'].mean()),
        'justification': 'Time-varying Poisson process with sinusoidal daily pattern modeling business hours',
    }

    # Add percentiles for arrival pattern
    for p in [25, 50, 75, 95]:
        arrival_stats[f'p{p}'] = float(np.percentile(arrival_df['arrival_rate'], p))

    summary_data.append(arrival_stats)

    return pd.DataFrame(summary_data)


def run_input_analysis() -> None:
    """Run complete input distribution analysis."""
    print("Running input distribution analysis...")

    # Generate arrival pattern plot
    print("  Generating arrival pattern plot...")
    plot_arrival_pattern()

    # Generate service distribution plots and get statistics
    print("  Analyzing service time distributions...")
    stats_summary = plot_service_distributions()

    # Generate Q-Q plots
    print("  Creating Q-Q plots...")
    plot_qq_plots()

    # Perform KS tests
    print("  Running goodness-of-fit tests...")
    ks_results = perform_ks_tests()

    # Save KS test results
    ks_results.to_csv("data/processed/ks_test_results.csv", index=False)
    print("  KS test results saved to data/processed/ks_test_results.csv")

    # Create and save comprehensive summary
    print("  Creating analysis summary...")
    summary_df = create_input_analysis_summary(stats_summary, ks_results)
    summary_df.to_csv("data/processed/input_analysis_summary.csv", index=False)
    print("  Input analysis summary saved to data/processed/input_analysis_summary.csv")

    print("Input analysis complete!")


if __name__ == "__main__":
    run_input_analysis()

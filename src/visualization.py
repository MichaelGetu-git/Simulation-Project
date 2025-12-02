from __future__ import annotations

from typing import Callable

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from config import BASELINE_CONFIG


def plot_daily_traffic_pattern(
    base_rate: float = 100.0,
    amplitude: float = 0.8,
    phase_shift: float = 6.0,
    load_multiplier: float = 1.0,
    save_path: str | None = None,
) -> None:
    hours = np.linspace(0, 24, 241)
    lam = base_rate * (
        1 + amplitude * np.sin(2 * np.pi * (hours - phase_shift) / 24.0)
    ) * load_multiplier

    plt.figure(figsize=(8, 4))
    plt.plot(hours, lam, label="Arrival rate (req/s)")
    plt.xlabel("Hour of day")
    plt.ylabel("Arrival rate λ(t)")
    plt.title("Daily Traffic Pattern")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    if save_path:
        plt.savefig(save_path, dpi=200)
    plt.close()


def _load_summary_metrics(path: str = "data/processed/summary_metrics.csv") -> pd.DataFrame:
    return pd.read_csv(path) if pd.io.common.file_exists(path) else pd.DataFrame()


def plot_web_scaling_results(
    summary_path: str = "data/processed/summary_metrics.csv",
    save_path: str | None = None,
) -> None:
    df = _load_summary_metrics(summary_path)
    if df.empty:
        return

    mask = df["config"].str.startswith("web_scaling_")
    sdf = df[mask].copy()
    if sdf.empty:
        return

    sdf["num_web"] = sdf["config"].str.extract(r"web_scaling_(\d+)").astype(int)
    sdf = sdf.sort_values("num_web")

    fig, ax1 = plt.subplots(figsize=(8, 4))
    color_rt = "tab:blue"
    ax1.set_xlabel("Number of web servers")
    ax1.set_ylabel("Mean response time (s)", color=color_rt)
    ax1.errorbar(
        sdf["num_web"],
        sdf["mean_response_time_mean"],
        yerr=sdf["mean_response_time_ci95"],
        fmt="-o",
        color=color_rt,
        label="Response time",
    )
    ax1.tick_params(axis="y", labelcolor=color_rt)
    ax1.axhline(2.0, color="red", linestyle="--", label="SLA 2s")

    ax2 = ax1.twinx()
    color_util = "tab:green"
    ax2.set_ylabel("Web utilization", color=color_util)
    ax2.plot(
        sdf["num_web"],
        sdf["web_utilization_mean"],
        "-s",
        color=color_util,
        label="Web utilization",
    )
    ax2.tick_params(axis="y", labelcolor=color_util)

    fig.tight_layout()
    if save_path:
        plt.savefig(save_path, dpi=200)
    plt.close(fig)


def plot_cache_impact(
    summary_path: str = "data/processed/summary_metrics.csv",
    save_path: str | None = None,
) -> None:
    df = _load_summary_metrics(summary_path)
    if df.empty:
        return

    mask = df["config"].str.startswith("cache_")
    sdf = df[mask].copy()
    if sdf.empty:
        return

    sdf["cache_pct"] = sdf["config"].str.extract(r"cache_(\d+)").astype(int)
    sdf = sdf.sort_values("cache_pct")

    plt.figure(figsize=(8, 4))
    plt.errorbar(
        sdf["cache_pct"],
        sdf["mean_response_time_mean"],
        yerr=sdf["mean_response_time_ci95"],
        fmt="-o",
        label="Mean response time",
    )
    plt.axhline(2.0, color="red", linestyle="--", label="SLA 2s")
    plt.xlabel("Cache hit ratio (%)")
    plt.ylabel("Mean response time (s)")
    plt.title("Cache Impact on Response Time")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    if save_path:
        plt.savefig(save_path, dpi=200)
    plt.close()


def plot_baseline_dashboard(
    summary_path: str = "data/processed/summary_metrics.csv",
    save_path: str | None = None,
) -> None:
    df = _load_summary_metrics(summary_path)
    if df.empty:
        return

    # Try baseline first, then baseline_test if baseline not found
    row = df[df["config"] == BASELINE_CONFIG.name]
    if row.empty:
        row = df[df["config"] == "baseline_test"]
    if row.empty:
        return
    row = row.iloc[0]

    fig, axes = plt.subplots(2, 2, figsize=(10, 6))
    ax1, ax2, ax3, ax4 = axes.flatten()

    # Response time distribution placeholder (no raw RTs here, use summary)
    sns.barplot(
        x=["mean", "p95", "p99"],
        y=[
            row["mean_response_time_mean"],
            row["p95_response_time_mean"],
            row["p99_response_time_mean"],
        ],
        ax=ax1,
    )
    ax1.set_title("Response Time Summary (s)")

    # Utilization
    sns.barplot(
        x=["Web", "App", "DB"],
        y=[
            row["web_utilization_mean"],
            row["app_utilization_mean"],
            row["db_utilization_mean"],
        ],
        ax=ax2,
    )
    ax2.set_ylim(0, 1)
    ax2.set_title("Average Utilization")

    # SLA compliance
    ax3.bar(["SLA"], [row["sla_compliance_mean"]])
    ax3.set_ylim(0, 1)
    ax3.set_title("SLA Compliance")

    # Placeholder for throughput (approx = 1 / mean RT)
    throughput_est = 1.0 / row["mean_response_time_mean"]
    ax4.bar(["Throughput"], [throughput_est])
    ax4.set_title("Approx. Throughput (req/s)")

    fig.suptitle("Baseline Performance Dashboard")
    plt.tight_layout(rect=[0, 0.03, 1, 0.95])
    if save_path:
        plt.savefig(save_path, dpi=200)
    plt.close(fig)


# --- New validation and verification visualization functions ---

def plot_verification_comparison(
    verification_results: list,
    save_path: str = "figures/verification_comparison.png"
) -> None:
    """Create side-by-side bar charts comparing theoretical vs simulated metrics.

    Args:
        verification_results: List of verification test results
        save_path: Path to save the plot
    """
    import pandas as pd

    df = pd.DataFrame(verification_results)

    # Filter to tests that have utilization data
    df = df.dropna(subset=['theoretical_utilization', 'simulated_utilization'])

    if df.empty:
        print("No verification data available for plotting")
        return

    test_names = df['test_name'].values
    theoretical_util = df['theoretical_utilization'].values
    simulated_util = df['simulated_utilization'].values
    theoretical_rt = df['theoretical_mean_response_time'].values
    simulated_rt = df['simulated_mean_response_time'].values

    x = np.arange(len(test_names))
    width = 0.35

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))

    # Utilization comparison
    ax1.bar(x - width/2, theoretical_util, width, label='Theoretical', alpha=0.8, color='blue')
    ax1.bar(x + width/2, simulated_util, width, label='Simulated', alpha=0.8, color='orange')
    ax1.set_xlabel('Test Case')
    ax1.set_ylabel('Utilization')
    ax1.set_title('Utilization: Theoretical vs Simulated')
    ax1.set_xticks(x)
    ax1.set_xticklabels(test_names, rotation=45, ha='right')
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    # Response time comparison
    ax2.bar(x - width/2, theoretical_rt, width, label='Theoretical', alpha=0.8, color='blue')
    ax2.bar(x + width/2, simulated_rt, width, label='Simulated', alpha=0.8, color='orange')
    ax2.set_xlabel('Test Case')
    ax2.set_ylabel('Response Time (s)')
    ax2.set_title('Response Time: Theoretical vs Simulated')
    ax2.set_xticks(x)
    ax2.set_xticklabels(test_names, rotation=45, ha='right')
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(save_path, dpi=300, bbox_inches='tight')
    plt.close()

    print(f"Verification comparison plot saved to {save_path}")


def plot_sensitivity_tornado(
    sensitivity_df: pd.DataFrame,
    save_path: str = "figures/sensitivity_analysis.png"
) -> None:
    """Create tornado diagram showing parameter sensitivities.

    Args:
        sensitivity_df: DataFrame from sensitivity analysis
        save_path: Path to save the plot
    """
    if sensitivity_df.empty:
        print("No sensitivity data available for plotting")
        return

    # Group by parameter and calculate sensitivity range
    param_sensitivity = []

    for param in sensitivity_df['parameter'].unique():
        param_data = sensitivity_df[sensitivity_df['parameter'] == param].copy()

        if len(param_data) > 1:
            min_pct = param_data['pct_change_from_baseline'].min()
            max_pct = param_data['pct_change_from_baseline'].max()
            range_pct = max_pct - min_pct

            param_sensitivity.append({
                'parameter': param,
                'min_change': min_pct,
                'max_change': max_pct,
                'range': range_pct
            })

    if not param_sensitivity:
        print("Insufficient sensitivity data for tornado diagram")
        return

    sens_df = pd.DataFrame(param_sensitivity)
    sens_df = sens_df.sort_values('range', ascending=True)

    # Create tornado diagram
    fig, ax = plt.subplots(figsize=(10, 6))

    y_pos = np.arange(len(sens_df))

    # Plot bars
    for i, (_, row) in enumerate(sens_df.iterrows()):
        min_val = row['min_change']
        max_val = row['max_change']

        if min_val < 0 and max_val > 0:
            # Bar crosses zero
            ax.barh(i, max_val, left=0, height=0.8, color='red', alpha=0.7)
            ax.barh(i, min_val, left=min_val, height=0.8, color='blue', alpha=0.7)
        elif min_val >= 0:
            # All positive
            ax.barh(i, max_val - min_val, left=min_val, height=0.8, color='red', alpha=0.7)
        else:
            # All negative
            ax.barh(i, max_val - min_val, left=min_val, height=0.8, color='blue', alpha=0.7)

    ax.set_yticks(y_pos)
    ax.set_yticklabels([p.replace('_', ' ').title() for p in sens_df['parameter']])
    ax.set_xlabel('% Change in Response Time')
    ax.set_title('Parameter Sensitivity Analysis (Tornado Diagram)')
    ax.grid(True, alpha=0.3)
    ax.axvline(x=0, color='black', linestyle='-', alpha=0.5)

    plt.tight_layout()
    plt.savefig(save_path, dpi=300, bbox_inches='tight')
    plt.close()

    print(f"Sensitivity tornado diagram saved to {save_path}")


def plot_validation_dashboard(
    save_path: str = "figures/validation_report.png"
) -> None:
    """Create 6-panel validation dashboard.

    Note: This function calls the one from validation.py to avoid duplication.

    Args:
        save_path: Path to save the dashboard
    """
    from validation import create_validation_dashboard
    create_validation_dashboard(save_path)


# --- Input analysis visualization functions ---

def plot_service_distributions_grid(
    save_path: str = "figures/service_distributions.png"
) -> None:
    """Create 2x3 grid of service time distribution plots.

    Note: This function calls the one from input_analysis.py to avoid duplication.

    Args:
        save_path: Path to save the plot
    """
    from input_analysis import plot_service_distributions
    plot_service_distributions(save_path)


def plot_arrival_pattern_analysis(
    save_path: str = "figures/arrival_pattern.png"
) -> None:
    """Plot time-varying arrival rate pattern.

    Note: This function calls the one from input_analysis.py to avoid duplication.

    Args:
        save_path: Path to save the plot
    """
    from input_analysis import plot_arrival_pattern
    plot_arrival_pattern(save_path)


def plot_qq_analysis(
    base_dir: str = "figures/"
) -> None:
    """Generate Q-Q plots for distribution fit assessment.

    Note: This function calls the one from input_analysis.py to avoid duplication.

    Args:
        base_dir: Directory to save Q-Q plots
    """
    from input_analysis import plot_qq_plots
    plot_qq_plots(base_dir)



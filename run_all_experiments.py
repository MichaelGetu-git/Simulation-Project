import os
import sys
import argparse

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from experiments import run_all_experiments, run_config, save_results
from config import TEST_CONFIG, BASELINE_CONFIG, BASELINE_TEST_CONFIG, MINI_BASELINE_CONFIG


def main():
    parser = argparse.ArgumentParser(description='Run simulation experiments')
    parser.add_argument('--test', action='store_true',
                       help='Run quick test with reduced parameters')
    parser.add_argument('--baseline', action='store_true',
                       help='Run practical baseline configuration (2.4 hours, 10 req/s)')
    parser.add_argument('--full-baseline', action='store_true',
                       help='Run full baseline configuration (24 hours, 100 req/s) - WARNING: high memory usage')
    parser.add_argument('--mini', action='store_true',
                       help='Run mini baseline (10 req/s, 1 hour, manageable memory)')

    args = parser.parse_args()

    # Ensure data/ and figures/ directories exist
    os.makedirs("data/raw_results", exist_ok=True)
    os.makedirs("data/processed", exist_ok=True)
    os.makedirs("figures", exist_ok=True)

    if args.test:
        print("Running quick test configuration...")
        print(f"Parameters: {TEST_CONFIG.base_arrival_rate} req/s, "
              f"{TEST_CONFIG.run_duration/3600:.1f} hours, "
              f"{TEST_CONFIG.num_replications} replications")
        rep_summaries = run_config(TEST_CONFIG)
        save_results(TEST_CONFIG, rep_summaries)
        print("Test completed!")

    elif args.baseline:
        print("Running practical baseline configuration...")
        print(f"Parameters: {BASELINE_TEST_CONFIG.base_arrival_rate} req/s, "
              f"{BASELINE_TEST_CONFIG.run_duration/3600:.1f} hours, "
              f"{BASELINE_TEST_CONFIG.num_replications} replications")
        rep_summaries = run_config(BASELINE_TEST_CONFIG)
        save_results(BASELINE_TEST_CONFIG, rep_summaries)
        print("Baseline completed!")

    elif args.full_baseline:
        print("Running FULL baseline configuration (24 hours, 100 req/s)...")
        print("WARNING: This requires significant memory and may take 30+ minutes")
        rep_summaries = run_config(BASELINE_CONFIG)
        save_results(BASELINE_CONFIG, rep_summaries)
        print("Full baseline completed!")

    elif args.mini:
        print("Running mini baseline configuration...")
        print(f"Parameters: {MINI_BASELINE_CONFIG.base_arrival_rate} req/s, "
              f"{MINI_BASELINE_CONFIG.run_duration/3600:.1f} hours, "
              f"{MINI_BASELINE_CONFIG.num_replications} replications")
        rep_summaries = run_config(MINI_BASELINE_CONFIG)
        save_results(MINI_BASELINE_CONFIG, rep_summaries)
        print("Mini baseline completed!")

    else:
        print("Starting all simulation experiments...")
        print("This will take ~30+ minutes. Use --test for quick verification.")
        run_all_experiments()
        print("All experiments completed!")


if __name__ == "__main__":
    main()



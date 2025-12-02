"""Validation suite runner for simulation model validation.

This script orchestrates verification, input analysis, and validation testing
of the simulation model to ensure correctness and credibility.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Dict, List

import pandas as pd

# Add src to path for imports
sys.path.insert(0, os.path.dirname(__file__))

from verification import run_all_verification_tests, generate_verification_report, save_verification_report
from input_analysis import run_input_analysis
from validation import run_complete_validation
from visualization import (
    plot_verification_comparison,
    plot_sensitivity_tornado,
    plot_validation_dashboard,
    plot_service_distributions_grid,
    plot_arrival_pattern_analysis,
    plot_qq_analysis
)


def create_directories() -> None:
    """Create necessary directories for outputs."""
    directories = ["results", "figures", "data/processed"]
    for dir_path in directories:
        os.makedirs(dir_path, exist_ok=True)


def run_quick_validation() -> Dict:
    """Run quick validation tests (suitable for development/verification).

    Returns:
        Dictionary with validation results summary
    """
    print("=" * 60)
    print("RUNNING QUICK VALIDATION SUITE")
    print("=" * 60)

    start_time = time.time()
    results = {}

    try:
        # Verification tests
        print("\n1. Running verification tests...")
        verification_results = run_all_verification_tests()
        verification_df = generate_verification_report(verification_results)
        save_verification_report(verification_df)

        # Check if verification passed
        verification_passed = verification_df['overall_pass'].sum()
        verification_total = len(verification_df)
        results['verification'] = {
            'passed': verification_passed,
            'total': verification_total,
            'pass_rate': verification_passed / verification_total if verification_total > 0 else 0
        }

        print(f"   Verification: {verification_passed}/{verification_total} tests passed ({verification_passed/verification_total:.1f})")
        # Basic input analysis
        print("\n2. Running basic input analysis...")
        run_input_analysis()

        # Basic validation (face validation only)
        print("\n3. Running basic validation...")
        from validation import run_face_validation
        face_results = run_face_validation()

        face_passed = sum(face_results.values())
        face_total = len(face_results)
        results['validation'] = {
            'face_passed': face_passed,
            'face_total': face_total,
            'face_pass_rate': face_passed / face_total if face_total > 0 else 0
        }

        print(f"   Verification: {verification_passed}/{verification_total} tests passed ({verification_passed/verification_total:.1f})")
        # Generate key plots
        print("\n4. Generating key validation plots...")
        if verification_results:
            plot_verification_comparison(verification_results)
        plot_validation_dashboard()

    except Exception as e:
        print(f"Error during quick validation: {e}")
        results['error'] = str(e)

    elapsed_time = time.time() - start_time
    results['elapsed_time'] = elapsed_time

    print("Quick validation completed in {:.1f} seconds".format(elapsed_time))
    return results


def run_full_validation() -> Dict:
    """Run complete validation suite with all analyses.

    Returns:
        Dictionary with validation results summary
    """
    print("=" * 60)
    print("RUNNING COMPLETE VALIDATION SUITE")
    print("=" * 60)
    print("This will take approximately 15-30 minutes...")

    start_time = time.time()
    results = {}

    try:
        # Full verification
        print("\n1. Running comprehensive verification tests...")
        verification_results = run_all_verification_tests()
        verification_df = generate_verification_report(verification_results)
        save_verification_report(verification_df)

        verification_passed = verification_df['overall_pass'].sum()
        verification_total = len(verification_df)
        results['verification'] = {
            'passed': verification_passed,
            'total': verification_total,
            'pass_rate': verification_passed / verification_total if verification_total > 0 else 0
        }

        print(f"   Verification: {verification_passed}/{verification_total} tests passed ({verification_passed/verification_total:.1f})")
        # Complete input analysis
        print("\n2. Running complete input distribution analysis...")
        run_input_analysis()

        # Full validation suite
        print("\n3. Running complete validation suite...")
        validation_results = run_complete_validation()

        # Extract validation metrics
        face_results = validation_results.get('face_validation', {})
        face_passed = sum(face_results.values())
        face_total = len(face_results)

        results['validation'] = {
            'face_passed': face_passed,
            'face_total': face_total,
            'face_pass_rate': face_passed / face_total if face_total > 0 else 0,
            'sensitivity_completed': len(validation_results.get('sensitivity_analysis', [])) > 0,
            'extreme_tests_completed': len(validation_results.get('extreme_conditions', [])) > 0
        }

        print(f"   Verification: {verification_passed}/{verification_total} tests passed ({verification_passed/verification_total:.1f})")
        # Generate all visualization plots
        print("\n4. Generating comprehensive validation plots...")
        if verification_results:
            plot_verification_comparison(verification_results)

        # Load sensitivity results for tornado plot
        try:
            sensitivity_df = pd.read_csv("data/processed/sensitivity_results.csv")
            if not sensitivity_df.empty:
                plot_sensitivity_tornado(sensitivity_df)
        except FileNotFoundError:
            print("   Sensitivity results not found, skipping tornado plot")

        plot_validation_dashboard()
        plot_service_distributions_grid()
        plot_arrival_pattern_analysis()
        plot_qq_analysis()

        print("\n5. Validation suite completed successfully!")

    except Exception as e:
        print(f"Error during full validation: {e}")
        results['error'] = str(e)

    elapsed_time = time.time() - start_time
    results['elapsed_time'] = elapsed_time

    print(f"Complete validation finished in {elapsed_time:.1f} seconds")
    return results


def generate_final_report(results: Dict) -> None:
    """Generate final validation report summary.

    Args:
        results: Results dictionary from validation run
    """
    print("\n" + "=" * 60)
    print("VALIDATION REPORT SUMMARY")
    print("=" * 60)

    if 'error' in results:
        print(f"VALIDATION FAILED: {results['error']}")
        return

    # Verification summary
    if 'verification' in results:
        ver = results['verification']
        verification_passed = ver['passed']
        verification_total = ver['total']
        print("\nVERIFICATION TESTS:")
        print(f"   Verification: {verification_passed}/{verification_total} tests passed ({ver['pass_rate']:.1f})")
        if ver['pass_rate'] >= 0.8:
            print("   Status: ✓ PASSED (model behavior matches theory)")
        else:
            print("   Status: ✗ FAILED (significant deviations from theory)")

    # Validation summary
    if 'validation' in results:
        val = results['validation']
        face_passed = val['face_passed']
        face_total = val['face_total']
        print("\nVALIDATION TESTS:")
        print(f"   Face validation: {face_passed}/{face_total} checks passed ({val['face_pass_rate']:.1f})")

        if 'extreme_tests_completed' in val:
            status = "✓ Completed" if val['extreme_tests_completed'] else "✗ Not completed"
            print(f"   Extreme condition tests: {status}")

        if val['face_pass_rate'] >= 0.8:
            print("   Face validation: ✓ PASSED (expected behaviors observed)")
        else:
            print("   Face validation: ✗ FAILED (unexpected model behaviors)")

    # Overall assessment
    verification_ok = results.get('verification', {}).get('pass_rate', 0) >= 0.8
    validation_ok = results.get('validation', {}).get('face_pass_rate', 0) >= 0.8

    print("\nOVERALL ASSESSMENT:")    
    if verification_ok and validation_ok:
        print("   ✓ MODEL VALIDATION SUCCESSFUL")
        print("   The simulation model demonstrates acceptable fidelity to theoretical predictions")
        print("   and exhibits expected behavioral characteristics.")
    else:
        print("   ✗ MODEL VALIDATION ISSUES DETECTED")
        if not verification_ok:
            print("   - Model deviates significantly from queueing theory predictions")
        if not validation_ok:
            print("   - Model exhibits unexpected behavioral characteristics")

    elapsed = results.get('elapsed_time', 0)
    print(f"\nTotal execution time: {elapsed:.1f} seconds")

    # File outputs summary
    print("\nGENERATED FILES:")    
    print("   Results: results/verification_report.csv, results/validation_summary.csv")
    print("   Data: data/processed/input_analysis_summary.csv, data/processed/sensitivity_results.csv")
    print("   Figures: figures/verification_comparison.png, figures/validation_report.png,")
    print("            figures/service_distributions.png, figures/arrival_pattern.png")


def main():
    """Main entry point for validation suite."""
    parser = argparse.ArgumentParser(
        description='Run simulation model validation suite',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python src/run_validation.py --quick    # Fast verification (5-10 min)
  python src/run_validation.py --full     # Complete validation (15-30 min)
        """
    )

    parser.add_argument(
        '--quick',
        action='store_true',
        help='Run quick validation tests (verification + basic validation)'
    )

    parser.add_argument(
        '--full',
        action='store_true',
        help='Run complete validation suite (all analyses)'
    )

    args = parser.parse_args()

    if not args.quick and not args.full:
        parser.error("Must specify either --quick or --full")

    if args.quick and args.full:
        parser.error("Cannot specify both --quick and --full")

    # Create necessary directories
    create_directories()

    # Run appropriate validation suite
    if args.quick:
        results = run_quick_validation()
    else:  # args.full
        results = run_full_validation()

    # Generate final report
    generate_final_report(results)


if __name__ == "__main__":
    main()

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple

import numpy as np
from scipy import stats


SLA_THRESHOLD_SECONDS = 2.0


@dataclass
class RequestRecord:
    response_time: float
    completion_time: float
    # arrival_time: float  # Removed to save memory - calculate hour_of_day differently
    hour_of_day: int  # Hour when request arrived (0-23)


@dataclass
class TierUtilizationRecord:
    busy_time: float = 0.0
    last_change: float = 0.0
    in_use: int = 0
    capacity: int = 1


@dataclass
class QueueRecord:
    """Record for tracking queue statistics."""
    length: int = 0
    max_length: int = 0
    last_change: float = 0.0
    time_weighted_sum: float = 0.0  # For calculating time-averaged queue length


@dataclass
class MetricsCollector:
    warmup_end: float
    horizon_end: float
    config_name: str

    # Memory optimization: reduce request storage frequency
    requests: List[RequestRecord] = field(default_factory=list)
    _request_sample_rate: int = 100  # Only store every 100th request for detailed analysis
    _request_counter: int = 0

    web_util: TierUtilizationRecord = field(default_factory=TierUtilizationRecord)
    app_util: TierUtilizationRecord = field(default_factory=TierUtilizationRecord)
    db_util: TierUtilizationRecord = field(default_factory=TierUtilizationRecord)

    # Enhanced metrics
    web_queue: QueueRecord = field(default_factory=QueueRecord)
    app_queue: QueueRecord = field(default_factory=QueueRecord)
    db_queue: QueueRecord = field(default_factory=QueueRecord)

    total_arrivals: int = 0
    total_completions: int = 0
    dropped_requests: int = 0  # For future use if we add dropping logic

    # Aggregated statistics (memory efficient)
    response_time_sum: float = 0.0
    response_time_squared_sum: float = 0.0
    hourly_completion_counts: Dict[int, int] = field(default_factory=lambda: {h: 0 for h in range(24)})

    def record_request(self, response_time: float, completion_time: float, hour_of_day: int) -> None:
        if completion_time < self.warmup_end:
            return

        self.total_completions += 1
        self._request_counter += 1

        # Aggregate statistics for memory efficiency
        self.response_time_sum += response_time
        self.response_time_squared_sum += response_time ** 2
        self.hourly_completion_counts[hour_of_day] += 1

        # Sample requests for detailed analysis (memory optimization)
        if self._request_counter % self._request_sample_rate == 0:
            self.requests.append(RequestRecord(response_time, completion_time, hour_of_day))

    def _update_util(
        self,
        record: TierUtilizationRecord,
        now: float,
        new_in_use: int,
    ) -> None:
        if now > self.warmup_end:
            effective_start = max(self.warmup_end, record.last_change)
            if now > effective_start and record.in_use > 0:
                record.busy_time += (now - effective_start) * (
                    record.in_use / record.capacity
                )
        record.in_use = new_in_use
        record.last_change = now

    def update_web_util(self, now: float, in_use: int) -> None:
        self._update_util(self.web_util, now, in_use)

    def update_app_util(self, now: float, in_use: int) -> None:
        self._update_util(self.app_util, now, in_use)

    def update_db_util(self, now: float, in_use: int) -> None:
        self._update_util(self.db_util, now, in_use)

    # Queue tracking methods
    def _update_queue(self, queue_record: QueueRecord, now: float, new_length: int) -> None:
        """Update queue statistics with time-weighted calculations."""
        if now > self.warmup_end:
            effective_start = max(self.warmup_end, queue_record.last_change)
            if now > effective_start:
                time_interval = now - effective_start
                queue_record.time_weighted_sum += queue_record.length * time_interval

        queue_record.length = new_length
        queue_record.max_length = max(queue_record.max_length, new_length)
        queue_record.last_change = now

    def update_web_queue(self, now: float, queue_length: int) -> None:
        self._update_queue(self.web_queue, now, queue_length)

    def update_app_queue(self, now: float, queue_length: int) -> None:
        self._update_queue(self.app_queue, now, queue_length)

    def update_db_queue(self, now: float, queue_length: int) -> None:
        self._update_queue(self.db_queue, now, queue_length)

    def record_arrival(self) -> None:
        """Record a request arrival."""
        self.total_arrivals += 1

    def finalize(self) -> None:
        for rec in (self.web_util, self.app_util, self.db_util):
            self._update_util(rec, self.horizon_end, rec.in_use)

        # Finalize queue statistics
        for queue_rec in (self.web_queue, self.app_queue, self.db_queue):
            self._update_queue(queue_rec, self.horizon_end, queue_rec.length)

    def summary(self) -> Dict:
        self.finalize()

        if self.total_completions == 0:
            return {
                "config": self.config_name,
                "n": 0,
                "mean_response_time": np.nan,
                "total_arrivals": self.total_arrivals,
                "total_completions": self.total_completions,
                "dropped_requests": self.dropped_requests,
            }

        # Use aggregated statistics for memory efficiency
        n = self.total_completions
        mean_rt = self.response_time_sum / n
        variance = (self.response_time_squared_sum / n) - (mean_rt ** 2)
        std_rt = np.sqrt(max(0, variance))  # Ensure non-negative

        # For percentiles, use sampled requests if available, otherwise estimate
        if self.requests:
            rts_sampled = np.array([r.response_time for r in self.requests])
            p50 = float(np.percentile(rts_sampled, 50))
            p95 = float(np.percentile(rts_sampled, 95))
            p99 = float(np.percentile(rts_sampled, 99))
            sla_ok = (rts_sampled <= SLA_THRESHOLD_SECONDS).astype(float)
            sla_rate = float(np.mean(sla_ok))
        else:
            # Estimate percentiles using normal distribution assumption
            p50 = mean_rt
            p95 = mean_rt + 1.645 * std_rt  # Approximate 95th percentile
            p99 = mean_rt + 2.326 * std_rt  # Approximate 99th percentile
            sla_rate = 1.0 - stats.norm.cdf(SLA_THRESHOLD_SECONDS, mean_rt, std_rt)

        # Confidence interval calculation
        if n > 1:
            tval = stats.t.ppf(0.975, df=n-1)
            ci_rt = tval * std_rt / np.sqrt(n)
        else:
            ci_rt = np.nan

        horizon = max(self.horizon_end - self.warmup_end, 1e-9)

        def util(rec: TierUtilizationRecord) -> float:
            return rec.busy_time / horizon if horizon > 0 else np.nan

        def avg_queue_length(queue_rec: QueueRecord) -> float:
            return queue_rec.time_weighted_sum / horizon if horizon > 0 else 0.0

        # Calculate cost breakdowns (cost per hour * utilization * time in hours)
        time_hours = horizon / 3600.0

        # Import config for cost parameters - using BASELINE_CONFIG as default
        from config import BASELINE_CONFIG
        web_cost = BASELINE_CONFIG.cost_web_server * self.web_util.capacity * util(self.web_util) * time_hours
        app_cost = BASELINE_CONFIG.cost_app_server * self.app_util.capacity * util(self.app_util) * time_hours
        db_cost = BASELINE_CONFIG.cost_db_connection * self.db_util.capacity * util(self.db_util) * time_hours
        total_cost = web_cost + app_cost + db_cost

        # Time-series data (hourly completion statistics)
        hourly_stats = {}
        total_hourly_completions = sum(self.hourly_completion_counts.values())
        for hour in range(24):
            hourly_stats[f'hour_{hour}_count'] = self.hourly_completion_counts[hour]
            hourly_stats[f'hour_{hour}_fraction'] = (
                self.hourly_completion_counts[hour] / total_hourly_completions
                if total_hourly_completions > 0 else 0
            )

        return {
            # Basic metrics
            "config": self.config_name,
            "n": n,
            "mean_response_time": mean_rt,
            "mean_response_time_ci95": ci_rt,
            "p50_response_time": p50,
            "p95_response_time": p95,
            "p99_response_time": p99,
            "sla_compliance": sla_rate,

            # Per-tier utilization
            "web_utilization": util(self.web_util),
            "app_utilization": util(self.app_util),
            "db_utilization": util(self.db_util),

            # Queue statistics
            "web_avg_queue_length": avg_queue_length(self.web_queue),
            "web_max_queue_length": self.web_queue.max_length,
            "app_avg_queue_length": avg_queue_length(self.app_queue),
            "app_max_queue_length": self.app_queue.max_length,
            "db_avg_queue_length": avg_queue_length(self.db_queue),
            "db_max_queue_length": self.db_queue.max_length,

            # Request counting
            "total_arrivals": self.total_arrivals,
            "total_completions": self.total_completions,
            "dropped_requests": self.dropped_requests,

            # Cost breakdown
            "web_server_cost": web_cost,
            "app_server_cost": app_cost,
            "db_connection_cost": db_cost,
            "total_cost": total_cost,

            # Time-series data (hourly completion statistics)
            **hourly_stats,
        }


def aggregate_replications(rep_summaries: List[Dict]) -> Dict:
    if not rep_summaries:
        return {}

    # Basic performance metrics
    basic_keys = [
        "mean_response_time", "p50_response_time", "p95_response_time", "p99_response_time",
        "sla_compliance", "web_utilization", "app_utilization", "db_utilization"
    ]

    # Queue statistics
    queue_keys = [
        "web_avg_queue_length", "web_max_queue_length",
        "app_avg_queue_length", "app_max_queue_length",
        "db_avg_queue_length", "db_max_queue_length"
    ]

    # Cost metrics
    cost_keys = ["web_server_cost", "app_server_cost", "db_connection_cost", "total_cost"]

    # Request counting
    counting_keys = ["total_arrivals", "total_completions", "dropped_requests"]

    all_keys = basic_keys + queue_keys + cost_keys + counting_keys

    rep_count = len(rep_summaries)
    out: Dict[str, float] = {"replications": rep_count}

    for key in all_keys:
        if key in rep_summaries[0]:  # Check if key exists in results
            vals = np.array([rs.get(key, np.nan) for rs in rep_summaries], dtype=float)
            m = float(np.nanmean(vals))
            s = float(np.nanstd(vals, ddof=1)) if rep_count > 1 else np.nan
            if rep_count > 1 and not np.isnan(s):
                tval = stats.t.ppf(0.975, df=rep_count - 1)
                half_width = tval * s / np.sqrt(rep_count)
            else:
                half_width = np.nan
            out[f"{key}_mean"] = m
            out[f"{key}_ci95"] = half_width

    out["config"] = rep_summaries[0].get("config", "")
    return out




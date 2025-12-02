from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

import numpy as np
import simpy

from config import SimulationConfig
from metrics import MetricsCollector


@dataclass
class Request:
    id: int
    arrival_time: float
    completion_time: float = 0.0

    def response_time(self) -> float:
        return self.completion_time - self.arrival_time


class WebApplication:
    """Three-tier web application model."""

    def __init__(self, env: simpy.Environment, config: SimulationConfig):
        self.env = env
        self.cfg = config

        # Use PreemptiveResource with capacity limits to prevent unbounded queue growth
        # For high-load scenarios, we'll use a large but bounded capacity
        max_queue_size = 100000  # Limit queue to prevent memory issues
        
        self.web_servers = simpy.Resource(env, capacity=config.num_web)
        self.app_servers = simpy.Resource(env, capacity=config.num_app)
        self.db_connections = simpy.Resource(env, capacity=config.num_db)
        
        self._max_queue_size = max_queue_size
        self._dropped_requests = 0

        self.metrics = MetricsCollector(
            warmup_end=config.warmup_duration,
            horizon_end=config.warmup_duration + config.run_duration,
            config_name=config.name,
        )

        self._web_in_use = 0
        self._app_in_use = 0
        self._db_in_use = 0

        self.request_counter = 0
        self.progress_counter = 0

    # --- arrival process ---

    def arrival_rate(self, t: float) -> float:
        base = self.cfg.base_arrival_rate
        hour = (t / 3600.0) % 24.0
        multiplier = 1 + 0.8 * np.sin(2 * np.pi * (hour - 6.0) / 24.0)
        return max(base * multiplier * self.cfg.load_multiplier, 1e-6)

    def request_generator(self) -> simpy.events.Event:
        while True:
            current_rate = self.arrival_rate(self.env.now)
            inter_arrival = np.random.exponential(1.0 / current_rate)
            yield self.env.timeout(inter_arrival)

            self.request_counter += 1
            req = Request(id=self.request_counter, arrival_time=self.env.now)
            self.metrics.record_arrival()  # Record arrival
            self.env.process(self.process_request(req))

    # --- request lifecycle ---

    def process_request(self, req: Request) -> simpy.events.Event:
        # Check queue size before processing - drop request if queues are too full
        if len(self.web_servers.queue) > self._max_queue_size:
            self._dropped_requests += 1
            self.metrics.dropped_requests += 1
            return
        
        # Web tier
        # Record queue length before requesting resource
        self.metrics.update_web_queue(self.env.now, len(self.web_servers.queue))

        try:
            with self.web_servers.request() as r_web:
                # Update queue length after acquiring resource (should be 0 for this request)
                self.metrics.update_web_queue(self.env.now, len(self.web_servers.queue))

                yield r_web
                self._web_in_use += 1
                self.metrics.update_web_util(self.env.now, self._web_in_use)
                service_time = max(
                    0.0,
                    np.random.normal(
                        self.cfg.web_service_mean,
                        self.cfg.web_service_std,
                    ),
                )
                yield self.env.timeout(service_time / 1000.0)
                self._web_in_use -= 1
                self.metrics.update_web_util(self.env.now, self._web_in_use)

            # App tier
            # Record queue length before requesting resource
            self.metrics.update_app_queue(self.env.now, len(self.app_servers.queue))

            with self.app_servers.request() as r_app:
                # Update queue length after acquiring resource
                self.metrics.update_app_queue(self.env.now, len(self.app_servers.queue))

                yield r_app
                self._app_in_use += 1
                self.metrics.update_app_util(self.env.now, self._app_in_use)

                mu = np.log(self.cfg.app_service_mean) - (
                    0.5
                    * (self.cfg.app_service_std / self.cfg.app_service_mean) ** 2
                )
                sigma = self.cfg.app_service_std / self.cfg.app_service_mean
                service_time = np.random.lognormal(mean=mu, sigma=sigma)
                yield self.env.timeout(service_time / 1000.0)
                self._app_in_use -= 1
                self.metrics.update_app_util(self.env.now, self._app_in_use)

            # Data tier: cache + DB
            cache_hit = np.random.random() < self.cfg.cache_hit_ratio
            if cache_hit:
                service_time = max(
                    0.0,
                    np.random.normal(
                        self.cfg.cache_service_mean,
                        self.cfg.cache_service_std,
                    ),
                )
                yield self.env.timeout(service_time / 1000.0)
            else:
                # Record queue length before requesting DB resource
                self.metrics.update_db_queue(self.env.now, len(self.db_connections.queue))

                with self.db_connections.request() as r_db:
                    # Update queue length after acquiring resource
                    self.metrics.update_db_queue(self.env.now, len(self.db_connections.queue))

                    yield r_db
                    self._db_in_use += 1
                    self.metrics.update_db_util(self.env.now, self._db_in_use)
                    service_time = np.random.exponential(self.cfg.db_service_mean)
                    yield self.env.timeout(service_time / 1000.0)
                    self._db_in_use -= 1
                    self.metrics.update_db_util(self.env.now, self._db_in_use)

            req.completion_time = self.env.now
            hour_of_day = int((req.arrival_time // 3600) % 24)
            self.metrics.record_request(req.response_time(), req.completion_time, hour_of_day)

            # Progress reporting
            self.progress_counter += 1
            if self.progress_counter % 10000 == 0:  # Report every 10k instead of 1k
                current_time = self.env.now
                progress_pct = (current_time / (self.cfg.warmup_duration + self.cfg.run_duration)) * 100
                print(f"  Completed {self.progress_counter} requests ({progress_pct:.1f}% through simulation)")
        except Exception as e:
            # Handle any errors gracefully
            self._dropped_requests += 1
            self.metrics.dropped_requests += 1

    # --- execution ---

    def run(self, seed: int) -> Dict:
        np.random.seed(seed)
        self.env.process(self.request_generator())

        self.env.run(until=self.cfg.warmup_duration + self.cfg.run_duration)
        return self.metrics.summary()


def run_single_replication(config: SimulationConfig, seed: int) -> Dict:
    env = simpy.Environment()
    model = WebApplication(env, config)
    return model.run(seed=seed)




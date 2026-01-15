from collections import defaultdict
from typing import Dict, List
import threading


class MetricsRegistry:
    def __init__(self):
        self.counters: Dict[str, Dict[tuple, int]] = defaultdict(lambda: defaultdict(int))
        self.histograms: Dict[str, List[float]] = defaultdict(list)
        self.lock = threading.Lock()
    
    def increment_counter(self, name: str, labels: Dict[str, str], value: int = 1):
        with self.lock:
            label_tuple = tuple(sorted(labels.items()))
            self.counters[name][label_tuple] += value
    
    def observe(self, name: str, value: float):
        with self.lock:
            self.histograms[name].append(value)
    
    def generate_metrics(self) -> str:
        with self.lock:
            lines = []
            
            # Counters
            for name, label_values in self.counters.items():
                lines.append(f"# HELP {name} Total count")
                lines.append(f"# TYPE {name} counter")
                for label_tuple, count in label_values.items():
                    labels_str = ",".join([f'{k}="{v}"' for k, v in label_tuple])
                    lines.append(f"{name}{{{labels_str}}} {count}")
            
            # Histograms
            for name, values in self.histograms.items():
                if not values:
                    continue
                
                lines.append(f"# HELP {name} Request latency in milliseconds")
                lines.append(f"# TYPE {name} histogram")
                
                # Define buckets
                buckets = [100, 500, 1000, 5000, float('inf')]
                counts = [0] * len(buckets)
                
                for v in values:
                    for i, bucket in enumerate(buckets):
                        if v <= bucket:
                            counts[i] += 1
                
                # Output buckets
                for i, bucket in enumerate(buckets):
                    le = "+Inf" if bucket == float('inf') else str(int(bucket))
                    lines.append(f'{name}_bucket{{le="{le}"}} {counts[i]}')
                
                lines.append(f"{name}_count {len(values)}")
                lines.append(f"{name}_sum {sum(values)}")
            
            return "\n".join(lines) + "\n"


metrics_registry = MetricsRegistry()


def increment_counter(name: str, labels: Dict[str, str], value: int = 1):
    metrics_registry.increment_counter(name, labels, value)


def observe_latency(name: str, value: float):
    metrics_registry.observe(name, value)

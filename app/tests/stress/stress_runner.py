"""
Stress Test Runner - Automated Load Testing
Chạy stress test tự động với nhiều mức tải (10, 50, 100 users)
và thu thập metrics hệ thống (CPU, RAM).

Cách chạy:
    python tests/stress/stress_runner.py
"""

import subprocess
import time
import json
import os
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any
from dataclasses import dataclass, asdict
import threading

try:
    import psutil
except ImportError:
    print("Installing psutil...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "psutil"])
    import psutil


# =============================================================================
# Configuration
# =============================================================================

@dataclass
class TestConfig:
    """Configuration for a single stress test run."""
    users: int
    spawn_rate: int
    duration_seconds: int
    host: str = "http://localhost:8000"


# Default test configurations
DEFAULT_CONFIGS = [
    TestConfig(users=10, spawn_rate=2, duration_seconds=300),   # 10 users, 5 min
    TestConfig(users=50, spawn_rate=5, duration_seconds=300),   # 50 users, 5 min
    TestConfig(users=100, spawn_rate=10, duration_seconds=300), # 100 users, 5 min
]


@dataclass
class TestResult:
    """Results from a single stress test run."""
    users: int
    duration_seconds: int
    total_requests: int
    requests_per_second: float
    median_response_time: float
    percentile_95: float
    error_rate: float
    avg_cpu_usage: float
    avg_ram_usage: float
    timestamp: str


# =============================================================================
# System Metrics Collector
# =============================================================================

class SystemMetricsCollector:
    """Collects CPU and RAM usage during stress test."""
    
    def __init__(self):
        self.cpu_samples: List[float] = []
        self.ram_samples: List[float] = []
        self._running = False
        self._thread = None
    
    def start(self, interval: float = 1.0):
        """Start collecting metrics in background thread."""
        self._running = True
        self._thread = threading.Thread(target=self._collect, args=(interval,))
        self._thread.daemon = True
        self._thread.start()
    
    def stop(self) -> tuple:
        """Stop collecting and return averages."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)
        
        avg_cpu = sum(self.cpu_samples) / len(self.cpu_samples) if self.cpu_samples else 0
        avg_ram = sum(self.ram_samples) / len(self.ram_samples) if self.ram_samples else 0
        
        return avg_cpu, avg_ram
    
    def _collect(self, interval: float):
        """Background collection loop."""
        while self._running:
            self.cpu_samples.append(psutil.cpu_percent())
            self.ram_samples.append(psutil.virtual_memory().percent)
            time.sleep(interval)


# =============================================================================
# Stress Test Runner
# =============================================================================

class StressTestRunner:
    """
    Runs Locust stress tests programmatically and collects results.
    """
    
    def __init__(self, locustfile_path: str = None):
        if locustfile_path is None:
            # Default to locustfile.py in same directory
            self.locustfile = Path(__file__).parent / "locustfile.py"
        else:
            self.locustfile = Path(locustfile_path)
        
        self.results_dir = Path(__file__).parent / "results"
        self.results_dir.mkdir(exist_ok=True)
    
    def run_test(self, config: TestConfig) -> TestResult:
        """
        Run a single stress test with given configuration.
        """
        print(f"\n{'='*60}")
        print(f"🚀 Starting stress test: {config.users} users for {config.duration_seconds}s")
        print(f"{'='*60}")
        
        # Setup output files
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        csv_prefix = self.results_dir / f"stats_{config.users}users_{timestamp}"
        
        # Start system metrics collection
        metrics_collector = SystemMetricsCollector()
        metrics_collector.start(interval=1.0)
        
        # Run Locust in headless mode
        cmd = [
            sys.executable, "-m", "locust",
            "-f", str(self.locustfile),
            "--headless",
            "-u", str(config.users),
            "-r", str(config.spawn_rate),
            "-t", f"{config.duration_seconds}s",
            "--host", config.host,
            "--csv", str(csv_prefix),
            "--csv-full-history"
        ]
        
        print(f"Running: {' '.join(cmd)}")
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=config.duration_seconds + 60  # Extra time for startup/shutdown
            )
            
            if result.returncode != 0:
                print(f"⚠️ Locust exited with code {result.returncode}")
                print(f"stderr: {result.stderr[:500]}")
        except subprocess.TimeoutExpired:
            print("⚠️ Test timed out")
        except Exception as e:
            print(f"❌ Error running Locust: {e}")
        
        # Stop metrics collection
        avg_cpu, avg_ram = metrics_collector.stop()
        
        # Parse Locust results from CSV
        stats = self._parse_locust_stats(csv_prefix)
        
        result = TestResult(
            users=config.users,
            duration_seconds=config.duration_seconds,
            total_requests=stats.get("total_requests", 0),
            requests_per_second=stats.get("rps", 0),
            median_response_time=stats.get("median", 0),
            percentile_95=stats.get("p95", 0),
            error_rate=stats.get("error_rate", 0),
            avg_cpu_usage=round(avg_cpu, 1),
            avg_ram_usage=round(avg_ram, 1),
            timestamp=datetime.now().isoformat()
        )
        
        print(f"\n📊 Results for {config.users} users:")
        print(f"   RPS: {result.requests_per_second}")
        print(f"   Median RT: {result.median_response_time}ms")
        print(f"   P95: {result.percentile_95}ms")
        print(f"   Error Rate: {result.error_rate}%")
        print(f"   CPU: {result.avg_cpu_usage}%")
        print(f"   RAM: {result.avg_ram_usage}%")
        
        return result
    
    def _parse_locust_stats(self, csv_prefix: Path) -> Dict[str, Any]:
        """Parse Locust CSV output to extract key metrics."""
        stats_file = Path(f"{csv_prefix}_stats.csv")
        
        if not stats_file.exists():
            print(f"⚠️ Stats file not found: {stats_file}")
            return {}
        
        try:
            import csv
            with open(stats_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                rows = list(reader)
            
            # Find the "Aggregated" row (total stats)
            for row in rows:
                if row.get("Name") == "Aggregated":
                    total_requests = int(row.get("Request Count", 0))
                    failures = int(row.get("Failure Count", 0))
                    
                    return {
                        "total_requests": total_requests,
                        "rps": float(row.get("Requests/s", 0)),
                        "median": float(row.get("Median Response Time", 0)),
                        "p95": float(row.get("95%", 0)),
                        "error_rate": round((failures / total_requests * 100) if total_requests > 0 else 0, 2)
                    }
        except Exception as e:
            print(f"⚠️ Error parsing stats: {e}")
        
        return {}
    
    def run_all_tests(self, configs: List[TestConfig] = None) -> List[TestResult]:
        """Run all configured stress tests sequentially."""
        if configs is None:
            configs = DEFAULT_CONFIGS
        
        results = []
        
        for config in configs:
            result = self.run_test(config)
            results.append(result)
            
            # Cool down period between tests
            print("\n⏳ Cooling down for 30 seconds...")
            time.sleep(30)
        
        # Save results
        self._save_results(results)
        
        return results
    
    def _save_results(self, results: List[TestResult]):
        """Save results to JSON file."""
        output_file = self.results_dir / f"stress_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump([asdict(r) for r in results], f, indent=2, ensure_ascii=False)
        
        print(f"\n💾 Results saved to: {output_file}")


# =============================================================================
# Main Entry Point
# =============================================================================

def main():
    """Run the full stress test suite."""
    print("=" * 60)
    print("🔥 E-Commerce AI Agent - Stress Test Suite")
    print("=" * 60)
    print(f"Start time: {datetime.now().isoformat()}")
    print(f"Test configurations: 10, 50, 100 users (5 minutes each)")
    print("=" * 60)
    
    runner = StressTestRunner()
    results = runner.run_all_tests()
    
    # Generate report
    from tests.stress.report_generator import generate_markdown_report
    generate_markdown_report(results)
    
    print("\n" + "=" * 60)
    print("✅ All stress tests completed!")
    print("=" * 60)


if __name__ == "__main__":
    main()

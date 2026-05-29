from src.metrics import compute_efficiency, compute_speedup, compute_throughput


def test_benchmark_formulas() -> None:
    speedup = compute_speedup(10.0, 2.5)

    assert speedup == 4.0
    assert compute_efficiency(speedup, 4) == 1.0
    assert compute_throughput(1000, 2.0) == 500.0


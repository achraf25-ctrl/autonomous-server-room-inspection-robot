"""Compare open routes without ROS or a costmap."""
import csv
from pathlib import Path
import random
from statistics import mean, stdev
from time import perf_counter_ns

from src.inspection_bot_nav.inspection_bot_nav import tsp_planner as planner


def benchmark():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    nav = Path(planner.__file__).resolve().parents[1]
    start, points = planner.load_inspection_points(nav / "config/inspection_points.yaml")
    rows = []
    fig, axes = plt.subplots(1, 3, figsize=(12, 4), layout="constrained")
    for count in [4, 8, len(points)]:
        subset = points[:count]
        original = list(range(count))
        baseline = planner.tour_length(start, subset, original)
        for seed in range(10):
            rng = random.Random(seed)
            methods = {
                "YAML": original.copy,
                "Random": lambda: rng.sample(original, count),
                "Nearest": lambda: planner.nearest_neighbor_order(start, subset),
                "Nearest + 2-opt": lambda: planner.two_opt(
                    start, subset, planner.nearest_neighbor_order(start, subset)
                ),
            }
            for label, solve in methods.items():
                begin = perf_counter_ns()
                order = solve()
                elapsed = (perf_counter_ns() - begin) / 1000
                assert sorted(order) == original
                length = planner.tour_length(start, subset, order)
                rows.append([count, seed, label, length, 100*(1-length/baseline), elapsed])
                if seed == 0 and count == len(points) and label != "Random":
                    coords = [start] + [(points[i]["x"], points[i]["y"]) for i in order]
                    ax = axes[["YAML", "Nearest", "Nearest + 2-opt"].index(label)]
                    ax.plot(*zip(*coords), "o-", color="#176883")
                    ax.scatter(*start, marker="*", s=180, color="#df6521", zorder=4)
                    ax.set(title=f"{label}   {length:.2f} m", xlabel="x (m)", ylabel="y (m)")
                    ax.set_aspect("equal")
        for label in methods:
            sample = [r for r in rows if r[0] == count and r[2] == label]
            times = [r[-1] for r in sample]
            print(count, label, mean(r[3] for r in sample), mean(times), stdev(times))
    fig.suptitle("Inspection order from the start (star)   /   straight segments ignore obstacles")
    fig.savefig("routes.png", dpi=145)
    with open("routes.csv", "w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["points", "seed", "method", "length_m", "saving_pct", "runtime_us"])
        writer.writerows(rows)


if __name__ == "__main__":
    benchmark()

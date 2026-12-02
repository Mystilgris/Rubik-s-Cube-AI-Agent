"""
Measures the runtime and move length of each model.
Outputs a csv with the following: solver (model), scramble_length, trial, scramble, moves, ms, solution, error
Also outputs a summary file containing solver, scramble length, number of cubes solved, average moves taken, and average ms 
"""

import csv
import random
import statistics
import time

from Cube import RubiksCube

# Each solver takes a cube and returns {stage_name: [moves]}
SOLVERS = {
    "CFOP BFS":   lambda cube: cube.solve(search="bfs"),
    "CFOP A*":    lambda cube: cube.solve(search="astar"),
    "Kociemba":   lambda cube: cube.solve_kociemba(),
}

def run_one(solver, cube):
    """Return (move_count, milliseconds, error, solution). Error is None on success."""
    start = time.perf_counter()
    try:
        solution = solver(cube)
    except (RuntimeError, ValueError) as error:
        return None, (time.perf_counter() - start) * 1000, str(error), {}
    elapsed_ms = (time.perf_counter() - start) * 1000
    move_count = sum(len(stage_moves) for stage_moves in solution.values())
    return move_count, elapsed_ms, None, solution

def time_shared_cfop_setup():
    """
    Time the one-time work both CFOP solvers (Bidirectional, A*) depend on.

    Returns (milliseconds, error). This is importing cfop and building the
    cached sticker permutations in cfop.geometry() measure runtime.
    """
    start = time.perf_counter()
    try:
        import cfop
        cfop.geometry()
    except (RuntimeError, ValueError, ImportError) as error:
        return (time.perf_counter() - start) * 1000, str(error)
    return (time.perf_counter() - start) * 1000, None

def warm_up():
    """
    Time each one-time setup cost, then each solver's first call.

    Returns {name: (milliseconds, error)}. The shared CFOP setup is timed
    first, so the CFOP solvers' own first-call numbers exclude it.
    """
    results = {"CFOP shared setup": time_shared_cfop_setup()}
    cube = RubiksCube()
    cube.scramble(10, rng=random.Random(0))
    for name, solver in SOLVERS.items():
        _, ms, error, _ = run_one(solver, cube)
        results[name] = (ms, error)
    return results

def benchmark(scramble_lengths=(5, 10, 20, 25), trials=20, seed=445, warmup=None):
    # Exclude one-time setup cost from the timed trials. Pass in the result of
    # warm_up() to report it otherwise warm up here and discard the numbers.
    if warmup is None:
        warm_up()

    rows = []
    for length in scramble_lengths:
        for trial in range(trials):
            cube = RubiksCube()
            rng = random.Random(f"{seed}-{length}-{trial}") # reproducible rng seed for each trial per scramble lengths allows same scramble for each model
            scramble = cube.scramble(length, rng=rng)
            for name, solver in SOLVERS.items():
                move_count, ms, error, solution = run_one(solver, cube) # same cube for all
                rows.append({
                    "solver": name,
                    "scramble_length": length,
                    "trial": trial,
                    "scramble": " ".join(scramble),
                    "moves": move_count,
                    "ms": round(ms, 3),
                    # All moves in order, e.g. "R U2 F' ..."
                    "solution": " ".join(m for stage in solution.values() for m in stage),
                    "error": error,
                })
    return rows

def summarize(rows, warmup=None):
    """Build the summary table (plus first-call costs, if given) as a string."""
    lines = [f"{'Solver':<10} {'Scr':>4} {'Solved':>7} "
             f"{'Moves avg':>10} {'med':>5} {'ms avg':>9} {'ms med':>9} {'ms max':>9}"]
    for length in sorted({r["scramble_length"] for r in rows}):
        for name in SOLVERS:
            total_trials = [r for r in rows
                     if r["solver"] == name and r["scramble_length"] == length]
            ok = [r for r in total_trials if r["error"] is None]
            if not ok:
                lines.append(f"{name:<10} {length:>4} {0:>3}/{len(total_trials):<3} (all failed)")
                continue
            counts = [r["moves"] for r in ok]
            times = [r["ms"] for r in ok]
            lines.append(f"{name:<10} {length:>4} {len(ok):>3}/{len(total_trials):<3} "
                         f"{statistics.mean(counts):>10.1f} {statistics.median(counts):>5.0f} "
                         f"{statistics.mean(times):>9.1f} {statistics.median(times):>9.1f} "
                         f"{max(times):>9.1f}")

    if warmup:
        lines.append("")
        lines.append("First-call cost (imports, lookup tables, caches; excluded from the table above)")
        lines.append(f"{'Item':<20} {'ms':>10}")
        for name, (ms, error) in warmup.items():
            note = f"  (failed: {error})" if error else ""
            lines.append(f"{name:<20} {ms:>10.1f}{note}")
        lines.append("Both CFOP solvers use a shared cache so we measure the cache set up separately. Each solver's own line excludes it.")
    return "\n".join(lines)

def save_csv(rows, path="benchmark_results.csv"):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

def save_summary(text, path="benchmark_summary.txt"):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text + "\n")

if __name__ == "__main__":
    warmup = warm_up()
    results = benchmark(warmup=warmup)
    summary = summarize(results, warmup)
    print(summary)
    save_csv(results)
    save_summary(summary)
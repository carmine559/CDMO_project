import sys
import os
import json
import argparse
import subprocess
import time
import tempfile
import psutil
from pathlib import Path

class TimeoutTournamentRunner:
    def __init__(self):
        self.solvers = {
            'decision_builtin_nosb': 'decisionVersion_builtIn_nosb.py',
            'decision_builtin_sb': 'decisionVersion_builtIn.py',
            'decision_pairwise_nosb': 'decisionVersion_pairwise_nosb.py',
            'decision_pairwise_sb': 'decisionVersion_pairwise.py',
            'optimization_builtin_nosb': 'optimizationVersion_builtIn_nosb.py',
            'optimization_builtin_sb': 'optimizationVersion_builtIn.py',
            'optimization_pairwise_nosb': 'optimizationVersion_pairwise_nosb.py',
            'optimization_pairwise_sb': 'optimizationVersion_pairwise.py'
        }
        self.current_dir = Path(__file__).parent
        self.sat_dir = self.current_dir / 'source/SAT'

    def get_solver_key(self, problem_type, encoding, symmetry_breaking):
        sb_suffix = "sb" if symmetry_breaking else "nosb"
        return f"{problem_type}_{encoding}_{sb_suffix}"

    def create_solver_wrapper(self, solver_file, n_teams, time_limit, debug):
        wrapper_content = f"""#!/usr/bin/env python3
import sys
import os
import json
import time
sys.path.insert(0, r"{self.sat_dir}")
N = {n_teams}
debug = {debug}
time_limit = {time_limit}
try:
    import importlib.util
    spec = importlib.util.spec_from_file_location("solver_module", r"{solver_file}")
    solver_module = importlib.util.module_from_spec(spec)
    solver_module.N = N
    solver_module.debug = debug
    solver_module.time_limit = time_limit
    solver_module.solve_time_global = 0
    solver_module.result = []
    solver_module.res_global = None
    solver_module.sat_global = None
    solver_module.obj_global = None
    start_time = time.time()
    spec.loader.exec_module(solver_module)
    execution_time = time.time() - start_time
    solve_time = getattr(solver_module, 'solve_time_global', execution_time)
    result_matrix = getattr(solver_module, 'result', [])
    res_global = getattr(solver_module, 'res_global', None)
    sat_global = getattr(solver_module, 'sat_global', None)
    obj_global = getattr(solver_module, 'obj_global', None)
    is_optimal = res_global == sat_global if res_global and sat_global else False
    results = {{
        "time": solve_time,
        "optimal": is_optimal,
        "obj": obj_global,
        "sol": result_matrix
    }}
    print(json.dumps(results))
except Exception as e:
    print(f"Error: {{str(e)}}", file=sys.stderr)
    results = {{
        "time": 0,
        "optimal": False,
        "obj": None,
        "sol": []
    }}
    print(json.dumps(results))
    sys.exit(1)
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write(wrapper_content)
            return f.name

    def kill_process_tree(self, pid):
        try:
            parent = psutil.Process(pid)
            for child in parent.children(recursive=True):
                try: child.kill()
                except psutil.NoSuchProcess: pass
            parent.kill()
        except psutil.NoSuchProcess:
            pass

    def run_solver_with_timeout(self, solver_name, n_teams, time_limit=300, debug=False):
        if solver_name not in self.solvers:
            raise ValueError(f"Unknown solver: {solver_name}")
        solver_file = self.sat_dir / self.solvers[solver_name]
        if not solver_file.exists():
            raise FileNotFoundError(f"Solver file not found: {solver_file}")
        wrapper_file = self.create_solver_wrapper(solver_file, n_teams, time_limit, debug)
        try:
            start_time = time.time()
            process = subprocess.Popen(
                [sys.executable, wrapper_file],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            try:
                stdout, _ = process.communicate(timeout=time_limit + 5)
                actual_time = min(int(time.time() - start_time), time_limit)
                if process.returncode == 0:
                    try:
                        result = json.loads(stdout.strip())
                        result["time"] = min(result.get("time", actual_time), time_limit)
                        return result
                    except json.JSONDecodeError:
                        return {"time": actual_time, "optimal": False, "obj": None, "sol": []}
                else:
                    return {"time": actual_time, "optimal": False, "obj": None, "sol": []}
            except subprocess.TimeoutExpired:
                self.kill_process_tree(process.pid)
                try: process.wait(timeout=2)
                except subprocess.TimeoutExpired: process.kill(); process.wait()
                return {"time": time_limit, "optimal": False, "obj": None, "sol": []}
        finally:
            try: os.unlink(wrapper_file)
            except: pass

    def run_single(self, n_teams, problem_type='decision', encoding='builtin',
                   symmetry_breaking=True, time_limit=300, debug=False):
        solver_key = self.get_solver_key(problem_type, encoding, symmetry_breaking)
        results = self.run_solver_with_timeout(solver_key, n_teams, time_limit, debug)
        output = {solver_key: results}
        os.makedirs('res/SAT', exist_ok=True)
        with open(f'res/SAT/{n_teams}.json', 'w') as f:
            json.dump(output, f, indent=2)
        return output

    def run_all_variants(self, n_teams, time_limit=300, debug=False):
        all_results = {}
        configs = [
            ('decision', 'builtin', False), ('decision', 'builtin', True),
            ('decision', 'pairwise', False), ('decision', 'pairwise', True),
            ('optimization', 'builtin', False), ('optimization', 'builtin', True),
            ('optimization', 'pairwise', False), ('optimization', 'pairwise', True)
        ]
        for problem_type, encoding, symmetry_breaking in configs:
            solver_key = self.get_solver_key(problem_type, encoding, symmetry_breaking)
            try:
                results = self.run_solver_with_timeout(solver_key, n_teams, time_limit, debug)
                all_results[solver_key] = results
            except Exception:
                all_results[solver_key] = {"time": 0, "optimal": False, "obj": None, "sol": []}
        os.makedirs('res/SAT', exist_ok=True)
        with open(f'res/SAT/{n_teams}.json', 'w') as f:
            json.dump(all_results, f, indent=2)
        return all_results

def main():
    parser = argparse.ArgumentParser(description='Tournament SAT Solver with Timeout Control')
    parser.add_argument('n_teams', type=int, nargs='?', default=6,
                        help='Number of teams')
    parser.add_argument('mode', choices=['single', 'all'],
                        help='Run mode: single solver or all variants')
    parser.add_argument('--problem', choices=['decision', 'optimization'],
                        default='decision', help='Problem type')
    parser.add_argument('--encoding', choices=['builtin', 'pairwise'],
                        default='builtin', help='Encoding type')
    parser.add_argument('--sb', dest='sb', action='store_true', default=True,
                        help='Enable symmetry breaking')
    parser.add_argument('--no-sb', dest='sb', action='store_false',
                        help='Disable symmetry breaking')

    args = parser.parse_args()
    runner = TimeoutTournamentRunner()

    try:
        if args.mode == 'single':
            runner.run_single(
                n_teams=args.n_teams,
                problem_type=args.problem,
                encoding=args.encoding,
                symmetry_breaking=args.sb
            )
        elif args.mode == 'all':
            runner.run_all_variants(n_teams=args.n_teams)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()

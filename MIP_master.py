import json
import time
import sys
import subprocess
import os

def run_mip_solver(script_path, n_teams, time_limit=300):
    try:
        cmd = ['python', script_path, str(n_teams)]
        start_time = time.time()
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=time_limit + 10)
        actual_time = int(time.time() - start_time)

        if result.returncode != 0:
            return False, actual_time, f"Script failed with return code {result.returncode}"

        lines = result.stdout.strip().split('\n')
        for i, line in enumerate(lines):
            if line.strip().startswith('{'):
                try:
                    json_data = json.loads('\n'.join(lines[i:]))
                    return True, actual_time, json_data
                except json.JSONDecodeError:
                    continue
        return False, actual_time, "Could not parse JSON output"

    except subprocess.TimeoutExpired:
        return False, time_limit, "Timeout"
    except FileNotFoundError:
        return False, 0, f"Script not found: {script_path}"
    except Exception as e:
        return False, 0, f"Unexpected error: {str(e)}"

def create_tournament_json(n_teams, solver_name, script_path, time_limit=300, existing_data=None):
    success, actual_time, result_data = run_mip_solver(script_path, n_teams, time_limit)
    tournament_data = existing_data.copy() if existing_data else {}

    if not success or not isinstance(result_data, dict):
        tournament_data[solver_name] = {
            "time": actual_time,
            "optimal": False,
            "obj": None,
            "sol": []
        }
        return tournament_data

    keys = list(result_data.keys())
    if keys and isinstance(result_data.get(keys[0]), dict):
        tournament_data[solver_name] = result_data[keys[0]]
    else:
        tournament_data[solver_name] = {
            "time": min(actual_time, time_limit),
            "optimal": result_data.get("optimal", True),
            "obj": result_data.get("obj"),
            "sol": result_data.get("sol", [])
        }
    return tournament_data

def main():
    if len(sys.argv) < 4:
        print("Usage: python MIP_master.py <n_teams> <solver_type> <symbreak>")
        sys.exit(1)

    n_teams = int(sys.argv[1])
    solver_type = sys.argv[2]
    symbreak = sys.argv[3].lower() == 'true'
    time_limit = 300

    scripts = {
        'highs_dec': f"source/MIP/STS_MIP_Highs_DecisionVersion{'_nosb' if not symbreak else ''}.py",
        'highs_opt': f"source/MIP/STS_MIP_Highs_OptimizationVersion{'_nosb' if not symbreak else ''}.py"
    }

    result = {}
    targets = ['highs_dec', 'highs_opt'] if solver_type == 'batch' else [f"highs_{solver_type}"]

    for solver_name in targets:
        script_path = scripts[solver_name]
        solver_key = solver_name if symbreak else solver_name + "_nosb"
        if os.path.exists(script_path):
            result = create_tournament_json(n_teams, solver_key, script_path, time_limit, result)
        else:
            result[solver_key] = {
                "time": 0,
                "optimal": False,
                "obj": None,
                "sol": []
            }

    if not result:
        print("{}")
        sys.exit(1)

    output_path = f'res/MIP/{n_teams}.json'
    old_data = {}
    if os.path.exists(output_path):
        try:
            with open(output_path, 'r') as f:
                old_data = json.load(f)
        except json.JSONDecodeError:
            print(f"⚠️ Warning: {output_path} contains invalid JSON.")

    old_data.update(result)
    os.makedirs('res/MIP', exist_ok=True)
    with open(output_path, 'w') as f:
        json.dump(old_data, f, indent=2)

if __name__ == "__main__":
    main()

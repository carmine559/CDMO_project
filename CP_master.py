import re
import json
import os
import subprocess
import sys
import time

def parse_minizinc_output(output_text):
    lines = output_text.strip().split('\n')
    optimal = False
    obj = None
    sol = []

    full_output = '\n'.join(lines)

    match_opt = re.search(r"'optimal'\s*=\s*(true|false)", full_output, re.IGNORECASE)
    if match_opt:
        optimal = match_opt.group(1).lower() == 'true'

    match_obj = re.search(r"'obj'\s*=\s*(\d+|None)", full_output)
    if match_obj:
        obj_str = match_obj.group(1)
        obj = int(obj_str) if obj_str != 'None' else None

    in_matrix = False
    for line in lines:
        line = line.strip()
        if "'optimal'" in line or "'obj'" in line or "'sol':" in line:
            continue
        if line.startswith('[') and not in_matrix:
            in_matrix = True
        if in_matrix:
            pairs = re.findall(r'\[\s*(\d+)\s*,\s*(\d+)\s*\]', line)
            if pairs:
                sol.append([[int(h), int(a)] for h, a in pairs])
            if line.endswith(']') and line.count(']') >= 2:
                break

    return optimal, obj, sol

def run_minizinc(model_file, n_teams, solver, time_limit=300):
    cmd = [
        'minizinc',
        '--solver', solver,
        '--time-limit', str(time_limit * 1000),
        '-D', f'N={n_teams}',
        model_file
    ]
    try:
        start = time.time()
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=time_limit + 10)
        elapsed = int(time.time() - start)
        return (result.stdout, min(time_limit, elapsed)) if result.returncode == 0 else (None, elapsed)
    except subprocess.TimeoutExpired:
        print("MiniZinc timeout")
        return None, time_limit * 1000
    except FileNotFoundError:
        print("MiniZinc not found in PATH")
        return None, 0
    except KeyboardInterrupt:
        print("Execution interrupted")
        return None, time_limit * 1000

def create_tournament_json(n_teams, solver, model_file=None, approach='dec',
                            symbreak=True, minizinc_output=None,
                            time_limit=300, existing_data=None):
    actual_time = time_limit * 1000

    if minizinc_output is None:
        if model_file is None:
            raise ValueError("Missing model file or output")
        minizinc_output, actual_time = run_minizinc(model_file, n_teams, solver, time_limit)
        if minizinc_output is None:
            return existing_data or {}

    optimal, obj, sol = parse_minizinc_output(minizinc_output)
    data = existing_data.copy() if existing_data else {}

    suffix = "" if symbreak else "_nosb"
    key = f"{solver}_{approach}{suffix}"
    data[key] = {
        "time": min(actual_time, time_limit * 1000),
        "optimal": optimal,
        "obj": obj,
        "sol": sol
    }
    return data

def main():
    if len(sys.argv) < 5:
        print("Usage: python script.py <n_teams> <opt_type> <solver> <symbreak>")
        sys.exit(1)

    n_teams = int(sys.argv[1])
    approach = sys.argv[2]
    solver = sys.argv[3]
    symbreak = sys.argv[4].lower() == 'true'
    time_limit = 300

    if approach == 'dec':
        model_file = "source/CP/decisionVersion.mzn" if symbreak else "source/CP/decisionVersion_nosb.mzn"
    elif approach == 'opt':
        model_file = "source/CP/optimizationVersion.mzn" if symbreak else "source/CP/optimizationVersion_nosb.mzn"
    else:
        print("Unknown type. Use 'opt' or 'dec'.")
        sys.exit(1)

    output_path = f'res/CP/{n_teams}.json'
    existing_data = {}
    if os.path.exists(output_path):
        try:
            with open(output_path, 'r') as f:
                existing_data = json.load(f)
        except json.JSONDecodeError:
            print(f"⚠️ File {output_path} not valid, it will be overwritten.")

    if solver == 'batch':
        result = existing_data
        for s in ['gecode', 'chuffed']:
            result = create_tournament_json(n_teams, s, model_file, approach, symbreak, time_limit=time_limit, existing_data=result)
    else:
        result = create_tournament_json(n_teams, solver, model_file, approach, symbreak, time_limit=time_limit, existing_data=existing_data)

    with open(output_path, 'w') as f:
        json.dump(result, f, indent=2)

if __name__ == "__main__":
    main()

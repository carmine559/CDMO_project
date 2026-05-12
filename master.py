import itertools
import subprocess
import argparse

min_n = 6

configs = {
    'CP': {
        'command': 'python CP_master.py',
        'args': {
            'version': ['dec', 'opt'],
            'mode': ['batch'],
            'symbreak': [True, False]
        }
    },
    'SAT': {
        'command': 'python SAT_master.py',
        'args': {
            'mode': ['all']
        }
    },
    'MIP': {
        'command': 'python MIP_master.py',
        'args': {
            'mode': ['batch'],
            'symbreak': [True, False]
        }
    }
}

def run_config(config, max_n):
    base_args = config['args']
    arg_keys = list(base_args.keys())
    arg_values = list(base_args.values())

    for n in range(min_n, max_n + 1, 2):  # only even numbers
        for combination in itertools.product(*arg_values):
            # costruisci gli argomenti con chiave-valore
            args_parts = [f"{v}" for _, v in zip(arg_keys, combination)]
            args_str = f"{n} " + ' '.join(args_parts)
            cmd = f"{config['command']} {args_str}"
            print(f"\tRunning: {cmd}")
            subprocess.run(cmd, shell=True)

def run_checkers():
    print("\n----> CP")
    subprocess.run(['python', 'tools/solution_checker.py', 'res/CP'], check=True)
    print("\n----> SAT")
    subprocess.run(['python', 'tools/solution_checker.py', 'res/SAT'], check=True)
    print("\n----> MIP")
    subprocess.run(['python', 'tools/solution_checker.py', 'res/MIP'], check=True)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true', help='Run solution checkers after main runs')
    parser.add_argument('--max_n', type=int, default=16, help='Maximum value of n (even numbers only)')
    args = parser.parse_args()
    max_n = args.max_n

    for name, config in configs.items():
        print(f"\n----> {name}")
        run_config(config, max_n)

    if args.check:
        print("\nRunning solution checkers...")
        run_checkers()

if __name__ == "__main__":
    main()

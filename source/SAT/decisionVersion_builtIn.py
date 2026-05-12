import time
from z3 import *
import sys
import json
import os

# Global variables that can be set by the master script
debug = False
#N = 8  # Default value
time_limit = 300  # Default time limit

# Global variables for master script compatibility
# These will be set by solve_tournament() and read by the master script
result = []
solve_time_global = 0
res_global = None
sat_global = None  # Z3's sat constant
obj_global = None  # Objective value, not used in decision version

def solve_tournament():
    """
    Main solver function that returns results in the format expected by master script
    """
    global result, solve_time_global, res_global, sat_global, N, obj_global
    
    W = N - 1
    P = N // 2
    
    timestart = time.time()

    # x[i][j][w][p] with indices 0-based
    x = [[[[Bool(f"x_{i}_{j}_{w}_{p}") for p in range(P)]
        for w in range(W)]
        for j in range(N)]
        for i in range(N)]

    # y[i][j][w] with indices 0-based
    y = [[[Bool(f"y_{i}_{j}_{w}") for w in range(W)]
        for j in range(N)]
        for i in range(N)]

    # z[i][w][p] with indices 0-based
    z = [[[Bool(f"z_{i}_{w}_{p}") for p in range(P)]
        for w in range(W)]
        for i in range(N)]

    # -----------------------------------------------------
    # FIRST CHANNELING CONSTRAINT: y[i][j][w] == OR over p of x[i][j][w][p]
    # -----------------------------------------------------
    first_channeling_c = [
        y[i][j][w] == Or([x[i][j][w][p] for p in range(P)])
        for i in range(N) for j in range(N) for w in range(W)
    ]

    # -----------------------------------------------------
    # SECOND CHANNELING CONSTRAINT: z[i][w][p] == OR over j of x[i][j][w][p] and x[j][i][w][p]
    # -----------------------------------------------------
    second_channeling_c = [
        z[i][w][p] == Or([Or(x[i][j][w][p], x[j][i][w][p]) for j in range(N)])
        for i in range(N) for w in range(W) for p in range(P)
    ]

    channeling_c = first_channeling_c + second_channeling_c

    # -----------------------------------------------------
    # ASSUMPTION ZERO: there is exactly one match per slot (in each period of each week)
    # -----------------------------------------------------
    slot_at_least_one = [
        Or([x[i][j][w][p] for i in range(N) for j in range(N)])
        for w in range(W) for p in range(P)
    ]

    slot_at_most_one = [
        AtMost(*[x[i][j][w][p] for i in range(N) for j in range(N)], 1)
        for w in range(W) for p in range(P)
    ]

    slot_c = slot_at_least_one + slot_at_most_one

    # -----------------------------------------------------
    # ASSUMPTION ONE: there are no self-matches (a team cannot play itself)
    # -----------------------------------------------------
    no_self_matches_c = [
        Not(x[i][i][w][p])
        for i in range(N) for w in range(W) for p in range(P)
    ]

    # -----------------------------------------------------
    # FIRST CONSTRAINT: each team plays with every other team only once
    # -----------------------------------------------------
    first_c_at_least_one = [
        Or([Or(y[i][j][w], y[j][i][w]) for w in range(W)])
        for i in range(N) for j in range(N) if i < j
    ]

    first_c_at_most_one = [
        AtMost(*[y[i][j][w] for w in range(W)] + [y[j][i][w] for w in range(W)], 1)
        for i in range(N) for j in range(N) if i < j
    ]

    first_c = first_c_at_least_one + first_c_at_most_one

    # -----------------------------------------------------
    # SECOND CONSTRAINT: every teams plays once a week
    # -----------------------------------------------------
    second_c_at_least_one = [
        Or([Or(y[i][j][w], y[j][i][w]) for j in range(N) if i != j])
        for i in range(N) for w in range(W)
    ]

    second_c_at_most_one = [
        AtMost(*[y[i][j][w] for j in range(N) if i != j] + 
               [y[j][i][w] for j in range(N) if i != j], 1)
        for i in range(N) for w in range(W)
    ]

    second_c = second_c_at_least_one + second_c_at_most_one

    # -----------------------------------------------------
    # THIRD CONSTRAINT: every team plays at most twice in the same period over the tournament
    # -----------------------------------------------------
    third_c = [
        AtMost(*[z[i][w][p] for w in range(W)], 2)
        for i in range(N) for p in range(P)
    ]

    # -----------------------------------------------------
    # SYMMETRY BREAKING CONSTRAINTS
    # -----------------------------------------------------
    symmetry_break = []

    # --- fixing the first match
    symmetry_break += [
        x[0][1][0][0]
    ]

    # --- match ordering 
    symmetry_break += [
        Not(y[i][j][w])
        for i in range(N) for j in range(N) if i > j
        for w in range(W)
    ]

    # ------------------------------------------------------
    # SOLVER SETUP
    # ------------------------------------------------------
    s = Solver()
    s.add(
        channeling_c + 
        slot_c + 
        no_self_matches_c + 
        first_c + 
        second_c + 
        third_c +
        symmetry_break
    )
    
    # Set timeout
    s.set("timeout", time_limit * 1000)  # Z3 timeout is in milliseconds
    
    res = s.check()
    timeend = time.time()
    solve_time_global = int(timeend - timestart)
    
    # Convert schedule to required format
    result_matrix = []
    obj_global = None
    res_global = res
    sat_global = sat  # Z3's sat constant
    
    if res == sat:
        m = s.model()
        stats = s.statistics()
        
        if debug:
            print("Statistics:")
            print(stats)
        
        # Build result matrix
        result_matrix = [[None for _ in range(W)] for _ in range(P)]
        
        for w in range(W):
            for i in range(N):
                for j in range(N):
                    for p in range(P):
                        if m.evaluate(x[i][j][w][p], model_completion=True):
                            result_matrix[p][w] = [i + 1, j + 1]
        
        result = result_matrix
        
        if debug:
            print("[")
            for row in result_matrix:
                print(" ", row, ",")
            print("]")
            
            print("\nMatrice y settimanale:")
            for w in range(W):
                print(f"Settimana {w+1}:")
                header = ["  "] + [f"{j+1:>2}" for j in range(N)]
                print(" ".join(header))
                for i in range(N):
                    row = [f"{i+1:>2}"]
                    for j in range(N):
                        if i != j:
                            val = m.evaluate(y[i][j][w], model_completion=True)
                            row.append(' 1' if val else ' 0')
                        else:
                            row.append(' -')
                    print(" ".join(row))
                print()
                
    elif res == unknown:
        if debug:
            print("TIMEOUT")
        obj_global = None
        result_matrix = []
        sat_global = unsat
        
    else:
        if debug:
            print("UNSAT")
        result = []
        obj_global = None
        result_matrix = []
        sat_global = sat

# This will be executed when the master script loads the module
if __name__ == "__main__":
    # For standalone execution
    while True:
        N = int(input("Insert N: "))
        if N % 2 == 1:
            print("N must be an even number. Please try again.")
            continue
        break
    solve_tournament()
else:
    # Call the solving function when the module is executed
    solve_tournament()
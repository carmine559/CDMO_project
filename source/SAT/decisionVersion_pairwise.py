#!/usr/bin/env python3
from z3 import *
import time

# Global variables that will be set by master script
#N = 6  # Default, will be overridden by master script
debug = False  # Default, will be overridden by master script
time_limit = 300  # Default, will be overridden by master script

# Global variables that master script expects to find after execution
solve_time_global = 0
result = []  # Tournament schedule matrix
res_global = None  # Solver result status
sat_global = None  # SAT status for optimality check
obj_global = None  # No objective value in decision version

def solve_tournament():
    """
    Main solving function - compatible with SAT_master.py
    """
    global solve_time_global, result, res_global, sat_global, obj_global
    
    # Use global N from master script
    W = N - 1
    P = N // 2
    
    timestart = time.time()
    
    try:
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
            z[i][w][p] == Or([Or(x[i][j][w][p], x[j][i][w][p])  for j in range(N)])
            for i in range(N) for w in range(W) for p in range(P)
        ]

        channeling_c = first_channeling_c + second_channeling_c

        # -----------------------------------------------------
        # ASSUMPTION ZERO:  there is exactly one match per slot (in each period of each week)
        # -----------------------------------------------------
        slot_at_least_one = [
            Or([x[i][j][w][p] for i in range(N) for j in range(N)])
            for w in range(W) for p in range(P)
        ]

        slot_at_most_one = [
            Not(And(m1, m2))
            for w in range(W) for p in range(P)
            for matches in [[x[i][j][w][p] for i in range(N) for j in range(N) if i != j]]
            for i1 in range(len(matches)) for i2 in range(i1 + 1, len(matches))
            for m1, m2 in [(matches[i1], matches[i2])]
        ]

        slot_c = slot_at_least_one + slot_at_most_one

        # -----------------------------------------------------
        # ASSUMPTION ONE:  there are no self-matches (a team cannot play itself)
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
            And([
                Not(And(a, b))
                for w1 in range(W) for w2 in range(W)
                if w1 < w2
                for a in [y[i][j][w1], y[j][i][w1]]
                for b in [y[i][j][w2], y[j][i][w2]]
            ])
            for i in range(N) for j in range(N) if i < j
        ]

        first_c = first_c_at_least_one + first_c_at_most_one

        # -----------------------------------------------------
        # SECOND CONSTRAINT: every teams plays once a week
        # -----------------------------------------------------
        second_c_at_least_one = [
            Or([Or(y[i][j][w], y[j][i][w]) for j in range(N)])
            for i in range(N) for w in range(W)
        ]

        second_c_at_most_one = [
            And([ # i plays home with two different teams in the same week
                Not(And(y[i][j1][w], y[i][j2][w]))
                for j1 in range(N) for j2 in range(N)
                if j1 < j2
            ] + [ # i plays away with two different teams in the same week
                Not(And(y[j1][i][w], y[j2][i][w]))
                for j1 in range(N) for j2 in range(N)
                if j1 < j2
            ] + [ # i plays once home and once away with two different teams in the same week
                Not(And(y[i][j1][w], y[j2][i][w]))
                for j1 in range(N) for j2 in range(N)
            ])
            for i in range(N) for w in range(W)
        ]

        second_c = second_c_at_least_one + second_c_at_most_one

        # -----------------------------------------------------
        # THIRD CONSTRAINT: every team plays at most twice in the same period over the tournament
        # -----------------------------------------------------
        third_c = [
            And([
                Not(And(z[i][w1][p], z[i][w2][p], z[i][w3][p]))
                for w1 in range(W) for w2 in range(W) for w3 in range(W)
                if w1 < w2 < w3
            ])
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
        
        # Set timeout if time_limit is specified
        if time_limit > 0:
            s.set("timeout", time_limit * 1000)  # Z3 timeout is in milliseconds
        
        s.add(
            channeling_c + 
            slot_c + 
            no_self_matches_c + 
            first_c + 
            second_c + 
            third_c +
            symmetry_break
        )
        
        res = s.check()
        timeend = time.time()
        solve_time_global = int(timeend - timestart)
        
        # Store solver results for master script
        if res == sat:
            res_global = sat
            sat_global = sat  # For decision version, optimal = feasible
            
            m = s.model()
            
            # Build result matrix
            result = [[None for _ in range(W)] for _ in range(P)]
            
            for w in range(W):
                for i in range(N):
                    for j in range(N):
                        for p in range(P):
                            if m.evaluate(x[i][j][w][p], model_completion=True):
                                result[p][w] = [i + 1, j + 1]
            
            if debug:
                print("SAT - Solution found!")
                print(f"Solve time: {solve_time_global:.3f} seconds")
                print("[")
                for row in result:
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
            res_global = unknown
            sat_global = sat
            result = []
            if debug:
                print("TIMEOUT ")
                
        else:  # unsat
            res_global = unsat
            sat_global = sat
            result = []
            if debug:
                print("UNSAT")
    except Exception as e:
        solve_time_global = time.time() - timestart
        result = []
        res_global = unknown
        sat_global = sat
        
        if debug:
            print(f"Error in solve_tournament: {e}")
            import traceback
            traceback.print_exc()

# When module is executed, call the solve function
# This is what the master script expects
solve_tournament()

# Legacy support - if run directly, also handle input
if __name__ == "__main__":
    # Only ask for input if N wasn't set by master script
    while True:
        try:
            N = int(input("Insert N: "))
            if N % 2 == 1:
                print("N must be an even number. Please try again.")
                continue
            break
        except:
            print("Please enter a valid number.")
            continue
        
        # Run again with user input
        solve_tournament()
        
        print(f"SAT in {solve_time_global:.3f} seconds")
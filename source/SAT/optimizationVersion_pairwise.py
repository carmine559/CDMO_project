from z3 import *
import time

# Global variables that will be set by the master script
#N = 6  # Default value, will be overridden 
debug = False  # Default value, will be overridden
time_limit = 300  # Default value, will be overridden

# Global variables that will be set by this script for the master script
solve_time_global = 0
result = []
res_global = None
sat_global = sat
obj_global = None 

def build_result_matrix(m, W, N, P, x):
    """
    Build the result matrix from the model m.
    """
    result_matrix = [[None for _ in range(W)] for _ in range(P)]
    
    for w in range(W):
        for i in range(N):
            for j in range(N):
                for p in range(P):
                    if m.evaluate(x[i][j][w][p], model_completion=True):
                        result_matrix[p][w] = [i + 1, j + 1]
    
    return result_matrix

def solve_tournament():
    """
    Main solving function that will be called by the master script
    """
    global solve_time_global, result, res_global, sat_global, N, obj_global
    
    # Validate N
    if N % 2 == 1:
        print(f"N must be an even number. Got N={N}")
        return
    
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
        z[i][w][p] == Or([Or(x[i][j][w][p], x[j][i][w][p])  for j in range(N) if j != i])  # FIXED: exclude self
        for i in range(N) for w in range(W) for p in range(P)
    ]

    channeling_c = first_channeling_c + second_channeling_c

    # -----------------------------------------------------
    # ASSUMPTION ZERO: there is exactly one match per slot (in each period of each week)
    # -----------------------------------------------------
    slot_at_least_one = [
        Or([x[i][j][w][p] for i in range(N) for j in range(N) if i != j])  # FIXED: exclude self-matches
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
    # SECOND CONSTRAINT: every team plays once a week
    # -----------------------------------------------------
    second_c_at_least_one = [
        Or([Or(y[i][j][w], y[j][i][w]) for j in range(N) if j != i])  # FIXED: exclude self
        for i in range(N) for w in range(W)
    ]

    second_c_at_most_one = [
        And([ # i plays home with two different teams in the same week
            Not(And(y[i][j1][w], y[i][j2][w]))
            for j1 in range(N) for j2 in range(N)
            if j1 < j2 and i != j1 and i != j2  # FIXED: explicit conditions
        ] + [ # i plays away with two different teams in the same week
            Not(And(y[j1][i][w], y[j2][i][w]))
            for j1 in range(N) for j2 in range(N)
            if j1 < j2 and i != j1 and i != j2  # FIXED: explicit conditions
        ] + [ # i plays once home and once away with two different teams in the same week
            Not(And(y[i][j1][w], y[j2][i][w]))
            for j1 in range(N) for j2 in range(N)
            if i != j1 and i != j2 and j1 != j2  # FIXED: explicit conditions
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
            if w1 < w2 < w3 # avoid repetitions: better than w1 != w2 != w3
        ])
        for i in range(N) for p in range(P)
    ]

    # -----------------------------------------------------
    # SYMMETRY BREAKING CONSTRAINTS
    # -----------------------------------------------------
    symmetry_break = []

    # --- avoid period permutations
    symmetry_break += [
        z[0][w][w//2]
        for w in range(W)
    ] 

    # ------------------------------------------------------
    # SOLVER SETUP
    # ------------------------------------------------------

    # original function was too heavy to minimize due to the presence of the Abs()
    o = Optimize()
    
    # Set timeout
    o.set("timeout", time_limit * 1000)  # Z3 timeout is in milliseconds

    val1 = P
    val2 = val1 - 1

    penalty = []

    for i in range(N):
        home_games = Sum([If(y[i][j][w], 1, 0) for w in range(W) for j in range(N) if j != i])
        
        # penalty_i is true if team i has not played home a balanced number of matches
        penalty_i = Bool(f"penalty_{i}")
        o.add(penalty_i == Not(Or(home_games == val1, home_games == val2)))
        
        penalty.append(If(penalty_i, 1, 0))

    f = Sum(penalty)
    o.minimize(f) 
    o.add(f <= N)  # upper bound
    o.add(f >= 0) # lower bound
    o.add(
        channeling_c + 
        slot_c + 
        no_self_matches_c + 
        first_c + 
        second_c +
        third_c +
        symmetry_break
    )
    

    res = o.check()
    res_global = res
    timeend = time.time()
    solve_time_global = int(timeend - timestart)
    
    if res == sat:
        m = o.model()
        val_f = m.evaluate(f, model_completion=True)
        val_f_num = val_f.as_long()
        opt = (val_f_num == 0)
        
        # Set the global variables
        sat_global = sat
        obj_global = val_f_num
        
        stats = o.statistics()
        if debug:
            print("Statistics:")
            print(stats)

        result = build_result_matrix(m, W, N, P, x)
        
        # print("[")
        # for row in result:
        #     print(" ", row, ",")
        # print("]")
        
        if debug == True:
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
        # We reached the timeout 
        solve_time_global = time_limit
        sat_global = unknown
        m = o.model()
        if m is not None:
            # If we have a model, we can still return some results
            val_f = m.evaluate(f, model_completion=True)
            val_f_num = val_f.as_long()
            obj_global = val_f_num
            result = build_result_matrix(m, W, N, P, x)
        else:
            # If no model, we return empty results
            obj_global = N
            result = []
        
    else:
        # Unsat case
        result = []
        sat_global = unsat
        res_global = unsat
        obj_global = None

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
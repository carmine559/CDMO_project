from z3 import *
import time

# Global variables that will be set by the master script
debug = False  # Default value, will be overridden
time_limit = 300  # Default value, will be overridden

def build_result_matrix(m, W, N, P, x):
    """
    Build the result matrix from the model m 
    Enhanced to handle partial/incomplete models
    """
    result_matrix = [[None for _ in range(W)] for _ in range(P)]
    
    if m is None:
        return result_matrix
    
    for w in range(W):
        for p in range(P):
            match_found = False
            for i in range(N):
                if match_found:
                    break
                for j in range(N):
                    if i != j:  # Skip self-matches
                        try:
                            val = m.evaluate(x[i][j][w][p], model_completion=True)
                            # More robust boolean checking
                            if is_true(val):  # Use Z3's is_true function
                                result_matrix[p][w] = [i + 1, j + 1]
                                match_found = True
                                break
                        except (Z3Exception, AttributeError) as e:
                            # Handle cases where evaluation fails
                            continue
    
    return result_matrix

def evaluate_objective_safely(m, penalty_vars, N):
    """
    Safely evaluate the objective by counting penalty violations
    """
    try:
        total_penalty = 0
        for i in range(N):
            try:
                val = m.evaluate(penalty_vars[i], model_completion=True)
                if is_true(val):
                    total_penalty += 1
            except:
                # If we can't evaluate, assume no penalty for this team
                pass
        return total_penalty
    except:
        return None

def solve_tournament():
    """
    Main solver function using iterative optimization approach
    """
    global solve_time_global, result, res_global, sat_global, N, obj_global
    
    # Global variables that will be set by solve_tournament() for the master script
    solve_time_global = 0
    result = []
    res_global = None
    sat_global = None
    obj_global = None 

    # Validate N
    if N % 2 == 1:
        print(f"N={N} must be an even number")
        solve_time_global = 0
        result = []
        res_global = unsat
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
        z[i][w][p] == Or([Or(x[i][j][w][p], x[j][i][w][p])  for j in range(N)])
        for i in range(N) for w in range(W) for p in range(P)
    ]

    channeling_c = first_channeling_c + second_channeling_c

    # -----------------------------------------------------
    # ASSUMPTION ZERO:  there is exactly one match per slot (in each period of each week)
    # -----------------------------------------------------
    slot_at_least_one = [
        Or([x[i][j][w][p] for i in range(N) for j in range(N)]) # if i != j])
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
        Or([Or(y[i][j][w], y[j][i][w]) for j in range(N)]) #if i != j])
        for i in range(N) for w in range(W)
    ]

    second_c_at_most_one = [
        And([ # i plays home with two different teams in the same week
            Not(And(y[i][j1][w], y[i][j2][w]))
            for j1 in range(N) for j2 in range(N)
            if j1 < j2 #and i != j1 and i != j2 -> granted by no_self_matches_c
        ] + [ # i plays away with two different teams in the same week
            Not(And(y[j1][i][w], y[j2][i][w]))
            for j1 in range(N) for j2 in range(N)
            if j1 < j2 # and i != j1 and i != j2 -> granted by no_self_matches_c
        ] + [ # i plays once home and once away with two different teams in the same week
            Not(And(y[i][j1][w], y[j2][i][w]))
            for j1 in range(N) for j2 in range(N)
            #if i != j1 and i != j2 and j1 != j2 -> granted by no_self_matches_c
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
            if w1 < w2 < w3 # avoid repetirions: better than w1 != w2 != w3
        ])
        for i in range(N) for p in range(P)
    ]

    # Collect all base constraints
    base_constraints = (
        channeling_c + 
        slot_c + 
        no_self_matches_c + 
        first_c + 
        second_c +
        third_c
    )

    # ------------------------------------------------------
    # OBJECTIVE FUNCTION SETUP
    # ------------------------------------------------------
    val1 = P
    val2 = val1 - 1

    penalty_vars = []
    for i in range(N):
        penalty_vars.append(Bool(f"penalty_{i}"))

    # Define penalty constraints
    penalty_constraints = []
    for i in range(N):
        home_games = Sum([If(y[i][j][w], 1, 0) for w in range(W) for j in range(N) if j != i])
        penalty_constraints.append(penalty_vars[i] == Not(Or(home_games == val1, home_games == val2)))

    # ------------------------------------------------------
    # ITERATIVE OPTIMIZATION APPROACH
    # ------------------------------------------------------
    
    # Step 1: Find initial feasible solution
    if debug:
        print("Step 1: Finding initial feasible solution...")
    
    s = Solver()
    s.set("timeout", time_limit * 1000 - 10000)  # Use at most 1/3 of time
    s.add(base_constraints)
    s.add(penalty_constraints)
    
    initial_result = s.check()
    
    if initial_result != sat:
        if debug:
            print("Step 1: No feasible solution found")
        result = []
        obj_global = None
        sat_global = unsat if initial_result == unsat else None
        res_global = initial_result
        solve_time_global = int(time.time() - timestart)
        return

    # Extract initial solution
    initial_model = s.model()
    best_result = build_result_matrix(initial_model, W, N, P, x)
    best_objective = evaluate_objective_safely(initial_model, penalty_vars, N)
    
    if debug:
        print(f"Step 1: Initial solution found with objective {best_objective}")
    
    # Step 2: Iterative improvement
    current_upper_bound = best_objective if best_objective is not None else N
    improvement_found = True
    iteration = 0
    
    while improvement_found and (time.time() - timestart) < (time_limit - 10):
        improvement_found = False
        iteration += 1
        
        if debug:
            print(f"Step 2.{iteration}: Trying to improve objective < {current_upper_bound}")
        
        # Create new solver for this iteration
        s_improve = Solver()
        remaining_time = time_limit - (time.time() - timestart)
        iteration_time_limit = min(remaining_time - 5, 30)  # At most 30 seconds per iteration
        
        if iteration_time_limit <= 0:
            break
            
        s_improve.set("timeout", int(iteration_time_limit * 1000))
        s_improve.add(base_constraints)
        s_improve.add(penalty_constraints)
        
        # Add constraint: objective must be strictly better than current best
        objective_sum = Sum([If(penalty_vars[i], 1, 0) for i in range(N)])
        s_improve.add(objective_sum < current_upper_bound)
        
        improve_result = s_improve.check()
        
        if improve_result == sat:
            # Found better solution!
            improve_model = s_improve.model()
            new_result = build_result_matrix(improve_model, W, N, P, x)
            new_objective = evaluate_objective_safely(improve_model, penalty_vars, N)
            
            if new_objective is not None and new_objective < best_objective:
                best_result = new_result
                best_objective = new_objective
                current_upper_bound = new_objective
                improvement_found = True
                
                if debug:
                    print(f"Step 2.{iteration}: Improved solution found with objective {best_objective}")
                
                # If we found optimal solution (objective = 0), stop
                if best_objective == 0:
                    if debug:
                        print("Step 2: Optimal solution found (objective = 0)")
                    break
            else:
                # Model found but objective didn't improve (shouldn't happen)
                if debug:
                    print(f"Step 2.{iteration}: Model found but objective didn't improve")
                break
        elif improve_result == unsat:
            # No better solution exists
            if debug:
                print(f"Step 2.{iteration}: No better solution exists")
            break
        else:
            # Timeout or unknown
            if debug:
                print(f"Step 2.{iteration}: Iteration timed out")
            break
    
    # Set final results
    result = best_result
    obj_global = best_objective
    sat_global = sat
    res_global = sat
    
    timeend = time.time()
    solve_time_global = int(timeend - timestart)
    
    if debug:
        print(f"Final results:")
        print(f"- Total solving time: {solve_time_global}s")
        print(f"- Iterations completed: {iteration}")
        print(f"- Final objective value: {obj_global}")
        print(f"- Result status: {res_global}")
        non_null_slots = sum(1 for p in range(P) for w in range(W) if result[p][w] is not None) if result else 0
        total_slots = P * W
        print(f"- Extracted matches: {non_null_slots}/{total_slots}")
        
        if result and obj_global is not None:
            print("Solution matrix:")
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
                            try:
                                val = initial_model.evaluate(y[i][j][w], model_completion=True)
                                row.append(' 1' if val else ' 0')
                            except:
                                row.append(' ?')
                        else:
                            row.append(' -')
                    print(" ".join(row))
                print()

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
    # For execution by master script
    solve_tournament()
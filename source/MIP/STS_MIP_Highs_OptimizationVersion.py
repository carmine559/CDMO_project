import numpy as np
from highspy import Highs, HighsModelStatus, HighsVarType, ObjSense
import time
import json
import sys

# Get number of teams from command line argument instead of input
if len(sys.argv) < 2:
    print("Usage: python script.py <n_teams>")
    sys.exit(1)

n = int(sys.argv[1])  # Get number of teams from command line

model = Highs()  # Create a HiGHS model for optimization
model.setOptionValue("time_limit", 300) # 5 minutes (300 seconds)

# ===============================
# PARAMETERS DEFINITION
# ===============================
# Ensure that n is even
if n % 2 != 0:
    n += 1  # If odd, make it even

weeks = n - 1         # A round-robin requires n-1 weeks
periods = n // 2      # Number of matches per week (periods)
teams = list(range(1, n+1))  # Teams indexed from 1 to n (human-readable)

# ===============================
# VARIABLES DEFINITION
# ===============================
# Primary decision variables: x[i][j][w][p] = 1 if team i plays at home vs team j in week w, period p
x_vars = {}
var_index = 0

costs, lower, upper, start, indices, values = [], [], [], [], [], []

# Loop over all pairs of teams and all weeks/periods to define variables
for i in teams:
    for j in teams:
        if i == j:
            continue  # Skip matchups where a team plays against itself
        for w in range(weeks):
            for p in range(periods):
                key = (i, j, w, p)  # Create a unique key for each decision variable
                x_vars[key] = var_index  # Store the variable index
                var_index += 1
                costs.append(0.0)  # Initially, no objective associated with the variable
                lower.append(0.0)  # Lower bound is 0 (binary variable)
                upper.append(1.0)  # Upper bound is 1 (binary variable)
                start.append(len(indices))  # Start index for the next constraint

# ===============================
# AUXILIARY VARIABLES: imbalance[t]
# ===============================
# Create auxiliary variables to track home-away imbalance for each team
imbalance_vars = {}
for t in teams:
    imbalance_vars[t] = var_index
    var_index += 1
    costs.append(1.0)  # Aim to minimize the imbalance for each team
    lower.append(0.0)  # Imbalance can never be negative
    upper.append(n-1)  # Maximum imbalance can be n (in case all matches are either home or away)
    start.append(len(indices))  # Start index for the next constraint

# ===============================
# CONVERT LISTS TO NUMPY ARRAYS
# ===============================
# Convert all the lists to numpy arrays for use with HiGHS
costs = np.array(costs, dtype=np.float64)
lower = np.array(lower, dtype=np.float64)
upper = np.array(upper, dtype=np.float64)
start = np.array(start, dtype=np.int32)
indices = np.array(indices, dtype=np.int32)
values = np.array(values, dtype=np.float64)

# ===============================
# ADD VARIABLES TO THE MODEL
# ===============================
# Add all the decision variables and auxiliary variables to the HiGHS model
model.addCols(var_index, costs, lower, upper, 0, start, indices, values)

# Set integrality: all variables of the problem are binary
for i in range(var_index):
    model.changeColIntegrality(i, HighsVarType.kInteger)

# ===============================
# CONSTRAINT 1: Every team plays with every other team only once
# ===============================
for i in teams:
    for j in teams:
        if i >= j:
            continue  # Avoid double-counting pairs like (i, j) and (j, i)
        cols, coeffs = [], []
        for w in range(weeks):
            for p in range(periods):
                if (i, j, w, p) in x_vars:
                    cols.append(x_vars[(i, j, w, p)])
                    coeffs.append(1.0)
                if (j, i, w, p) in x_vars:
                    cols.append(x_vars[(j, i, w, p)])
                    coeffs.append(1.0)
        # Ensure each pair plays exactly once during the tournament
        model.addRow(1.0, 1.0, len(cols), np.array(cols, dtype=np.int32), np.array(coeffs, dtype=np.float64))

# ===============================
# CONSTRAINT 2: Every team plays once a week
# ===============================
for t in teams:
    for w in range(weeks):
        cols, coeffs = [], []
        for opp in teams:
            if opp == t:
                continue
            for p in range(periods):
                # Add constraints for both home and away games
                if (t, opp, w, p) in x_vars:
                    cols.append(x_vars[(t, opp, w, p)])
                    coeffs.append(1.0)
                if (opp, t, w, p) in x_vars:
                    cols.append(x_vars[(opp, t, w, p)])
                    coeffs.append(1.0)
        # Each team plays exactly once per week (constraint)
        model.addRow(1.0, 1.0, len(cols), np.array(cols, dtype=np.int32), np.array(coeffs, dtype=np.float64))

# ===============================
# CONSTRAINT 3: Every team plays at most twice in the same period over the tournament
# ===============================
for t in teams:
    for p in range(periods):
        cols, coeffs = [], []
        for w in range(weeks):
            for opp in teams:
                if opp == t:
                    continue
                # Prevent a team from playing more than twice in a single period
                if (t, opp, w, p) in x_vars:
                    cols.append(x_vars[(t, opp, w, p)])
                    coeffs.append(1.0)
                if (opp, t, w, p) in x_vars:
                    cols.append(x_vars[(opp, t, w, p)])
                    coeffs.append(1.0)
        # Constraint: max 2 matches per period for each team
        model.addRow(0.0, 2.0, len(cols), np.array(cols, dtype=np.int32), np.array(coeffs, dtype=np.float64))

# ===============================
# CONSTRAINT 4: Only one match per slot
# ===============================
for w in range(weeks):
    for p in range(periods):
        cols, coeffs = [], []
        for i in teams:
            for j in teams:
                if i == j:
                    continue
                if (i, j, w, p) in x_vars:
                    cols.append(x_vars[(i, j, w, p)])
                    coeffs.append(1.0)
        # Ensure only one match per week-period slot
        model.addRow(0.0, 1.0, len(cols), np.array(cols, dtype=np.int32), np.array(coeffs, dtype=np.float64))

# ===============================
# SYMMETRY BREAKING: Force the first match (week 1, period 1) to be between team 1 (home) and team 2 (away)
# ===============================
# First week (w = 0), first period (p = 0)
first_team = 1  # First team (index 1)
second_team = 2  # Second team (index 2)

# Set the variables for this match
cols = []
coeffs = []

# Force that the first team (1) plays home against the second team (2) in the first week and first period
if (first_team, second_team, 0, 0) in x_vars:
    cols.append(x_vars[(first_team, second_team, 0, 0)])  # First team vs second team
    coeffs.append(1.0)

# Add the constraint: First match (1st week, 1st period) must be between team 1 and team 2
model.addRow(1.0, 1.0, len(cols), np.array(cols, dtype=np.int32), np.array(coeffs, dtype=np.float64))

# ===============================
# SYMMETRY BREAKING: Force i < j for each match (for the first half of the tournament)
# ===============================
half_weeks = weeks // 2

for w in range(half_weeks):
    for p in range(periods):
        for i in teams:
            for j in teams:
                if i >= j:
                    continue
                # Force i < j only in first half of tournament
                if (j, i, w, p) in x_vars:
                    cols = [x_vars[(j, i, w, p)]]
                    coeffs = [1.0]
                    model.addRow(0.0, 0.0, len(cols), np.array(cols, dtype=np.int32), np.array(coeffs, dtype=np.float64))

# ===============================
# CONSTRAINT: Define imbalance variables
# ===============================
# Constraints that define imbalance[t], which represent |home_games[t] - away_games[t]|

for t in teams:
    # Count home games for team t
    cols_home, coeffs_home = [], []
    for w in range(weeks):
        for p in range(periods):
            for opp in teams:
                if opp == t:
                    continue
                if (t, opp, w, p) in x_vars:
                    cols_home.append(x_vars[(t, opp, w, p)])
                    coeffs_home.append(1.0)
    
    # Count away games for team t
    cols_away, coeffs_away = [], []
    for w in range(weeks):
        for p in range(periods):
            for opp in teams:
                if opp == t:
                    continue
                if (opp, t, w, p) in x_vars:
                    cols_away.append(x_vars[(opp, t, w, p)])
                    coeffs_away.append(1.0)
    
    # Constraint: imbalance[t] >= home_games[t] - away_games[t]
    cols = cols_home + cols_away + [imbalance_vars[t]]
    coeffs = coeffs_home + [-1.0] * len(coeffs_away) + [-1.0]
    model.addRow(-float('inf'), 0.0, len(cols), np.array(cols, dtype=np.int32), np.array(coeffs, dtype=np.float64))
    
    # Constraint: imbalance[t] >= away_games[t] - home_games[t]
    cols = cols_away + cols_home + [imbalance_vars[t]]
    coeffs = coeffs_away + [-1.0] * len(coeffs_home) + [-1.0]
    model.addRow(-float('inf'), 0.0, len(cols), np.array(cols, dtype=np.int32), np.array(coeffs, dtype=np.float64))

# ===============================
# TIMER START: Record the time before solving the model
# ===============================
start_time = time.time()  # Start timer before solving the model

# ===============================
# OBJECTIVE FUNCTION: MINIMIZE THE TOTAL HOME-AWAY IMBALANCE
# ===============================
# Set objective coefficients using changeColCost
for t in teams:
    model.changeColCost(imbalance_vars[t], 1.0)

# Set optimization direction
model.changeObjectiveSense(ObjSense.kMinimize)

# ===============================
# SOLVE THE MODEL
# ===============================
model.run()

# ===============================
# TIMER END: Record the time after solving the model
# ===============================
end_time = time.time()  # End timer after solving the model

# Calculate the elapsed time
elapsed_time = end_time - start_time

# ===============================
# EXTRACT SOLUTION AND BUILD THE SCHEDULE
# ===============================
solution = model.getSolution()
x_vals = solution.col_value

# Get solver status
model_status = model.getModelStatus()
info = model.getInfo()

is_optimal = model_status == HighsModelStatus.kInfeasible or model_status==HighsModelStatus.kOptimal # Optimal result (feasible or proven infeasible)  # Only feasible if optimal with solution

# Get objective value
objective_value = 0
try:
    objective_value = model.getObjectiveValue()
except:
    objective_value = 0

# Build schedule
schedule = [[None for _ in range(weeks)] for _ in range(periods)]
solution_found = False

for (i, j, w, p), idx in x_vars.items():
    if round(x_vals[idx]) == 1:
        schedule[p][w] = [i, j]  # Store the match at the proper week and period
        solution_found = True

# Convert schedule to the format expected by master script
schedule_output = []
if solution_found:
    for p in range(periods):
        period_matches = []
        for w in range(weeks):
            game = schedule[p][w]
            if game:
                period_matches.append([game[0], game[1]])  # Store as [team1, team2] list
            else:
                period_matches.append(None)  # Use None for empty slots instead of "----"
        schedule_output.append(period_matches)
        
# ===============================
# OUTPUT JSON FOR MASTER SCRIPT
# ===============================
result = {
    "highs_opt": {
        "time": int(elapsed_time),
        "optimal": is_optimal,
        "obj": int(objective_value) if solution_found else 0,
        "sol": schedule_output
    }
}

# Print the JSON output that the master script expects
print(json.dumps(result, indent=2))

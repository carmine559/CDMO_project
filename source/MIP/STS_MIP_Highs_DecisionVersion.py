import numpy as np
from highspy import Highs, HighsVarType, HighsModelStatus
import time
import json
import sys

# Get number of teams from command line argument instead of input
if len(sys.argv) < 2:
    print("Usage: python script.py <n_teams>")
    sys.exit(1)

n = int(sys.argv[1])  # Get number of teams from command line

model = Highs()  # DECISION PROBLEM
model.setOptionValue("time_limit", 300) # 5 minutes (300 seconds)

# ===============================
# PARAMETERS DEFINITION
# ===============================
# Ensure that n is even
if n % 2 != 0:
    n += 1  # If odd, make it even

weeks = n - 1         # a round-robin requires n-1 rounds
periods = n // 2      # number of matches per round
teams = list(range(1, n+1))  # team indices [1, 2, ..., n]

# ===============================
# VARIABLES DEFINITION
# ===============================
# Create binary variable x[i][j][w][p] = 1 if team i plays at home vs team j in week w, period p
x_vars = {}
var_index = 0

costs, lower, upper, start, indices, values = [], [], [], [], [], []

for i in teams:
    for j in teams:
        if i == j:
            continue  # skip match of a team against itself
        for w in range(weeks):
            for p in range(periods):
                key = (i, j, w, p)
                x_vars[key] = var_index  # store column index
                var_index += 1
                costs.append(0.0)       # objective coefficient (0 for now)
                lower.append(0.0)       # variable lower bound
                upper.append(1.0)       # variable upper bound
                start.append(len(indices))  # pointer for constraint structure

# ===============================
# CONVERT LISTS TO NUMPY ARRAYS
# ===============================
# Convert collected lists into numpy arrays for use with Highs
num_cols = var_index
costs = np.array(costs, dtype=np.float64)
lower = np.array(lower, dtype=np.float64)
upper = np.array(upper, dtype=np.float64)
start = np.array(start, dtype=np.int32)
indices = np.array(indices, dtype=np.int32)
values = np.array(values, dtype=np.float64)

# ===============================
# ADD VARIABLES TO THE MODEL
# ===============================
# Add all variables to the model, and define them as binary
model.addCols(num_cols, costs, lower, upper, 0, start, indices, values)
for col in range(num_cols):
    model.changeColIntegrality(col, HighsVarType.kInteger)

# ===============================
# CONSTRAINT 1: Every team plays with every other team only once
# ===============================
for i in teams:
    for j in teams:
        if i >= j:
            continue  # avoid double-counting pairs
        cols, coeffs = [], []
        for w in range(weeks):
            for p in range(periods):
                if (i, j, w, p) in x_vars:
                    cols.append(x_vars[(i, j, w, p)])
                    coeffs.append(1.0)
                if (j, i, w, p) in x_vars:
                    cols.append(x_vars[(j, i, w, p)])
                    coeffs.append(1.0)
        model.addRow(1.0, 1.0, len(cols),
                     np.array(cols, dtype=np.int32),
                     np.array(coeffs, dtype=np.float64))
        
# ===============================
# CONSTRAINT 2: Every team plays once a week
# ===============================
for t in teams:
    for w in range(weeks):
        cols, coeffs = [], []
        # consider both home (t vs opp) and away (opp vs t)
        for opp in teams:
            if opp == t:
                continue
            for p in range(periods):
                if (t, opp, w, p) in x_vars:
                    cols.append(x_vars[(t, opp, w, p)])
                    coeffs.append(1.0)
                if (opp, t, w, p) in x_vars:
                    cols.append(x_vars[(opp, t, w, p)])
                    coeffs.append(1.0)
        # exactly one match per team per week
        model.addRow(1.0, 1.0, len(cols),
                     np.array(cols, dtype=np.int32),
                     np.array(coeffs, dtype=np.float64))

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
                if (t, opp, w, p) in x_vars:
                    cols.append(x_vars[(t, opp, w, p)])
                    coeffs.append(1.0)
                if (opp, t, w, p) in x_vars:
                    cols.append(x_vars[(opp, t, w, p)])
                    coeffs.append(1.0)
        # limit to 2 matches in the same period
        model.addRow(0.0, 2.0, len(cols),
                     np.array(cols, dtype=np.int32),
                     np.array(coeffs, dtype=np.float64))

# ===============================
# CONSTRAINT 4: Only one match happens in each slot (week-period)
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
        # upper bound of 1 ensures no overlap
        model.addRow(0.0, 1.0, len(cols),
                     np.array(cols, dtype=np.int32),
                     np.array(coeffs, dtype=np.float64))
        
# ===============================
# SYMMETRY BREAKING: Force the first match (week 1, period 1) to be between team 1 (home) and team 2 (away)
# ===============================
# First week (w = 0), first period (p = 0)
first_team = 1  # First team (index 1)
second_team = 2  # Second team (index 2)

# Set the variables for this match
cols = []
coeffs = []

# Force that the first team (1) plays at home against the second team (2) in the first week and first period
if (first_team, second_team, 0, 0) in x_vars:
    cols.append(x_vars[(first_team, second_team, 0, 0)])  # First team vs second team
    coeffs.append(1.0)

# Add the constraint: First match (1st week, 1st period) must be between team 1 and team 2
model.addRow(1.0, 1.0, len(cols), np.array(cols, dtype=np.int32), np.array(coeffs, dtype=np.float64))

# ===============================
# SYMMETRY BREAKING: Force i < j for each match
# ===============================
for w in range(weeks):
    for p in range(periods):
        for i in teams:
            for j in teams:
                if i >= j:
                    continue
                # Force i < j
                if (j, i, w, p) in x_vars:
                    cols = [x_vars[(j, i, w, p)]]
                    coeffs = [1.0]
                    model.addRow(0.0, 0.0, len(cols), np.array(cols, dtype=np.int32), np.array(coeffs, dtype=np.float64))

# ===============================
# TIMER START: Record the time before solving the model
# ===============================
start_time = time.time()  # Start timer before solving the model

# ===============================
# RUN THE SOLVER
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

# Determine if solution is optimal (including optimally infeasible)
is_optimal = model_status == HighsModelStatus.kInfeasible or model_status==HighsModelStatus.kOptimal # Optimal result (feasible or proven infeasible)  # Only feasible if optimal with solution

# Build schedule
schedule = [[None for _ in range(weeks)] for _ in range(periods)]
solution_found = False

for (i, j, w, p), idx in x_vars.items():
    if round(x_vals[idx]) == 1:
        schedule[p][w] = [i, j]  # store match at the proper week and period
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
    "highs_dec": {
        "time": int(elapsed_time),
        "optimal": is_optimal,
        "obj": None, 
        "sol": schedule_output
    }
}

# Print the JSON output that the master script expects
print(json.dumps(result, indent=2))

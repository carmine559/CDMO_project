# STS (Sport Tournament Scheduling) Solver - Docker Setup and Usage Guide

This repository contains three different approaches to solve the Sports Tournament Scheduling problem:
- **CP (Constraint Programming)** using MiniZinc
- **MIP (Mixed Integer Programming)** using HiGHS
- **SAT (Boolean Satisfiability)** using custom SAT solvers

## Docker Setup

### Building the Docker Image

```bash
docker build -t sts-solver .
docker run -it --rm sts-solver bash
```


## Usage Instructions

All commands are run using Docker containers for consistency and portability.

### 1. Constraint Programming (CP) Approach

The CP approach uses MiniZinc with various solvers.

#### Single Solver Run

```bash
# Decision version with Gecode
python CP_master.py 6 dec gecode True

# Optimization version with Gecode
python CP_master.py 6 opt gecode True

# With Chuffed solver
python CP_master.py 6 opt chuffed True

# Without symmetry breaking
python CP_master.py 6 opt chuffed False
```

#### Batch Run (Multiple Solvers)

```bash
# Run both Gecode and Chuffed solvers with symmetry breaking
python CP_master.py 6 opt batch True
```

#### Parameters:
- `n_teams`: Number of teams (must be 6, 8, 10, 12, ...)
- `optimization_type`: 
  - `opt` for optimization version
  - `dec` for decision version
- `solver`: `gecode`, `chuffed`, or `batch` for both of them
- `symbreak`: `True` or `False`

### 2. Mixed Integer Programming (MIP) Approach

The MIP approach uses HiGHS solver with different problem formulations.

#### Single Solver Run

```bash
# Decision version with symmetry breaking
python MIP_master.py 6 dec True

# Optimization version with symmetry breaking
python MIP_master.py 6 opt True

# Without symmetry breaking
python MIP_master.py 6 opt False
```

#### Batch Run

```bash
# Run both decision and optimization versions with symmetry breaking
python MIP_master.py 6 batch True
```

#### Parameters:
- `n_teams`: Number of teams
- `solver_type`: `dec`, `opt`, or `batch`
- `symbreak`: `True` or `False`

### 3. SAT Approach

The SAT approach offers multiple configurations with different encodings and symmetry breaking options.

#### Single Configuration

```bash
# Decision version with builtin encoding and symmetry breaking
python SAT_master.py 6 single --problem decision --encoding builtin --sb

# Optimization version with pairwise encoding, no symmetry breaking
python SAT_master.py 6 single --problem optimization --encoding pairwise --no-sb
```

#### All Variants

```bash
# Run all SAT solver variants
python SAT_master.py 6 all
```

#### Parameters:
- `mode`: `single` or `all`
- `n_teams`: Number of teams
- `--problem`: `decision` or `optimization`
- `--encoding`: `builtin` or `pairwise`
- `--sb` / `--no-sb`: Enable/disable symmetry breaking

## Comprehensive Testing

### Test Multiple Team Numbers

```bash
# Test different team sizes for each approach (--max_n 10 is suggested for fast testing while --max_n 16 for complete testing)
python master.py --max_n 16
```

### Test Multiple Team Numbers with Solution Verification

```bash
# Test different team sizes for each approach and run the solution_checker.py automatically
python master.py --max_n 16 --check
```

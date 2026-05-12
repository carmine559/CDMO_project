% PARAMETERS DEFINITION

int: N;
int: W = N - 1;
int: P = N div 2;

% DECISION VARIABLES (two 2D matrices of discrete variables)
array[1..W, 1..P] of var 1..N: home;
array[1..W, 1..P] of var 1..N: away;

% PROBLEM CONSTRAINTS

% --- 1) every team plays with every other team only once
constraint
  forall(i, j in 1..N where i < j)(   % (i < j to avoid duplicates)
    sum([bool2int((home[w,p] = i /\ away[w,p] = j) \/ 
                  (home[w,p] = j /\ away[w,p] = i))
         | w in 1..W, p in 1..P]) = 1
  );

% --- 2) every team plays once a week
constraint
  forall(w in 1..W, t in 1..N)(
    sum(p in 1..P)(
      bool2int(home[w,p] = t \/ away[w,p] = t)
    ) = 1
  );

% --- 3) every team plays at most twice in the same period over the tournament
constraint
  forall(p in 1..P, t in 1..N)(
    sum(w in 1..W)(
      bool2int(home[w,p] = t \/ away[w,p] = t)
    ) <= 2
  );

% SYMMETRY BREAKING CONSTRAINTS

% --- fixing the first match
constraint home[1,1] = 1 /\ away[1,1] = 2; 

% --- match ordering
constraint forall(w in 1..W, p in 1..P) (
  home[w,p] < away[w,p]
);


% OUTPUT
output [
  "\'optimal\' = true,\n",
  "\'obj\' = None,\n",
  "\'sol\':\n[\n" ++
  concat([
    "  [" ++
    concat([
      "\t [" ++ show(home[w,p]) ++ ", " ++ show(away[w,p]) ++ "]" ++
      (if w < W then ", " else "" endif)
      | w in 1..W
    ]) ++
    "]" ++ (if p < P then ",\n" else "\n" endif)
    | p in 1..P
  ]) ++
  "]\n"
];

solve satisfy;
% We tried to add some annotation, like Value choice, Exploration strategy  and Restart annotations, to help the solver but generally we didn't get any consistent gain in performance so we decided to drop them at least for the decision version


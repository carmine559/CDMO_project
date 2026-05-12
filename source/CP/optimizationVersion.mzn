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
  forall(i, j in 1..N where i < j) (   % (i < j to avoid duplicates)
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

% --- avoid period permutations
constraint 
forall(w in 1..W) (
    home[w,1+ w div 2] = 1 \/ away[w,1+ w div 2] = 1
  );
  
% --- avoid weeks permutations
constraint
  forall(w in 1..W-1)(
    lex_lesseq([home[w,p] | p in 1..P], [home[w+1,p] | p in 1..P])
  );

% --- partial match ordering
constraint 
  forall(w in 1..W, p in 1..P where w <= (W div 2)) (
      home[w,p] < away[w,p]
  ); 
  
% --- a team cannot play against itself
constraint
  forall(w in 1..W, p in 1..P)(
    home[w,p] != away[w,p]
  );


% OPTIMIZATION FUNCTION
var int: f = sum(t in 1..N)(abs(sum(w in 1..W, p in 1..P)(bool2int(home[w,p]=t)-bool2int(away[w,p]=t))));

% --- lower bound for the optimization function (f)
constraint min(f, N+1) >= N;
% Gecode solver was not terminating even when reaching the lower bound of the function to optimize 
% Luckily we were not the first ones to face this problem, so thanks to this question:
% https://stackoverflow.com/questions/78768353/minzinc-does-not-return-optimal-solution
% we went from "constraint f >= N;" to "constraint min(f, N+1) >= N;" and addressed the issue

solve ::restart_geometric(1.5, 150) minimize f;
% After several trials we were able to find a restart annotation which was improving the performance of our minimization problem especially with Chuffed, were we where trying to push to the best possible performance

% OUTPUT
output [
  "\'optimal\' = \(f=N),\n",
  "\'obj\' = \(f),\n",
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

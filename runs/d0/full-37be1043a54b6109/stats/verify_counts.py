"""Check which integer class totals agree with the displayed Job 171 metrics.
Inputs: the seed 17 validation matrix and the rounded figures from the HTML report.
The result does not infer clip-level predictions or off-diagonal cells of other seeds.
"""
import itertools
from fractions import Fraction as F
from statistics import mean

SEEDS = (17, 42, 2026)
LABELS = ('other', 'door_knock', 'doorbell', 'alarm', 'baby_cry')
MATRIX17 = [[497,22,10,7,6], [5,34,0,0,0], [5,0,22,4,0],
            [1,0,1,19,0], [3,0,0,0,51]]
SUPPORT = list(map(sum, MATRIX17))
N = sum(SUPPORT)
# Units of 0.01 percentage point, with displayed rounding.
PREC = [9725,6128,6837,6607,8567]
REC = [9127,8632,7419,9206,9506]
F1 = [9416,7148,7115,7687,9008]
ACC = [9068,9010,9083]
MACRO = [8023,8089,8113]

def matches(value, target):
    return abs(value*10000-target) <= F(1,2)

def solve():
    correct = []
    for value in ACC:
        possibilities = [n for n in range(N+1) if matches(F(n,N), value)]
        if len(possibilities) != 1:
            raise ValueError("Ambiguous accuracy")
        correct.append(possibilities[0])
    bounds = [N-c for c in correct]
    choices = []
    for i,n in enumerate(SUPPORT):
        a = MATRIX17[i][i]
        b = sum(row[i] for row in MATRIX17)
        options = []
        # Every mean recall exceeds 2/3, so all three TP counts must be positive.
        if REC[i]-1 <= F(20000,3):
            raise ValueError("Zero TP must be considered")
        for y,z in itertools.product(*(range(max(1,n-e),n+1) for e in bounds[1:])):
            if not matches(F(a+y+z,3*n),REC[i]):
                continue
            for p,q in itertools.product(range(y,y+bounds[1]+1),range(z,z+bounds[2]+1)):
                if not matches((F(a,b)+F(y,p)+F(z,q))/3,PREC[i]):
                    continue
                if matches((F(2*a,n+b)+F(2*y,n+p)+F(2*z,n+q))/3,F1[i]):
                    options.append(((a,y,z),(b,p,q)))
        choices.append(options)
    valid=[]
    for combo in itertools.product(*choices):
        if any(sum(tp[j] for tp,pred in combo)!=correct[j] or
               sum(pred[j] for tp,pred in combo)!=N for j in range(3)):
            continue
        if all(matches(mean(F(2*tp[j],n+pred[j]) for n,(tp,pred) in zip(SUPPORT,combo)), MACRO[j]) for j in range(3)):
            valid.append(combo)
    if len(valid)!=1:
        raise ValueError(f"Expected a unique solution. Found {len(valid)}.")
    return {s:[(tp[j],pred[j]-tp[j],n-tp[j]) for n,(tp,pred) in zip(SUPPORT,valid[0])] for j,s in enumerate(SEEDS)}

if __name__=='__main__':
    for seed, counts in solve().items():
        print(seed, 'TP, FP, FN',dict(zip(LABELS,counts)))

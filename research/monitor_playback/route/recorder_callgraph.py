import struct, re, sys, json, hashlib
from collections import defaultdict, deque
BASE=0x1FFFB000
def load(path, skip):
    b=open(path,'rb').read()[skip:]; return b
def analyze(b):
    n=len(b)//4; W=struct.unpack_from(f'<{n}I',b)
    A=lambda i: BASE+4*i
    starts=[i for i,w in enumerate(W) if (w&0xFFFF4000)==0xE92D4000]   # push {...,lr}
    import bisect
    def func_of(i):
        k=bisect.bisect_right(starts,i)-1; return A(starts[k]) if k>=0 else None
    calls=defaultdict(set); lits=defaultdict(set)
    lo,hi=BASE,BASE+len(b)
    for i,w in enumerate(W):
        if (w&0x0F000000)==0x0B000000 and (w>>28)!=0xF:
            off=w&0xFFFFFF; off=(off-(1<<24) if off&0x800000 else off)
            t=A(i)+8+4*off
            if lo<=t<hi: calls[func_of(i)].add(t)
        elif lo<=w<hi: lits[w].add(A(i))
    return W,starts,func_of,calls,lits
def strings(b,pat):
    return {m.group().decode():BASE+m.start() for m in re.finditer(pat,b)}
def users_of_string(b,lits,func_of,addr):
    out=set()
    for la in lits.get(addr,()):
        out.add(func_of((la-BASE)//4))
    return out
def reach(calls,roots,depth=12):
    seen={r:0 for r in roots}; q=deque(roots)
    while q:
        f=q.popleft()
        if seen[f]>=depth: continue
        for t in calls.get(f,()):
            if t not in seen: seen[t]=seen[f]+1; q.append(t)
    return seen

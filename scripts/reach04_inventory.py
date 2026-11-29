# Extracted unchanged from approved Stage 6 (commit 9d96a1709ae54e359b8d7e64ea3c64b6701b1372); scoring dependencies omitted.
from collections import Counter
from reach04_replay import Replay,normal
def require(ok,msg):
    if not ok: raise ValueError(msg)

def counts(tiles):
    return Counter(normal(t) for t in tiles)

def remaining(waits, known):
    return sum(4-known[t] for t in set(map(normal,waits)))

def sign(n):
    return "advantage" if n>0 else "equal" if n==0 else "disadvantage"

class Inventory(Replay):
    def __init__(self):
        super().__init__()
        self.rivers=Counter()
        self.dealt_drawn=Counter()

    def step(self,e):
        k=e["type"]
        if k=="discard":
            self.rivers[normal(e["tile"])]+=1
        elif k in ("chi","pon","daiminkan"):
            t=normal(e["tile"])
            require(self.rivers[t]>0,"missing called river tile")
            self.rivers[t]-=1
        super().step(e)
        if k=="haipai":
            self.dealt_drawn.update(counts(self.hands[e["actor"]]))
        elif k=="draw":
            self.dealt_drawn[normal(e["tile"])]+=1

    def snapshot(self):
        # A called discard is removed from rivers, and included in melds once.
        # All four type identities in an ankan are public; red identity is irrelevant.
        public=self.rivers+counts(self.omote)+counts(t for ms in self.melds.values() for _,b in ms for t in b)
        private={p:counts(h) for p,h in self.hands.items()}
        all_known=public.copy()
        for h in private.values():all_known.update(h)
        require(all_known==self.dealt_drawn+counts(self.omote),"physical inventory reconciliation")
        require(all(0<=n<=4 for n in all_known.values()),"physical tile limit")
        return public,private,all_known


"""Stage 2A: independent actual-win audit. Run on the pinned DB only."""
import argparse, csv, hashlib, json, os, sqlite3, traceback
from collections import Counter, defaultdict
from pathlib import Path
from importlib.metadata import version
from mahjong.hand_calculating.hand import HandCalculator
from mahjong.hand_calculating.fu import FuCalculator
from mahjong.hand_calculating.hand_config import HandConfig, OptionalRules
from mahjong.meld import Meld
from mahjong.utils import plus_dora
from reach04_replay import Replay, normal, tile, TYPES

NAMES = dict(tsumo="門前清自摸和", riichi="立直", ippatsu="一発", chankan="搶槓",
 rinshan="嶺上開花", haitei="海底摸月", houtei="河底撈魚", daburu_riichi="ダブル立直",
 pinfu="平和", tanyao="断么九", iipeiko="一盃口", haku="白", hatsu="發", chun="中",
 yakuhai_place="自風", yakuhai_round="場風", sanshoku="三色同順", ittsu="一気通貫",
 chantai="混全帯么九", honroto="混老頭", toitoi="対々和", sanankou="三暗刻",
 sankantsu="三槓子", sanshoku_douko="三色同刻", chiitoitsu="七対子", shosangen="小三元",
 honitsu="混一色", junchan="純全帯么九", ryanpeiko="二盃口", chinitsu="清一色",
 kokushi="国士無双", daburu_kokushi="国士無双", chuuren_poutou="九蓮宝燈",
 daburu_chuuren_poutou="九蓮宝燈", suuankou="四暗刻", suuankou_tanki="四暗刻",
 daisangen="大三元", shosuushi="小四喜", daisuushi="大四喜", ryuisou="緑一色",
 suukantsu="四槓子", tsuisou="字一色", chinroto="清老頭", tenhou="天和", chiihou="地和",
 aka_dora="赤ドラ", dora="ドラ")

# M.League official rule chapter 6: double-wind pair is 2 fu, not 4.
# https://m-league.jp/about/ ; deduplicate only the fu input, not wind-yaku evaluation.
_original_fu = FuCalculator.calculate_fu
def mleague_fu(self,hand,win_tile,win_group,config,valued_tiles=None,melds=None):
    return _original_fu(self,hand,win_tile,win_group,config,
                        list(dict.fromkeys(valued_tiles or [])),melds)
FuCalculator.calculate_fu = mleague_fu

def index(t):
    t=normal(tile(t))
    return "mpsz".index(t[1])*9+int(t[0])-1

def physical(h,m,win):
    used=set()
    def alloc(t):
        i=index(t)*4
        ids=[i] if t[0]=="0" else list(range(i,i+4))
        if t[0]!="0" and index(t) in (4,13,22): ids=ids[1:]
        for n in ids:
            if n not in used:
                used.add(n); return n
        raise ValueError("physical allocation failed: "+t)
    concealed=[alloc(t) for t in h]
    w=concealed[len(h)-1-h[::-1].index(win)]
    melds=[]
    for k,b in m:
        melds.append(Meld(meld_type=Meld.CHI if k=="chi" else Meld.PON if k=="pon" else Meld.KAN,
                          tiles=sorted(alloc(t) for t in b), opened=k!="ankan"))
    return concealed+[n for m in melds for n in m.tiles],w,melds

def evaluate(h,m,win,flags,player_wind,round_wind,omote,ura):
    tiles,w,melds=physical(h,m,win)
    f=dict(flags)
    first=f.pop("first_uninterrupted")
    f["is_tenhou"]=first and player_wind=="1z"
    f["is_chiihou"]=first and player_wind!="1z"
    config=HandConfig(**f,player_wind=index(player_wind),round_wind=index(round_wind),
       options=OptionalRules(has_open_tanyao=True,has_aka_dora=True,has_double_yakuman=False,
         kazoe_limit=HandConfig.KAZOE_SANBAIMAN,kiriage=True))
    om=[index(x)*4 for x in omote]
    ur=[index(x)*4 for x in ura] if f["is_riichi"] else []
    result=HandCalculator().estimate_hand_value(tiles,w,melds=melds,dora_indicators=om+ur,config=config)
    if result.error: raise ValueError("hand calculator: "+result.error)
    mapping={type(getattr(config.yaku,key)):val for key,val in NAMES.items()}
    yaku=Counter()
    opened=any(k!="ankan" for k,b in m)
    for y in result.yaku:
        name=mapping[type(y)]
        han=y.han_open if opened and y.han_open else y.han_closed
        if name=="ドラ":
            a=sum(plus_dora(n,om) for n in tiles)
            b=sum(plus_dora(n,ur) for n in tiles)
            if a+b!=han: raise ValueError("dora decomposition differs")
            if a: yaku["ドラ"]=a
            if b: yaku["裏ドラ"]=b
        else: yaku[name]+=han
    return dict(yaku=dict(yaku),fu=result.fu,han=result.han,yakuman=any(y.is_yakuman for y in result.yaku),
      points=result.cost["main"]+2*result.cost["additional"],fu_details=result.fu_details)

def score(han,fu,tsumo,dealer,yakuman_count=0):
    if yakuman_count: base=8000*yakuman_count
    elif han>=11: base=6000
    elif han>=8: base=4000
    elif han>=6: base=3000
    elif han>=5 or (han,fu) in ((4,30),(3,60)): base=2000
    elif han>0 and fu>0: base=min(2000,fu*2**(han+2))
    else: raise ValueError("nonpositive han/fu")
    def ceil(x):return (x+99)//100*100
    return (3*ceil(base*2) if dealer else ceil(base*2)+2*ceil(base)) if tsumo else ceil(base*(6 if dealer else 4))


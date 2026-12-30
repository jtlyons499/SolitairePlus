"""Read-only DMH multiplayer cover/hit diagnostic. Run from project root.
python tools/dmh_pvp_cover_audit.py
"""
import math,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from solitaireplus.games.dead_mans_hand.pvp import _shot_hits
from solitaireplus.games.dead_mans_hand.levels import LEVELS, wall_at, floor_height
def run():
    tested=0; outcomes=[]
    for index,level in enumerate(LEVELS):
        rows=level["map"]
        open_tiles=[(x+.5,y+.5) for y,row in enumerate(rows) for x,ch in enumerate(row) if ch=="."]
        if len(open_tiles)<2:continue
        for sx,sy in open_tiles[:25]:
            for tx,ty in open_tiles:
                dist=math.hypot(tx-sx,ty-sy)
                if not 1.5<dist<5:continue
                yaw=math.atan2(ty-sy,tx-sx)
                for shooter_z,target_z in ((0,0),(.8,0),(.8,.8),(0,.8)):
                    for pitch in (0.0,math.atan2(target_z-shooter_z,dist),math.atan2(target_z+.2-shooter_z-.5,dist)):
                        shot=dict(x=sx,y=sy,z=shooter_z,angle=yaw,pitch=pitch)
                        target=dict(x=tx,y=ty,z=target_z,pitch=0)
                        hit=_shot_hits(level,shot,target)
                        tested+=1
                        if hit and abs(pitch)>.7854:
                            outcomes.append((index,sx,sy,tx,ty,"unexpected steep-angle hit"))
                if tested>20000:break
            if tested>20000:break
        if tested>20000:break
    print(f"Tested {tested:,} shot configurations; unexpected outcomes: {len(outcomes)}")
    for item in outcomes[:20]:print(item)
if __name__=="__main__":run()

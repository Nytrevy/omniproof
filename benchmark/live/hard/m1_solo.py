"""suspect cases alone, one process at a time: median verdict of 3"""
import sys,json; r=sys.argv[1]; names=sys.argv[2:]; sys.argv=["x",sys.argv[1]]
import m1_judge as J
for n in names:
    v=[J.one(n)[1] for _ in range(3)]
    print(r.split("/w/")[-1],"|",n,"|",sum(x["vulnerable"] for x in v),"of 3",[(x.get("exp"),x.get("s"),x.get("why")) for x in v],flush=True)

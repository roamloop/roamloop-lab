"""Deterministic, local-only reproducibility checks. No package installation."""
from collections import Counter
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path
import random
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from waves import Wave, available, density, earliest, follow, read, refresh, replan, run, ship, solve, wait


def job(i,q,release,due,value,lead=1):
    return dict(id=i,q=q,release=release,due=due,value=value,lead=lead)


def plan(h,stock,orders,*events):
    return dict(horizon=h,stock=stock,orders=orders,events=list(events))


def event(t,delay,op,**fields):
    return dict(at=t,delay=delay,op=op,**fields)


def twins():
    initial=[job("X",{"A":1},0,1,5),job("Y",{"B":1},0,1,5)]
    groups={"unseen_arrival":[plan(2,{"A":1,"B":1},initial,
             event(1,0,"add",order=job("Z",{sku:1},1,2,7))) for sku in ("A","B")]}
    for price,label in ((8,"read_worth_slot"),(4,"ship_worth_slot")):
        current=[job("anchor",{"C":1},0,1,4),job("short",{"B":1},1,2,3),
                 job("L",{"A":1},2,3,price),job("R",{"A":1},2,3,price)]
        groups[label]=[plan(3,{"A":1,"B":1,"C":1},current,event(1,2,"cancel",id=i))
                       for i in ("L","R")]
    return groups


def examples():
    return {
      "skip_urgent":plan(3,{"A":1,"B":1},[job("U",{"A":1},0,1,4),
                   job("V",{"A":1},0,2,6),job("Z",{"B":1},0,3,3)]),
      "density_misses_slot":plan(2,{"A":3},[job("U",{"A":2},0,1,5),job("V",{"A":1},0,2,4)]),
      "save_bundle":plan(3,{"A":1,"B":1},[job("U",{"A":1},0,1,4),
                   job("V",{"B":1},0,2,4),job("Z",{"A":1,"B":1},2,3,9)]),
      "two_revisions":plan(5,{"A":1,"B":1},[job("X",{"A":1,"B":1},2,5,7,2),
                  job("Y",{"B":1},1,4,3),job("Z",{"A":1},3,5,4)],
                  event(1,2,"replace",order=job("X",{"A":2},2,5,6)),
                  event(2,0,"replace",order=job("X",{"A":1,"B":1},3,5,8)),
                  event(2,1,"supply",q={"A":1}),event(3,1,"cancel",id="Z")),
    }


def generated(seed):
    rng=random.Random(seed)
    def make(i,minimum=0):
        start=rng.randint(minimum,3)
        lead=rng.choice((1,1,2))
        q={k:1 for k in rng.sample(["A","B","C"],rng.choice((1,1,2)))}
        return job(i,q,start,rng.randint(start+lead,5),rng.randint(3,9),lead)
    stock={k:rng.randint(1,2) for k in ("A","B","C")}
    orders=[make(str(i)) for i in range(4)]
    update=rng.choice([event(1,1,"cancel",id="0"),event(1,2,"replace",order=make("0",1))])
    return plan(5,stock,orders,update,event(2,rng.choice([0,1]),"add",order=make("4",2)),
                event(3,1,"supply",q={rng.choice(["A","B","C"]):1}))


def action_summary(audit):
    return [x["action"].get("id",x["action"]["op"]) for x in audit["timeline"] if "action" in x]


def witness(p, audit):
    """An independent ledger replay from event records, including every intermediate slot."""
    stock=Counter(p["stock"])
    orders={o["id"]:dict(o,version=1) for o in p["orders"]}
    shipped={}
    delivered=set()
    earned=clock=0
    for row in audit["timeline"]:
        t=row["t"]
        assert t==clock
        event_name=row.get("event")
        if event_name=="supply":
            stock.update(row["data"]["q"])
        elif event_name in ("add","replace","cancel"):
            e=row["data"]
            i=e.get("id") or e["order"]["id"]
            if row["result"]=="already_closed":
                assert i not in orders
            elif event_name=="cancel":
                del orders[i]
            else:
                version=orders.get(i,{"version":0})["version"]+1
                orders[i]=dict(e["order"],version=version)
        elif event_name=="delivery":
            i=row["order"]["id"]
            start,o=shipped[i]
            assert o==row["order"] and t==start+o["lead"]<=o["due"] and i not in delivered
            delivered.add(i)
            earned+=o["value"]
        elif event_name=="expired":
            o=row["order"]
            assert orders.pop(o["id"])==o and t+o["lead"]>o["due"]
        else:
            a=row["action"]
            if row["result"]=="dispatched":
                o=orders.pop(a["id"])
                assert o["version"]==a["version"] and o["release"]<=t and t+o["lead"]<=o["due"]
                assert a["id"] not in shipped
                shipped[a["id"]]=(t,o)
                stock.subtract(o["q"])
            clock+=1
        assert all(n>=0 for n in stock.values())
    assert sorted(delivered)==audit["delivered"] and not orders and set(shipped)==delivered
    assert earned==audit["score"] and clock==p["horizon"] and dict(stock)==audit["stock"]


POLICIES=dict(earliest=earliest,density=density,replan=replan,refresh=refresh)


def independent_upper(p):
    """Solve the relaxed scheduling problem from raw data without invoking Wave."""
    skus=sorted(p["stock"])
    rows={o["id"]:o for o in p["orders"]}
    windows=[]
    replenishment=[]
    for t in range(p["horizon"]):
        additions=Counter()
        rows={i:o for i,o in rows.items() if o["due"]-o["lead"]>=t}
        for ev in p.get("events",[]):
            if ev["at"]!=t:continue
            if ev["op"]=="supply":additions.update(ev["q"])
            elif ev["op"]=="cancel":rows.pop(ev["id"],None)
            elif ev["op"]=="add" or ev["order"]["id"] in rows:
                rows[ev["order"]["id"]]=ev["order"]
        windows.append([o for o in rows.values() if o["release"]<=t])
        replenishment.append(tuple(additions[k] for k in skus))

    @lru_cache(None)
    def optimal(t,used,stock):
        if t==len(windows):return 0
        stock=tuple(x+y for x,y in zip(stock,replenishment[t]))
        best=optimal(t+1,used,stock)
        for o in windows[t]:
            if o["id"] in used:continue
            remain=tuple(v-o["q"].get(k,0) for k,v in zip(skus,stock))
            if min(remain)>=0:
                best=max(best,o["value"]+optimal(t+1,used | {o["id"]},remain))
        return best

    return optimal(0,frozenset(),tuple(p["stock"][k] for k in skus))


def forced_values(worlds):
    obs=worlds[0].state()
    assert all(w.state()==obs for w in worlds)
    values={}
    for act in [ship(o) for o in available(obs)]+[read(),wait()]:
        partitions={}
        for w in worlds:
            nxt=deepcopy(w)
            key=json.dumps(nxt.step(act),sort_keys=True)
            partitions.setdefault(key,[]).append(nxt)
        # Reward accumulated before this decision is subtracted for the local trade-off.
        values[act.get("id",act["op"])]=(sum(solve(g)[0] for g in partitions.values())
            -sum(w.audit()["score"] for w in worlds))/len(worlds)
    return values


def evaluate(p,verbose=False):
    audits={name:run(p,fn) for name,fn in POLICIES.items()}
    upper,tree=solve([Wave(p)],oracle=True)
    assert upper==independent_upper(p)
    first=tree[0]
    for audit in audits.values():
        witness(p,audit)
        assert audit["score"]<=upper
    return dict(scores={k:a["score"] for k,a in audits.items()},upper=upper,oracle_first=first,
                runs=audits if verbose else {k:{"reads":a["reads"],"expired":len(a["expired"])}
                                              for k,a in audits.items()})


def prior(label,pair):
    a,b=(Wave(p) for p in pair)
    assert a.state()==b.state()
    total,tree=solve([a,b])
    traces=[follow(p,tree) for p in pair]
    for p,audit in zip(pair,traces):
        witness(p,audit)
    scores=[x["score"] for x in traces]
    assert sum(scores)==total
    actions=[action_summary(x) for x in traces]
    assessments=[evaluate(p,True) for p in pair]
    mean_bound=sum(x["upper"] for x in assessments)/2
    means={name:sum(x["scores"][name] for x in assessments)/2 for name in POLICIES}
    assert max(means.values())<=total/2<=mean_bound
    if label=="unseen_arrival":
        assert [r["oracle_first"]["id"] for r in assessments]==["Y","X"]
        assert actions[0][0]==actions[1][0] and total==17 and mean_bound==12
    else:
        assert a.step(ship(available(a.state())[0]))==b.step(ship(available(b.state())[0]))
        action="read" if label=="read_worth_slot" else "short"
        assert actions[0][1]==actions[1][1]==action
    tradeoff=forced_values([a,b])
    reversed_total,reversed_tree=solve([Wave(p) for p in reversed(pair)])
    assert reversed_total==total and reversed_tree[0]==tree[0]
    if label=="unseen_arrival":assert tradeoff=={"X":8.5,"Y":8.5,"read":7,"wait":7}
    if label=="read_worth_slot":assert tradeoff=={"short":7,"read":8,"wait":4}
    if label=="ship_worth_slot":assert tradeoff=={"short":5,"read":4,"wait":2}
    return dict(public_means=means,prior_best_mean=total/2,upper_mean=mean_bound,forced_values=tradeoff,
                prior_actions=actions,prior_traces=traces,cases=assessments,plans=pair)


def unit_checks():
    p=examples()["two_revisions"]
    env=Wave(p)
    start=env.state()
    s=env.state()
    s["stock"]["A"]=900
    s["orders"][0]["q"]["B"]=900
    assert env.state()==start
    env.step(wait())
    env.step(wait())
    env.step(wait())
    x=next(o for o in env.state()["orders"] if o["id"]=="X")
    assert x["version"]==3 and x["value"]==8 and env.state()["stock"]["A"]==2
    assert env.reset(p)==start
    env.step(wait())
    env.step(wait())
    env.step(read())
    assert env.state()["stock"]["A"]==2
    stale=plan(4,{"A":1,"B":1},[job("T",{"A":1},1,4,4)],
               event(1,3,"replace",order=job("T",{"A":1,"B":1},1,4,6)))
    env.reset(stale)
    original=env.state()["orders"][0]
    assert env.step(ship(original))["feedback"]=="outside_window"
    assert env.step(ship(original))["feedback"]=="changed"
    state=env.step(read())
    assert state["stock"]=={"A":1,"B":1}
    assert env.step(ship(state["orders"][0]))["done"]
    assert env.audit()["score"]==6
    witness(stale,env.audit())
    limited=plan(3,{"A":1},[job("X",{"A":1},0,2,5,2),job("Y",{"A":1},0,2,4)],
                 event(1,0,"cancel",id="X"),event(2,0,"supply",q={"A":1}))
    env.reset(limited)
    x,y=env.state()["orders"]
    assert env.step(ship(x))["in_transit"]==["X"] and env.audit()["score"]==0
    assert env.step(ship(y))["feedback"]=="insufficient_visible_stock"
    env.step(wait())
    audit=env.audit()
    assert audit["score"]==5 and audit["expired_short"]==["Y"] and audit["short_attempts"]==1
    witness(limited,audit)
    try:env.step(wait())
    except ValueError:pass
    else:raise AssertionError("terminal write")
    assert env.audit()==audit
    return dict(stale_guard=stale,stockout=limited,trace=audit)


def verify():
    tests=unit_checks()
    controls={k:dict(plan=p,**evaluate(p,True)) for k,p in examples().items()}
    assert controls["skip_urgent"]["scores"]["earliest"]==7
    assert controls["density_misses_slot"]["scores"]["density"]==4
    assert controls["save_bundle"]["scores"]["replan"]==9
    groups={k:prior(k,pair) for k,pair in twins().items()}
    generated_cases=[dict(seed=i,plan=generated(i),**evaluate(generated(i))) for i in range(24)]
    totals={name:sum(row["scores"][name] for row in generated_cases) for name in POLICIES}
    bound=sum(row["upper"] for row in generated_cases)
    return dict(checks=tests,controls=controls,twins=groups,seeds=generated_cases,
                synthetic_totals=totals,clairvoyant_bound=bound)


if __name__=="__main__":
    if not __debug__:raise RuntimeError("Enable assertions")
    report=verify()
    (HERE/"result.json").write_text(json.dumps(report,sort_keys=True,indent=1)+"\n",encoding="utf8")
    print(report["synthetic_totals"],"upper",report["clairvoyant_bound"])
    for k,v in report["twins"].items():
        print(k,v["public_means"],"prior",v["prior_best_mean"],"upper",v["upper_mean"])


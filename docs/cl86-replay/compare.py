import json, sys
m=[json.loads(l) for l in open(sys.argv[1])]; b=[json.loads(l) for l in open(sys.argv[2])]
INF=float('inf')
def summ(o): return min((x['arrive'] for x in o), default=INF), min((x['fare'] or INF for x in o), default=INF), max((x['leave'] for x in o), default=0)
diff=[];later=[];dearer=[];lost=[];leavelater=[];leaveearlier=[];linechg=[]
for a,c in zip(m,b):
    assert a['case']==c['case']
    if a['opts']==c['opts']: continue
    diff.append(a['n'])
    if not a['opts'] or not c['opts']:
        if a['opts'] and not c['opts']: lost.append(a['n'])
        continue
    am,af,al=summ(a['opts']); bm,bf,bl=summ(c['opts'])
    if bm>am: later.append((a['n'],(bm-am)/60))
    if bf>af: dearer.append((a['n'],af,bf))
    # first option comparison
    fa,fb=a['opts'][0],c['opts'][0]
    if fb['arrive']==fa['arrive']:
        if fb['leave']>fa['leave']: leavelater.append((a['n'],(fb['leave']-fa['leave'])/60))
        elif fb['leave']<fa['leave']: leaveearlier.append((a['n'],(fb['leave']-fa['leave'])/60))
    print(a['n'], a['case'][:90]); 
    for o in a['opts']: print('   main ', o['leave'],o['arrive'],o['fare'],[l[1] for l in o['legs'] if l[0]=='ride'])
    for o in c['opts']: print('   cl86 ', o['leave'],o['arrive'],o['fare'],[l[1] for l in o['legs'] if l[0]=='ride'])
print('changed',len(diff),'later',later,'dearer',dearer,'lost',lost)
print('lead leaves later',len(leavelater),leavelater[:20]); print('lead leaves earlier',leaveearlier)


def dominated(opts):
    """Options no better than another on leave, arrive and fare (BUG-110's kind)."""
    key = lambda o: (o['arrive'], -o['leave'], o['fare'] if o['fare'] is not None else INF)
    return [o for o in opts if any(p is not o and all(x <= y for x, y in zip(key(p), key(o))) and key(p) != key(o)
                                   for p in opts)]


more = [a['n'] for a, c in zip(m, b) if a['opts'] and c['opts'] and len(c['opts']) > len(a['opts'])]
fewer = [a['n'] for a, c in zip(m, b) if a['opts'] and c['opts'] and len(c['opts']) < len(a['opts'])]
newdom = [a['n'] for a, c in zip(m, b) if a['opts'] and c['opts'] and len(dominated(c['opts'])) > len(dominated(a['opts']))]
print('more options', more, 'fewer', fewer, 'more dominated options', newdom)

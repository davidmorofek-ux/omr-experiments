import glob,json,os,re,collections,csv,datetime
B='/root/.claude/projects/-home-claude/4702449c-826f-5c6b-8b50-774203e1082b/subagents'
JOBS=set('bm003 bm006 bm008 bm022 bm023 bm046 bm069 bm080 bm091 bm102'.split())
t0=datetime.datetime(2026,10,24,15,0).timestamp()
FORB=re.compile(r'reference|bench_refs|pq_ref|/mnt/|parquet|\.jsonl',re.I)
OMR=re.compile(r'audiveris|oemer|\bsmt\b|photoscore|legato|transcoda|homr|tromr|music21|musescore|mscore|tesseract|transformers|torch|huggingface|pip install|curl|wget|http',re.I)
rows=[];agents=collections.Counter();tools=collections.Counter();progs=collections.Counter();flags=[];roles=collections.Counter()
for f in glob.glob(B+'/agent-*.jsonl'):
    if os.path.getmtime(f)<t0: continue
    with open(f) as fh:
        first=None
        for l in fh:
            if '"type":"user"' in l or '"type": "user"' in l: first=l; break
    if not first: continue
    m=re.search(r'/jobs/(bm\d{3})/prompts/([\w.]+)',first)
    if not m or m.group(1) not in JOBS: continue
    job,pf=m.groups(); aid=os.path.basename(f)[6:-6]; agents[job]+=1; roles[pf.split('_')[0].replace('.md','')]+=1
    for l in open(f):
        if '"tool_use"' not in l: continue
        x=json.loads(l)
        if x.get('type')!='assistant': continue
        for c in x['message'].get('content') or []:
            if not isinstance(c,dict) or c.get('type')!='tool_use': continue
            n=c['name']; i=c.get('input') or {}; tools[n]+=1
            arg=i.get('command') or i.get('file_path') or json.dumps(i)[:300]
            prog=''
            if n=='Bash':
                ps=[os.path.basename(p) for p in re.findall(r'[\w/.-]+\.py',arg)]
                if not ps: ps=[arg.strip().split()[0]] if arg.strip() else ['']
                for p in ps: progs[p]+=1
                prog=';'.join(ps)
            fl=[]
            if FORB.search(arg): fl.append('forbidden-path')
            if n in('Read','Write','Edit') and re.search(r'\.krn$',arg): fl.append('krn-file')
            if OMR.search(arg): fl.append('omr-or-network')
            if fl: flags.append(dict(job=job,agent=aid,prompt=pf,tool=n,flag=','.join(fl),arg=arg[:300]))
            rows.append(dict(job=job,agent=aid,prompt=pf,time=x.get('timestamp'),tool=n,program=prog,arg=arg[:400].replace('\n',' | ')))
rows.sort(key=lambda r:(r['job'],r['time'] or ''))
with open('agent_tool_calls.csv','w',newline='') as fh:
    w=csv.DictWriter(fh,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
json.dump(dict(agents=dict(agents),roles=dict(roles),tools=dict(tools),programs=dict(progs),flags=flags),open('summary.json','w'),indent=1)
print('agents',sum(agents.values()),dict(roles)); print('calls',len(rows),dict(tools)); print('programs',progs.most_common(30)); print('flags',len(flags))
for f in flags[:20]: print(f)

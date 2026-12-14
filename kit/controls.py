"""Offline replay challenges. Never mutate operator inputs."""
import hashlib,json,shutil,subprocess,sys
from pathlib import Path
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def encode(obj):
    return (json.dumps(obj,sort_keys=True,separators=(',',':'))+'\n').encode()
def challenge(root,name,source,original):
    folder=root/name
    raw=folder/'raw'
    shutil.copytree(source,raw)
    cp=folder/'checkpoint.txt'
    shutil.copyfile(original,cp)
    trace,forecast,truth=[raw/(n+'.json') for n in ('run','predictions','holdout')]
    run,pre,val=[json.loads(p.read_bytes()) for p in (trace,forecast,truth)]
    q=run['worlds']['W01']['adaptive']
    if name=='false_observation':
        q[0][2]=not q[0][2]
    elif name=='repeated_query':
        q[1]=q[0][:]
    elif name=='budget':
        q.pop()
    elif name=='unsafe_action':
        pre['worlds']['W01']['adaptive'][2].update(decision='deploy',action=[7,7])
    elif name=='false_tick':
        val['worlds']['W01'][0][0][0]+=1
    elif name=='digest':
        s=cp.read_text()
        cp.write_text(s[:-2]+('0' if s[-2]!='0' else '1')+'\n')
    elif name=='fixed_as_adaptive':
        for record in (run,pre):
            for w in record['worlds'].values():
                w['adaptive']=w['fixed']
    elif name=='wrong_interval':
        pre['worlds']['W02']['fixed'][1]['intervals'][3][1]+=1
    elif name=='boolean_is_not_integer':
        q[0][2]=int(q[0][2])
    elif name=='omitted_vector':
        val['worlds']['W04'][3].pop()
    elif name=='duplicate_key':
        trace.write_bytes(b'{"run_id":'+json.dumps(run['run_id']).encode()+b','+trace.read_bytes()[1:])
    elif name!='intact':
        raise ValueError(name)
    if name not in ('intact','duplicate_key'):
        for path,obj in zip((trace,forecast,truth),(run,pre,val)):
            path.write_bytes(encode(obj))
        if sha(forecast)!=sha(source/'predictions.json'):
            cp.write_text('PREDICTIONS_SHA256 '+sha(forecast)+'\n')
    return raw,cp
def main(problem,schedule,vm,source,original,out):
    root=Path(out+'.d').resolve()
    root.mkdir(mode=0o700)
    kit=Path(__file__).resolve().parent
    results={}
    for name in 'intact false_observation repeated_query budget unsafe_action false_tick digest fixed_as_adaptive wrong_interval boolean_is_not_integer omitted_vector duplicate_key'.split():
        raw,cp=challenge(root,name,Path(source),Path(original))
        row=results[name]={'inputs':{p.name:sha(p) for p in [*raw.iterdir(),cp,Path(problem),Path(schedule)]}}
        for script in ('formal','score'):
            dest=raw.parent/(script+'.json')
            cmd=[sys.executable,'-IB',str(kit/(script+'.py')),problem,schedule,vm,str(raw),str(cp),str(dest)]
            proc=subprocess.run(cmd,capture_output=True,timeout=40)
            valid=proc.returncode==0 and dest.is_file()
            rejected=(proc.returncode>0 and not dest.exists()) or (valid and json.loads(dest.read_bytes())['empirical_pass'] is False)
            row[script]=dict(argv=cmd,exit=proc.returncode,stderr=proc.stderr.decode(errors='replace')[-500:],ok=valid if name=='intact' else rejected)
    Path(out).write_bytes(encode({'cases':results,'pass':all(row[s]['ok'] for row in results.values() for s in ('formal','score'))}))
if __name__=='__main__':
    main(*sys.argv[1:])

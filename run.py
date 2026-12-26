from locust import FastHttpUser,task
from locust.env import Environment
import time,random,requests,gevent,sys,os,json,gzip,itertools
host='http://api:8000'
clock=time.monotonic
def run(db,mode,n,profile,size,rep,dur):
    name=f'{db}-{mode}-{n}-{profile}-{size}-{rep}-{dur}'
    if os.path.exists('out/'+name+'.json'):return
    print(time.time(),name,flush=True)
    requests.get(host+f'/setup?engine={db}&mode={mode}&size={size}',timeout=60).raise_for_status()
    def req(op,i):
        r=requests.get(host+f'/{mode}/{op}/{i}')
        r.raise_for_status()
        return r.json()[0]
    assert [req(o,99999) for o in (1,0,2,0,3)]==[1,1,1,2,1]
    seq=itertools.count()
    samples=[]
    inflight=set()
    start=float('inf')
    class User(FastHttpUser):
        def on_start(self):
            self.u=next(seq)
            self.phase=None
        @task
        def step(self):
            warm=clock()<start
            if warm!=self.phase:
                self.phase=warm
                self.r=random.Random(rep*10000+self.u)
                self.new=False
            x=self.r.randrange(100)
            w={'R':10,'M':50,'W':90}[profile]
            op=0 if x>=w else 2 if x<w//2 else 3 if self.new else 1
            base=4000 if warm else 0
            i=base+self.r.randrange(3000) if not op else base+3000+self.u if op==2 else 20000+self.u+base
            inflight.add(self.u)
            t=clock()
            r=self.client.get(f'/{mode}/{op}/{i}',name=str(op))
            end=clock()
            inflight.discard(self.u)
            try:
                v,wait=r.json()
                ok=v==(2*i if op==0 else 1)
            except Exception:ok=False;wait=-1
            if ok and op in (1,3):self.new=op==1
            if start<=end<start+dur:
                samples.append('%d,%d,%d,%d,%d\n'%((end-start)*1e6,op,(end-t)*1e6,wait,ok))
    env=Environment(user_classes=[User],host=host)
    runner=env.create_local_runner()
    runner.start(n,spawn_rate=n)
    gevent.sleep(3)
    assert runner.user_count==n
    stats=[]
    def record():
        cpu,ram,leased=requests.get(host+'/stat',timeout=30).json()
        stats.append([clock(),cpu,ram,time.process_time(),leased])
    record()
    start=clock()
    pending0=len(inflight)
    stamp=time.time()
    with gzip.open('out/'+name+'.csv.gz','wt',compresslevel=1) as f:
        f.write('end_us,op,lat_us,wait_us,ok\n')
        while clock()<start+dur:
            gevent.sleep(max(0,min(1,start+dur-clock())))
            record()
            f.write(''.join(samples))
            samples.clear()
    pending1=len(inflight)
    runner.quit()
    gevent.sleep(0.65)
    json.dump(dict(start=stamp,stats=stats,pending0=pending0,pending1=pending1),open('out/'+name+'.json','w'))
if __name__=='__main__':
    if len(sys.argv)>1:
        db,m,n,p,s,r,d=sys.argv[1:]
        run(db,m,int(n),p,int(s),int(r),int(d))

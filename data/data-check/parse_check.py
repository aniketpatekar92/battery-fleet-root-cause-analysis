import glob,os,sys
sys.path.insert(0,'/tmp/pylibs')
import numpy as np, scipy.io as sio
rows=[]
for f in sorted(glob.glob('all/*/data/Matlab/*.mat'),key=lambda p:int(os.path.basename(p)[2:-4])):
    m=sio.loadmat(f,squeeze_me=True,struct_as_record=False)['data']
    st=m.step
    cell=os.path.basename(f)[:-4]
    n=len(st); ns=0; tmin=1e9;tmax=-1e9; caps=[]; ncomment={}
    for s in st:
        v=np.atleast_1d(s.voltage); ns+=v.size
        c=str(s.comment); ncomment[c]=ncomment.get(c,0)+1
        t=np.atleast_1d(s.temperature)
        if t.size: tmin=min(tmin,np.nanmin(t)); tmax=max(tmax,np.nanmax(t))
        if c=='reference discharge':
            i=np.atleast_1d(s.current); tt=np.atleast_1d(s.relativeTime)
            if i.size>1: caps.append(abs(np.trapezoid(i,tt))/3600)
    d=os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(f))))
    print(f"{cell:5s} steps={n:6d} samples={ns:9d} T=[{tmin:.1f},{tmax:.1f}] refdis={len(caps):3d} cap0={caps[0] if caps else float('nan'):.2f} capN={caps[-1] if caps else float('nan'):.2f} part={d[:28]}",flush=True)
    if cell=='RW21':
        print(' comments:',ncomment); print(' fields:',st[0]._fieldnames); print(' proc:',m.procedure)

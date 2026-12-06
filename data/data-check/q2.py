import sys; sys.path.insert(0,'/tmp/pylibs')
import numpy as np, scipy.io as sio, glob
for cell,d in [('RW2','Battery_Uniform_Distribution_Variable_Charge_Room_Temp_DataSet_2Post'),('RW3','Battery_Uniform_Distribution_Discharge_Room_Temp_DataSet_2Post'),('RW18','RW_Skewed_High_Room_Temp_DataSet_2Post')]:
    st=sio.loadmat(f'all/{d}/data/Matlab/{cell}.mat',squeeze_me=True,struct_as_record=False)['data'].step
    bad=0;tot=0;badsteps=0
    for s in st:
        t=np.atleast_1d(s.temperature); tot+=t.size; b=(t<-100).sum(); bad+=b; badsteps+= b>0
    print(cell,'samples<-100C:',bad,'of',tot,'steps affected',badsteps,'of',len(st))
st=sio.loadmat('all/RW_Skewed_Low_40C_DataSet_2Post/data/Matlab/RW21.mat',squeeze_me=True,struct_as_record=False)['data'].step
for s in st:
    if s.comment in('reference discharge','discharge (random walk)','charge (after random walk discharge)','reference charge'):
        print(s.comment, 'mean current',np.mean(s.current).round(2),'Vstart',np.atleast_1d(s.voltage)[0],'Vend',np.atleast_1d(s.voltage)[-1],'dt',np.diff(np.atleast_1d(s.relativeTime))[:3], s.date)
        if s.comment=='reference discharge': break
# sample interval typical
print([ (str(s.comment), np.atleast_1d(s.relativeTime).size) for s in st[:12]])

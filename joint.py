from frontend import *
step=native.iterate8
step.argtypes=[ct.c_void_p]*3+[ct.c_int]*2

def turbo(c,scale=3.8,rounds=5,cycles=5,track=False,cq=True):
    prior=np.zeros(174)
    out=np.empty(174)
    phase_error=0
    for n in range(cycles):
        score=np.ascontiguousarray((c*np.exp(-1j*phase_error)).real*scale)
        if step(score.ctypes.data,prior.ctypes.data,out.ctypes.data,rounds,cq):
            return read_bits(out),n
        if track:
            # Mean transition correlation under factorized soft tone feedback.
            prob=np.zeros((79,8))
            prob[PILOT,np.tile(SYNC,3)]=1
            prob[np.ix_(DATA,GRAY)]=special.softmax(-prior.reshape(58,3)@labels,axis=1)
            z=np.sum(c.reshape(78,8,8)*prob[:-1,:,None]*prob[1:,None,:],axis=(1,2))
            phase_error=.45*np.clip(np.angle(ndimage.gaussian_filter1d(z,3)), -.8,.8)[:,None]
    return read_bits(out),cycles
labels=((np.arange(8)[:,None]>>np.arange(2,-1,-1))&1).T

def rescue(spec,t,f,cq):
    _,_,obs,y,center=extract(spec,t,f)
    noise=max(1e-7,np.sqrt(np.median(abs(obs)**2)/np.log(2)))
    for rank,(start,df,phi,peak) in enumerate(fit(y,t)):
        if peak/(noise*np.sqrt(21))<4.75 or rank>=2:break
        for freq in dict.fromkeys([round(df*15)/15,df]):
            z=y[(start+sample)%3000]*np.exp(-1j*(phi+TAU*freq*(sample-1264)/RATE))
            c=z[16:-16].reshape(78,32)@pair/noise
            for theta,track in [(0,False),(-.2,False),(.2,False),(0,True)]:
                got,n=turbo(c*np.exp(-1j*theta),rounds=15 if cq else 5,cycles=7,track=track,cq=cq)
                if got and (not cq or got[0].startswith('CQ ')):
                    return dict(msg=got[0],hz=float(center/15+freq),dt=float(start/RATE-.5),
                                mode='CQ' if cq else 'free',feedback=n,track=track,usable=True)

def extra(pcm,base,assist=True):
    spec=fft.rfft(pcm.astype(float))
    spec[75000:]=0
    peaks=candidates(fft.ifft(spec[:90000]).astype('complex64'),230)
    for r in base:
        if r['stage']!=0:continue
        t,h,o,*_=extract(spec,r['dt']+.5,r['hz'])
        decoded=attempt(o)
        if decoded and decoded[0]==r['msg']:cancel(spec,decoded[1],t,h)
    white=spec/np.maximum(ndimage.gaussian_filter1d(abs(spec)**2,15),1.)**.65
    added=[]
    for cq in ((False,True) if assist else (False,)):
        for t,f,score in peaks:
            if score<6:break
            if any(abs(f-r['hz'])<1.3 and abs(t-r['dt']-.5)<.08 for r in base+added):continue
            for k,x in enumerate([spec,white]):
                got=rescue(x,t,f,cq)
                if got:
                    if not any(got['msg']==r['msg'] for r in base+added):
                        added.append(dict(**got,white=k,score=score))
                    break
    return added

from frontend import *
step=native.iterate8
step.argtypes=[ct.c_void_p]*3+[ct.c_int]*2

def turbo(c,scale=3.8,rounds=5,cycles=5,track=False,cq=True):
    v,n=turbo_vector(c,scale,rounds,cycles,track,cq)
    return read_bits(v),n

def turbo_vector(c,scale,rounds,cycles,track,cq):
    prior=np.zeros(174)
    out=np.empty(174)
    phase_error=0
    for n in range(cycles):
        score=np.ascontiguousarray((c*np.exp(-1j*phase_error)).real*scale)
        if step(score.ctypes.data,prior.ctypes.data,out.ctypes.data,rounds,cq):
            return out,n
        if track:
            # Mean transition correlation under factorized soft tone feedback.
            prob=np.zeros((79,8))
            prob[PILOT,np.tile(SYNC,3)]=1
            prob[np.ix_(DATA,GRAY)]=special.softmax(-prior.reshape(58,3)@labels,axis=1)
            z=np.sum(c.reshape(78,8,8)*prob[:-1,:,None]*prob[1:,None,:],axis=(1,2))
            phase_error=.45*np.clip(np.angle(ndimage.gaussian_filter1d(z,3)), -.8,.8)[:,None]
    return out,cycles
labels=((np.arange(8)[:,None]>>np.arange(2,-1,-1))&1).T

_feedback=native.feedback8
_feedback.argtypes=[ptr,ptr,ptr,ct.c_int,ptr,ptr]
_feedback.restype=None
angles=np.exp(-1j*np.array([0,-.2,.2,0]))
kernel=np.exp(-np.arange(-12,13)**2/18.)
kernel/=kernel.sum()

def feedback_vectors(c,cq):
    c=np.ascontiguousarray(c,dtype=np.complex128)
    if c.ndim!=3 or c.shape[1:]!=(78,64) or len(c) not in (1,2):
        raise ValueError("expected one or two FT8 carriers")
    count=4*len(c)
    out=np.empty((count,174))
    cycles=np.empty(count,np.int32)
    if cq:
        # The deeper CQ pass amplifies rounding differences. Keep the
        # reference rotations, reduction order and phase filter here.
        for i in range(count):
            out[i],cycles[i]=turbo_vector(c[i//4]*angles[i%4],3.8,15,7,i%4==3,True)
    else:
        _feedback(c.ctypes.data,angles.ctypes.data,kernel.ctypes.data,count,
                  out.ctypes.data,cycles.ctypes.data)
    return out,cycles

retry=native.retry8
retry.argtypes=[ptr,ct.c_int,ptr]
retry.restype=None

def rescue(spec,t,f,cq):
    _,_,obs,y,center=extract(spec,t,f)
    noise=max(1e-7,np.sqrt(np.median(abs(obs)**2)/np.log(2)))
    for rank,(start,df,phi,peak) in enumerate(fit(y,t)):
        if peak/(noise*np.sqrt(21))<4.75 or rank>=2:break
        freqs=list(dict.fromkeys([round(df*15)/15,df]))
        c=correlations(y,[start]*len(freqs),freqs,phi)/noise
        out,cycles=feedback_vectors(c,cq)
        hits=np.empty(len(out),np.int32)
        retry(out.ctypes.data,len(out),hits.ctypes.data)
        for i in np.flatnonzero(hits):
            i=int(i)
            got=read_bits(out[i])
            if got and (not cq or got[0].startswith('CQ ')):
                return dict(msg=got[0],hz=float(center/15+freqs[i//4]),dt=float(start/RATE-.5),
                            mode='CQ' if cq else 'free',feedback=int(cycles[i]),track=i%4==3,usable=True)

def extra(pcm,base,assist=True,initial=None,executor=None):
    spec=fft.rfft(pcm.astype(float))
    spec[75000:]=0
    peaks=initial if initial is not None else candidates(fft.ifft(spec[:90000]).astype('complex64'),230)
    for r in base:
        if r['stage']!=0:continue
        t,h,o,*_=extract(spec,r['dt']+.5,r['hz'])
        decoded=attempt(o)
        if decoded and decoded[0]==r['msg']:cancel(spec,decoded[1],t,h)
    white=spec/np.maximum(ndimage.gaussian_filter1d(abs(spec)**2,15),1.)**.65
    added=[]
    for cq in ((False,True) if assist else (False,)):
        order = enumerate(peaks)
        if executor is not None:
            if cq: raise ValueError("parallel rescue requires unassisted mode")
            order = executor.select(2, peaks, base, spec, white)
        for _,(t,f,score) in order:
            if score<6:break
            if any(abs(f-r['hz'])<1.3 and abs(t-r['dt']-.5)<.08 for r in base+added):continue
            for k,x in enumerate([spec,white]):
                got=rescue(x,t,f,cq)
                if got:
                    if not any(got['msg']==r['msg'] for r in base+added):
                        added.append(dict(**got,white=k,score=score))
                    break
    return added

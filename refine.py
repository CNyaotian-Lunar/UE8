"""Optional same-slot rescue. Only PCM and receiver-generated peaks enter."""
import ctypes as ct
import numpy as np
import frontend as a
from solo import sync,vectors,methods

refine=a.native.refine8
refine.argtypes=[a.ptr,ct.c_int,a.ptr,a.ptr]

def extend(pcm,rows,peaks,*,coherent=False):
    spec=a.fft.rfft(pcm.astype(float))
    spec[75000:]=0
    extra=[]
    known={r['msg'].upper() for r in rows}
    seen=[]
    alternate=[]
    failed=[]
    ranked=list(sync(spec,True,alternate,80))
    for t,h,score in ranked+peaks[:48]:
        if any(abs(h-f)<1.6 and abs(t-s)<.07 for s,f in seen):
            continue
        if any(abs(h-r['hz'])<2 and abs(t-r['dt']-.5)<.1 for r in rows+extra):
            continue
        st,hz,obs,y,c=a.extract(spec,t,h)
        strength=np.count_nonzero(abs(obs[a.PILOT]).argmax(1)==np.tile(a.SYNC,3))
        if strength<8:
            continue
        seen.append((st,hz))
        pos=round(st*a.RATE)+np.array([0,-3,3,-6,6])
        at=pos[:,None]+a.sample
        raw=y[at%3000]*np.exp(-1j*a.TAU*(hz-c/15)*a.sample/a.RATE)
        raw[(at<0)|(at>=3000)]=0
        obs=a.fft.fft(raw.reshape(-1,79,32)*a.window,axis=2)[:,:,:8]
        v=np.ascontiguousarray(vectors(obs))
        msg=ct.create_string_buffer(96)
        bits=np.empty(174,np.int32)
        j=refine(v.ctypes.data,len(v),ct.addressof(msg),bits.ctypes.data)-1
        if j<0 and strength>=10:
            # Track carrier with all strong symbols, not only the sync blocks.
            v=carrier_vectors(obs)
            j=refine(v.ctypes.data,len(v),ct.addressof(msg),bits.ctypes.data)-1
            if j>=0:
                shift,method=divmod(j,4)
                label='carrier'+str(method)
        elif j>=0:
            shift,method=divmod(j,len(methods))
            label=methods[method]
        if j<0:
            failed.append((strength,st,hz))
            continue
        text=' '.join(msg.value.decode(errors='replace').split())
        if text.upper() in known:continue
        z=obs[shift]
        path=z[np.arange(79),a.tones(bits)]/np.maximum(1e-12,np.linalg.norm(z,axis=1))
        if abs(np.vdot(path[1:],path[:-1]))<.32*np.vdot(path,path).real:
            continue
        known.add(text.upper())
        extra.append(dict(msg=text,mode='refine-'+label,
                          hz=float(hz),dt=float(pos[shift]/a.RATE-.5)))
    reserve=[]
    weak=[]
    for rank,(t,h) in enumerate(alternate):
        if rank<40 and any(abs(h-f)<1.6 and abs(t-s)<.08 for s,f in seen):
            continue
        st,hz,z,_,_=a.extract(spec,t,h)
        count=int((abs(z[a.PILOT]).argmax(1)==np.tile(a.SYNC,3)).sum())
        if 6<=count<=7 and rank<40:
            v=abs(z[a.PILOT])**2
            frac=v[np.arange(21),np.tile(a.SYNC,3)]/np.maximum(v.sum(1),1e-15)
            weak.append((frac.reshape(3,7).sum(1).min(),st,hz,count))
        if rank>=40:
            if count>=10 and not any(abs(hz-r['hz'])<2 and abs(st-r['dt']-.5)<.1 for r in rows+extra):
                reserve.append((count,st,hz))
            continue
        if count>=6:
            failed.append((count,st,hz))
    tried=[]
    for strength,st,hz in sorted(failed,reverse=True):
        if len(tried)>=6:break
        if any(abs(hz-r['hz'])<3 and abs(st-r['dt']-.5)<.15 for r in rows+extra):
            continue
        if any(abs(hz-h)<3 and abs(st-t)<.12 for t,h in tried):
            continue
        tried.append((st,hz))
        hit=retry_peak(spec,st,hz)
        if hit and hit['msg'].upper() not in known:
            extra.append(hit)
            known.add(hit['msg'].upper())
    # Keep the first two high-hit failures, then allow late coherent
    # peaks and weak signals with energy in all three pilot blocks.
    queue=[(max(n for n,t,h in failed if t==st and h==hz),st,hz)
           for st,hz in tried[:2]]
    queue+=sorted(reserve,reverse=True)[:3]
    queue+=[(n,t,h) for q,t,h,n in sorted(weak,reverse=True)[:4] if q>=1.]
    used=[]
    for strength,st,hz in queue:
        if strength<6:continue
        if any(abs(hz-r['hz'])<2 and abs(st-r['dt']-.5)<.1 for r in rows+extra):continue
        if any(abs(hz-h)<1 and abs(st-t)<.06 for t,h in used):continue
        used.append((st,hz))
        hit=deep(pcm,st,hz,strength)
        if hit and hit['msg'].upper() not in known:
            known.add(hit['msg'].upper())
            extra.append(hit)
    extra.extend(cq_retry(pcm,spec,rows+extra))
    if coherent:
        from cq_coherent import retry
        known.update(r['msg'].upper() for r in extra)
        for t,h,_ in ranked[:12]:
            if any(abs(h-r['hz'])<2 and abs(t-.5-r['dt'])<.12 for r in rows+extra):
                continue
            hit=retry(pcm,t,h)
            if hit and hit['msg'].upper() not in known:
                known.add(hit['msg'].upper())
                extra.append(hit)
    return extra

def carrier_vectors(obs):
    unit=obs/np.maximum(np.linalg.norm(obs,axis=2,keepdims=True),1e-12)
    weights=abs(unit)**4
    trace=(weights*unit).sum(2)
    trace[:,a.PILOT]=unit[:,a.PILOT,np.tile(a.SYNC,3)]
    spectrum=a.fft.fft(trace,512,axis=1)
    k=abs(spectrum).argmax(1)
    angle=np.angle(spectrum[np.arange(len(k)),k])
    phase=angle[:,None]+a.TAU*k[:,None]*np.arange(79)/512
    aligned=unit*np.exp(-1j*phase[:,:,None])
    soft=[]
    for z in aligned:
        for width in [5,13,29,79]:
            track=a.ndimage.uniform_filter1d((abs(z)**4*z).sum(1),width)
            scores=(z*np.exp(-1j*np.angle(track))[:,None]).real
            soft.append(a.likelihood(scores[a.DATA]))
    return np.array(soft)


def erase_trials(soft):
    """Erase the least reliable contiguous interval at two time scales."""
    quality=np.abs(soft.reshape(-1,58,3)).mean(axis=2)
    prefix=np.pad(quality.cumsum(axis=1),((0,0),(1,0)))
    for width in (10,20):
        start=(prefix[:,width:]-prefix[:,:-width]).argmin(axis=1)
        mask=(np.arange(58)-start[:,None])
        yield soft*np.repeat((mask<0)|(mask>=width),3,axis=1)


def retry_peak(spec,st,hz):
    # Rebuild the narrow band at the fine estimate, independently of coarse FFT bins.
    center=round(hz*15)
    y=a.fft.ifft(spec[center+a.bins]*a.mask)*a.carrier
    origin=round(st*a.RATE)
    grid=round(hz*2)/2
    freq=np.array([hz,grid,grid-.5,grid+.5,hz,hz,grid,grid])
    pos=origin+np.array([0,0,0,0,-2,2,-2,2])
    at=pos[:,None]+a.sample
    raw=y[at%3000]*np.exp(-1j*a.TAU*(freq[:,None]-center/15)*a.sample/a.RATE)
    raw[(at<0)|(at>=3000)]=0
    obs=a.fft.fft(raw.reshape(-1,79,32)*a.window,axis=2)[:,:,:8]
    soft=vectors(obs)
    # Masking is confined to retries. The original waveform validates every result.
    base=np.array([0,1,3,5,9,10])
    subset=(np.arange(4)[:,None]*len(methods)+base).ravel()
    erased=np.vstack(list(erase_trials(soft[subset])))
    for label,v,source in [('grid',soft,np.arange(len(soft))),
                            ('erase',erased,np.tile(subset,2))]:
        for k in range(0,len(v),60):
            batch=np.ascontiguousarray(v[k:k+60],dtype=np.float64)
            msg=ct.create_string_buffer(96)
            bits=np.empty(174,np.int32)
            j=refine(batch.ctypes.data,len(batch),ct.addressof(msg),bits.ctypes.data)-1
            if j<0:continue
            i,method=divmod(source[k+j],len(methods))
            z=obs[i]
            path=z[np.arange(79),a.tones(bits)]/np.maximum(1e-12,np.linalg.norm(z,axis=1))
            if abs(np.vdot(path[1:],path[:-1]))<=.32*np.vdot(path,path).real:
                continue
            kind='center' if label=='grid' and i==0 else label
            return dict(msg=' '.join(msg.value.decode(errors='replace').split()),
                        mode='retry-'+kind+'-'+methods[method],
                        hz=float(freq[i]),dt=float(pos[i]/a.RATE-.5))

raw8=a.native.raw8
raw8.argtypes=[a.ptr,ct.c_int,ct.c_double,a.ptr]
raw8.restype=None
whiten8=a.native.whiten8
whiten8.argtypes=[a.ptr,ct.c_int,a.ptr]
whiten8.restype=None

def raw_bank(pcm,start,hz):
    x=np.ascontiguousarray(pcm,dtype=np.int16)
    if x.shape!=(180000,):
        raise ValueError("one PCM slot required")
    z=np.empty((17,79,8),np.complex128)
    raw8(x.ctypes.data,int(start),float(hz),z.ctypes.data)
    return z

def deep(pcm,st,hz,hits):
    origin=round(st*100)*120-960
    grid=round(hz*2)/2
    z=raw_bank(pcm,origin,grid)
    # Infer fractional timing and residual carrier from the Costas blocks.
    p=z[:,a.PILOT,np.tile(a.SYNC,3)].reshape(17,3,7)
    energy=np.sum(abs(p.sum(2))**2,axis=1)
    i=int(energy.argmax())
    frac=0.
    if 0<i<16:
        l,c,r=energy[i-1:i+2]
        frac=.5*(r-l)/max(1e-12,2*c-l-r)
    cross=np.sum(p[i,:,1:]*p[i,:,:-1].conj(),axis=1)
    corrections=np.angle(cross)/(a.TAU*.16)
    df=np.clip(np.median(corrections),-.5,.5)
    drift=np.clip((corrections[2]-corrections[0])/11.52,-.08,.08)
    refined=origin+round(120*frac)
    fine=raw_bank(pcm,refined,grid+df)
    times=(np.arange(79)-39)*.16
    fine*=np.exp(-1j*np.pi*drift*times**2)[None,:,None]
    banks=[('fine',fine,refined,grid+df),('raw',z,origin,grid)]
    if hits<8:banks=banks[:1]
    if hits>=10:
        for f in (grid-.5,grid+.5):
            banks.append(('raw',raw_bank(pcm,origin,f),origin,f))
    for name,obs,start,f in banks:
        white=np.empty_like(obs)
        whiten8(obs.ctypes.data,len(obs),white.ctypes.data)
        # local3, power and local9, both original and interference weighted.
        choices=[1,0,5]
        v=vectors(np.concatenate((obs,white))).reshape(34,11,174)
        for j in choices:
            batch=np.ascontiguousarray(v[:,j])
            msg=ct.create_string_buffer(96)
            bits=np.empty(174,np.int32)
            n=refine(batch.ctypes.data,len(batch),ct.addressof(msg),bits.ctypes.data)-1
            if n<0:continue
            text=' '.join(msg.value.decode(errors='replace').split())
            if '<...' in text:continue
            k=n%17
            x=obs[k]
            # Extra trials increase false alarms. Require a majority of
            # original data tones, excluding known pilots and all weights.
            tones=a.tones(bits)
            if np.count_nonzero(abs(x[a.DATA]).argmax(1)==tones[a.DATA])<=29:continue
            path=x[np.arange(79),tones]/np.maximum(1e-12,np.linalg.norm(x,axis=1))
            if abs(np.vdot(path[1:],path[:-1]))<=.32*np.vdot(path,path).real:continue
            tag=name+('-white' if n>=17 else '')
            return dict(msg=text,mode=tag+'-'+methods[j],hz=float(f),
                        dt=float((start+k*120)/12000-.5))

def cq_peaks(spec):
    # Ordinary CQ packs the fixed token 2. Symbols 9..15 end in tone 1.
    y=a.fft.ifft(spec[:90000]).astype('complex64')
    ref=a.phase([0]*6+[1],960).conj().astype('complex64')
    ref[:220]=0
    ref[-220:]=0
    starts=np.arange(-2400,10801,120)
    grid=np.lib.stride_tricks.sliding_window_view(y,len(ref))
    v=grid[starts+9*960]*ref
    power=abs(a.fft.fft(v,12000,axis=1)[:,300:6900])**2
    noise=a.ndimage.median_filter(power.mean(axis=0),size=101)
    score=power/np.maximum(noise,1.e-10)
    i,j=np.where((score>24)&(score==a.ndimage.maximum_filter(score,size=(7,7))))
    for k in np.argsort(score[i,j])[::-1][:12]:
        yield float(starts[i[k]]/6000),float(150+j[k]*.5)

def ordinary_cq(bits):
    # Standard type 1 or 2, first 28-bit field = 2, no portable suffix on CQ.
    return (not bits[:26].any() and bits[26]==1 and not bits[27:29].any()
            and bits[74]==0 and bits[75]!=bits[76])

def cq_retry(pcm,spec,rows):
    seen={r['msg'].upper() for r in rows}
    for t,h in cq_peaks(spec):
        if any(abs(h-r['hz'])<2 and abs(t-.5-r['dt'])<.18 for r in rows):
            continue
        for delta in (0,.5,-.5):
            origin=round(t*12000)-960
            z=raw_bank(pcm,origin,h+delta)
            v=np.ascontiguousarray(vectors(z).reshape(17,11,174)[:,[1,5]].reshape(-1,174))
            msg=ct.create_string_buffer(96)
            bits=np.empty(174,np.int32)
            j=refine(v.ctypes.data,len(v),ct.addressof(msg),bits.ctypes.data)-1
            if j<0:continue
            text=' '.join(msg.value.decode(errors='replace').split())
            if not ordinary_cq(bits) or not text.startswith('CQ ') or '<...' in text:continue
            x=z[j//2]
            tones=a.tones(bits)
            if np.count_nonzero(abs(x[a.DATA]).argmax(1)==tones[a.DATA])<=29:continue
            path=x[np.arange(79),tones]/np.maximum(1e-12,np.linalg.norm(x,axis=1))
            if abs(np.vdot(path[1:],path[:-1]))<=.32*np.vdot(path,path).real:continue
            if text.upper() not in seen:
                seen.add(text.upper())
                yield dict(msg=text,mode='cq-sync-'+methods[(1,5)[j%2]],hz=h+delta,
                           dt=(origin+j//2*120)/12000-.5)
            break

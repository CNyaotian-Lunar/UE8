"""UE8 offline FT8 audio front end. Accepts PCM only; no call or frequency hints."""
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ.setdefault("OMP_NUM_THREADS","3")
os.environ.setdefault("GOMP_SPINCOUNT","5000")
import ctypes as ct
from pathlib import Path
import numpy as np
from scipy import fft,ndimage,special
D=Path(__file__).resolve().parent
native=ct.CDLL(str(D/'build'/('ue8.dll' if os.name=='nt' else 'libue8.so')))
decoder=native.ft8frame
decoder.argtypes=[ct.c_void_p]*3
TAU=2*np.pi
SYNC=np.array([3,1,4,0,6,5,2])
GRAY=np.array([0,1,3,2,5,6,4,7])
DATA=np.r_[7:36,43:72]
PILOT=np.r_[0:7,36:43,72:79]
SPS=32
RATE=200
def phase(tones,n):
    # Integrated Gaussian-smoothed integer frequency steps. Drop whole cycles.
    u=np.arange(n)/n
    a=2*np.pi*np.sqrt(2/np.log(2))
    def edge(t):
        return .5*(np.exp(-(a*t)**2)/(a*np.sqrt(np.pi))-t*special.erfc(a*t))
    v=np.asarray(tones)[:,None]
    jumps=np.diff(v[:,0],prepend=v[0,0],append=v[-1,0])
    phi=v*u+jumps[:-1,None]*edge(u)+jumps[1:,None]*edge(1-u)
    return np.exp(1j*TAU*phi.ravel())
def tones(bits):
    y=np.empty(79,int)
    y[PILOT]=np.tile(SYNC,3)
    y[DATA]=GRAY[bits.reshape(58,3)@[4,2,1]]
    return y
def candidates(x,limit):
    # Analytic 6 kHz stream, 20 ms timing grid, 0.5 Hz base tone grid.
    ref=phase(SYNC,960).conj().astype('complex64')
    ref[:220]=0;ref[-220:]=0
    starts=np.arange(-2400,10801,120)
    pad=np.pad(x,(2400,2400))
    grid=np.lib.stride_tricks.sliding_window_view(pad,len(ref))
    power=0
    for offset in [0,36,72]:
        v=grid[starts+2400+offset*960]*ref
        power=power+abs(fft.fft(v,12000,axis=1)[:,300:7201])**2
    noise=ndimage.median_filter(np.mean(power,axis=0),size=101)
    ratio=power/np.maximum(noise,1.e-10)
    peak=ndimage.maximum_filter(ratio,size=(7,7))
    ii,jj=np.where((ratio==peak)&(ratio>4.2))
    order=np.argsort(ratio[ii,jj])[::-1][:limit]
    return [(starts[ii[k]]/6000,150+jj[k]*.5,float(ratio[ii[k],jj[k]])) for k in order]

ref=phase(SYNC,SPS).conj()
ref[:7]=0;ref[-7:]=0
idx=np.arange(224)[None,:]+np.array([0,36,72])[:,None]*SPS
trials=np.arange(-4,5)
freqgrid=np.arange(-6,7)/10
fine=np.exp(-1j*TAU*freqgrid[:,None]*np.arange(224)/RATE)
sample=np.arange(79*SPS)

bins=np.arange(-1100,1900)
mask=np.clip((80-abs(bins/15-22))/22,0,1)
# Window out the most uncertain samples on the two GFSK transitions.
window=np.ones(SPS);window[:3]=[.18,.6,.9];window[-2:]=[.9,.6]
carrier=np.exp(1j*TAU*bins[0]*np.arange(3000)/3000)
_mix=native.mix_stream
_mix.argtypes=[ct.c_void_p]*3+[ct.c_int,ct.c_double,ct.c_int,ct.c_void_p]
_mix.restype=None

def mixed(y,starts,freqs,phi,trim=0):
    y=np.ascontiguousarray(y,np.complex128)
    st=np.ascontiguousarray(starts,np.int32)
    hz=np.ascontiguousarray(freqs,np.float64)
    if y.size!=3000 or st.size!=hz.size or trim not in (0,16):
        raise ValueError("invalid mixer dimensions")
    z=np.empty((st.size,79*32-2*trim),np.complex128)
    _mix(y.ctypes.data,st.ctypes.data,hz.ctypes.data,st.size,phi,trim,z.ctypes.data)
    return z

def extract(spec,t,f):
    center=round(f*15)
    y=fft.ifft(spec[center+bins]*mask,axis=-1)
    y*=carrier
    coarse=round(t*RATE)
    seg=y[(coarse+idx[None,:,:]+trials[:,None,None])%3000]
    z=(seg*ref)@fine.T
    a,b=np.unravel_index(np.sum(abs(z)**2,axis=1).argmax(),(len(trials),len(freqgrid)))
    start=coarse+trials[a]
    df=freqgrid[b]
    # Align phases of the three known blocks, with a common residual frequency.
    p=z[a,:,b]*np.exp(-1j*TAU*df*np.arange(3)*5.76)
    err=np.angle(np.vdot(p[:-1],p[1:]))/(TAU*5.76)
    freq=df+err
    phase0=np.angle(np.sum(p*np.exp(-1j*TAU*err*np.arange(3)*5.76)))
    raw=mixed(y,[start],[freq],phase0)[0]
    obs=fft.fft(raw.reshape(79,SPS)*window,axis=1)[:,:8]
    return start/RATE,center/15+freq,obs,y,center

def likelihood(scores):
    v=scores[:,GRAY].reshape(58,2,2,2)
    ll=np.stack([np.max(np.take(v,0,axis=k).reshape(58,-1),axis=1)-
                 np.max(np.take(v,1,axis=k).reshape(58,-1),axis=1) for k in range(1,4)],axis=1)
    return np.ascontiguousarray(ll.ravel()*2.8/max(1e-9,ll.std()),dtype='float64')
def hypotheses(obs):
    z=obs[DATA]
    yield 'coherent',z.real
    yield 'energy',abs(z)
    # Unknown phase over each sliding three-symbol interval.
    a=obs[DATA-1];b=obs[DATA+1]
    blocks=abs(a[:,:,None,None]+z[:,None,:,None]+b[:,None,None,:])
    yield 'triple',np.max(blocks,axis=(1,3))
trials8=native.trials8
trials8.argtypes=[ct.c_void_p]*2
trials8.restype=None
def trial_vectors(obs):
    z=np.ascontiguousarray(obs,dtype=np.complex128)
    if z.shape!=(79,8):raise ValueError("expected 79 symbols with eight tones")
    ll=np.empty((3,174))
    trials8(z.ctypes.data,ll.ctypes.data)
    return ll*2.8/np.maximum(1e-9,ll.std(axis=1,keepdims=True))

def attempt(obs):
    bits=np.empty(174,np.int32)
    msg=ct.create_string_buffer(96)
    for mode,v in zip(('coherent','energy','triple'),trial_vectors(obs)):
        if decoder(v.ctypes.data,bits.ctypes.data,ct.addressof(msg)):
            return ' '.join(msg.value.decode(errors='replace').split()),tones(bits),mode
# Exact BT=2 matched filter on each half-symbol to half-symbol transition.
pair=np.array([phase([a,b],SPS)[16:48] for a in range(8) for b in range(8)]).conj().T
soft=native.soft8
soft.argtypes=[ct.c_void_p,ct.c_void_p]
soft.restype=None
ptr=ct.c_void_p
search=native.search8
search.argtypes=[ptr,ptr,ct.c_double,ct.c_int,ptr,ptr]
search.restype=None
rotations=np.exp(-1j*np.array([0,-.2,.2,-.4,.4]))
ticks=sample[16:-16]-1264

def correlations(y,starts,freqs,phi):
    # Batch the original 32-sample matched filters in one BLAS call.
    z=mixed(y,starts,freqs,phi,16)
    return np.ascontiguousarray((z.reshape(-1,32)@pair).reshape(-1,78,64),np.complex128)

def read_bits(v):
    bits=np.empty(174,np.int32)
    msg=ct.create_string_buffer(96)
    if decoder(v.ctypes.data,bits.ctypes.data,ct.addressof(msg)):
        return ' '.join(msg.value.decode(errors='replace').split()),tones(bits)

# Resolve the frequency aliases caused by 5.76 s sync-block spacing.
dfscan=np.arange(-35,36)/50
loc=(idx.ravel()-1264)/RATE
mix=np.exp(-1j*TAU*loc[:,None]*dfscan)
timing=np.arange(-4,5)
def fit(y,t):
    offsets=round(t*RATE)+timing
    m=(y[(offsets[:,None,None]+idx)%3000]*ref).reshape(len(offsets),-1)
    z=m@mix
    strength=abs(z)
    peaks=ndimage.maximum_filter(strength,size=(9,9))
    i,j=np.where(peaks==strength)
    for k in np.argsort(strength[i,j])[::-1][:3]:
        a,b=i[k],j[k]
        df=dfscan[b]
        if 0<b<len(dfscan)-1:
            l,c,r=strength[a,b-1:b+2]
            df+=.01*(r-l)/max(1e-8,2*c-l-r)
        phi=np.angle(z[a,b])
        yield offsets[a],df,phi,strength[a,b]
def coherent(y,t,center,obs,expand):
    noise=max(1e-7,np.sqrt(np.median(abs(obs)**2)/np.log(2)))
    for rank,(start,df,phi,peak) in enumerate(fit(y,t)):
        quality=peak/(noise*np.sqrt(21))
        if quality<3.55 or (rank and quality<4.25):break
        # Probe uncertainty in carrier slope and phase for well-supported peaks.
        deep=expand and quality>=4.25 and rank<2
        anchor=round(df*15)/15-df
        freqs=[df]
        starts=[start]
        if deep:
            freqs.extend([df+anchor,df-.01,df+.01,df-.02,df+.02,df,df])
            starts=[start]*6+[start-1,start+1]
        c=correlations(y,starts,freqs,phi)
        count=40 if deep else 1
        v=np.empty((count,174))
        hits=np.empty(count,np.int32)
        search(c.ctypes.data,rotations.ctypes.data,3.8/noise,count,v.ctypes.data,hits.ctypes.data)
        for i in np.flatnonzero(hits):
            result=read_bits(v[i])
            if result:
                k=i//5
                return (*result,'gfsk',float(starts[k]/RATE),float(center/15+freqs[k]))
def cancel(spec,tone,t,f):
    # Low-rate complex envelope, fit slow gain; subtract only the fitted waveform.
    center=round(f*15)
    local=fft.ifft(spec[center+bins]*mask)*np.exp(1j*TAU*bins[0]*np.arange(3000)/3000)
    track=phase(tone,SPS)*np.exp(1j*TAU*(f-center/15)*sample/RATE)
    times=round(t*RATE)+sample
    valid=(times>=0)&(times<3000)
    at=times[valid]
    refwave=track[valid]
    gain=ndimage.gaussian_filter1d(local[at]*refwave.conj(),22)
    estimate=np.zeros(3000,complex)
    estimate[at]=gain*refwave
    spec[center+bins]-=fft.fft(estimate)[bins]*mask
def receive(pcm,limit=230,passes=2,debug=None,initial=None,initial_limit=0,executor=None):
    if len(pcm)!=180000 or pcm.ndim!=1:raise ValueError('expected 15 s mono at 12 kHz')
    spec=fft.rfft(pcm.astype(float))
    spec[75000:]=0
    rows=[]
    for stage in range(passes):
        x=fft.ifft(spec[:90000]).astype('complex64')
        peaks=candidates(x,max(limit,initial_limit) if stage==0 else limit)
        if stage==0 and initial is not None:initial.extend(peaks)
        peaks=peaks[:limit]
        clean=[]
        order = enumerate(peaks)
        if executor is not None:
            order = executor.select(stage, peaks, rows, spec)
        for rank,(t,f,score) in order:
            if any(abs(f-r['hz'])<1.3 and abs(t-r['dt']-.5)<.08 for r in rows):continue
            start,hz,obs,y,center=extract(spec,t,f)
            got=attempt(obs)
            if not got:
                got=coherent(y,t,center,obs,stage==0 and score>=5)
                if got: start,hz=got[3:]
            if debug is not None:debug.append((stage,rank,float(t),float(f),score,bool(got)))
            if got:
                msg,tone,mode=got[:3]
                if not any(msg==r['msg'] for r in rows):
                    rows.append(dict(msg=msg,hz=float(hz),dt=float(start-.5),score=score,mode=mode,stage=stage))
                    clean.append((tone,start,hz))
        if not clean:break
        if stage+1<passes:
            for args in clean:cancel(spec,*args)
    return rows

"""Same-slot coherent retry for standard CQ. No callsign or grid hints."""
import ctypes as ct
import numpy as np
from refine import a, raw_bank, refine, ordinary_cq

_FIXED = np.r_[a.PILOT,7:16]
_TONES = np.r_[np.tile(a.SYNC,3),np.zeros(8,int),1]
_FREE = a.DATA[9:]
_DF = np.arange(-80,81)*.02
_ROT = np.exp(-1j*a.TAU*.16*_DF[:,None]*(_FIXED+.5))

def retry(pcm,t,h):
    origin=round(t*12000)-960
    z=raw_bank(pcm,origin,h)
    ref=z[:,_FIXED,_TONES]
    noise=np.median(abs(z)**2,axis=(1,2))/np.log(2)
    corr=ref @ _ROT.T
    score=abs(corr)**2/np.maximum(1e-15,30*noise[:,None])
    if score.max()<32:
        return
    # Keep separated frequency hypotheses to resolve inter-block aliases.
    idx=np.argwhere((score==a.ndimage.maximum_filter(score,size=(5,5))) & (score>=32))
    pairs=sorted(idx,key=lambda ij:-score[tuple(ij)])[:4]
    trials=[]
    info=[]
    for k,j in pairs:
        for m in range(max(k-1,0),min(17,k+2)):
            x=z[m]*np.exp(-1j*a.TAU*.16*_DF[j]*(np.arange(79)+.5))[:,None]
            phase=corr[m,j]
            y=(x*phase.conjugate()).real/max(1e-12,abs(phase)*np.sqrt(noise[m]/2))
            if y[7:16,_TONES[-9:]].sum()<10:
                continue
            v=a.likelihood(y[a.DATA])
            v[:29]=6
            v[26]=-6
            trials.append(v)
            info.append((y,m,j))
    if not trials:
        return
    v=np.ascontiguousarray(trials)
    msg=ct.create_string_buffer(96)
    bits=np.empty(174,np.int32)
    n=refine(v.ctypes.data,len(v),ct.addressof(msg),bits.ctypes.data)-1
    if n<0 or not ordinary_cq(bits):
        return
    text=' '.join(msg.value.decode(errors='replace').split())
    if not text.startswith('CQ ') or '<' in text:
        return
    y,m,j=info[n]
    tones=a.tones(bits)[_FREE]
    if (y[_FREE].argmax(1)==tones).sum()<25 or y[_FREE,tones].mean()<1.6:
        return
    return dict(msg=text,mode='cq-coherent',hz=float(h+_DF[j]),
                dt=float((origin+m*120)/12000-.5))

"""Additional FT8 observations from the same PCM slot. No previous-slot hints."""
import numpy as np
import ctypes as ct
import frontend as a
from joint import retry

local=a.native.local8
local.argtypes=[a.ptr,a.ptr,ct.c_int,a.ptr]
local.restype=None
rot=np.exp(-1j*np.arange(16)*np.pi/8)
methods=('power','local3','phase3','local5','phase5','local9','phase9',
         'local15','phase15','block2','block4')

def vectors(obs):
    if obs.ndim!=3 or obs.shape[1:]!=(79,8):
        raise ValueError("expected batches of 79 symbols and eight tones")
    scale=np.maximum(1e-10,np.median(abs(obs),axis=(1,2),keepdims=True))
    x=np.ascontiguousarray(obs/scale,dtype=np.complex128)
    v=np.empty((len(x)*len(methods),174))
    local(x.ctypes.data,rot.ctypes.data,len(x),v.ctypes.data)
    return v*2.8/np.maximum(1e-9,v.std(axis=1,keepdims=True))

def sync(spec,wide=False,alternate=None,limit=40):
    x=a.fft.ifft(spec[:90000]).astype(np.complex64)
    left=6600 if wide else 2400
    pad=np.pad(x,(left,2400))
    grid=np.lib.stride_tricks.sliding_window_view(pad,960)
    starts=np.arange(-left,13201 if wide else 10801,120)
    # One STFT row per timing offset, reuse overlapping pilot windows.
    windows=grid[::120][:len(starts)+78*8]
    z=a.fft.fft(windows,3840,axis=1)[:,:2360]
    p=abs(z)**2
    if alternate is not None:
        # Remove the base tone phase advance between successive symbols.
        turn=np.array([1,-1j,-1,1j],np.complex64)[np.arange(2208)%4]
        coherent=block=0
    s=0
    for i,tone in zip(a.PILOT,np.tile(a.SYNC,3)):
        y=p[8*i:8*i+len(starts),96:]
        d=sum(y[:,k*4:k*4+2208] for k in range(8))
        s+=y[:,tone*4:tone*4+2208]/np.maximum(d,1.e-15)
        if alternate is not None:
            pilot=z[8*i:8*i+len(starts),96+4*tone:96+4*tone+2208]
            block=block*turn.conj()+pilot/np.sqrt(np.maximum(d,1.e-15))
            if i%36==6:
                coherent+=abs(block)**2
                block=0
    if alternate is not None:
        mask=coherent==a.ndimage.maximum_filter(coherent,size=(7,5))
        u,v=np.where(mask & (coherent>7))
        for k in np.argsort(coherent[u,v])[::-1][:limit]:
            alternate.append((starts[u[k]]/6000,(96+v[k])*6000/3840))
    ii,jj=np.where((s==a.ndimage.maximum_filter(s,size=(7,5)))&(s>5))
    for k in np.argsort(s[ii,jj])[::-1][:80]:
        yield float(starts[ii[k]]/6000),float((96+jj[k])*6000/3840),float(s[ii[k],jj[k]])

def supplement(pcm,base,peaks):
    spec=a.fft.rfft(pcm.astype(float))
    spec[75000:]=0
    white=spec/np.sqrt(np.maximum(a.ndimage.gaussian_filter1d(abs(spec)**2,18),1.))
    known={r['msg'].upper() for r in base}
    added=[]
    for branch,stream,grid,threshold in [('raw',spec,peaks,6),('white',white,peaks,5),
                                         ('sync',spec,sync(spec),7)]:
        shifts=(0,1,-1,2,-2,3,-3) if branch=='sync' else (0,-1,1)
        radius=2 if branch=='sync' else 1.3
        for k,(t,h,_) in enumerate(grid):
            if any(abs(h-r['hz'])<radius and abs(t-.5-r['dt'])<.08 for r in base):
                continue
            st,hz,obs,y,center=a.extract(stream,t,h)
            if np.count_nonzero(abs(obs[a.PILOT]).argmax(1)==np.tile(a.SYNC,3))<threshold:
                continue
            if branch!='sync' and any(abs(h-r['hz'])<1.5 and abs(st-.5-r['dt'])<.08 for r in added):
                continue
            pos=round(st*a.RATE)+np.array(shifts)
            raw=y[(pos[:,None]+a.sample)%3000]*np.exp(-1j*a.TAU*(hz-center/15)*a.sample/a.RATE)
            v=vectors(a.fft.fft(raw.reshape(-1,79,32)*a.window,axis=2)[:,:,:8])
            hits=np.empty(len(v),np.int32)
            retry(v.ctypes.data,len(v),hits.ctypes.data)
            for j in np.flatnonzero(hits):
                got=a.read_bits(v[j])
                if not got or got[0].upper() in known:
                    continue
                shift,method=divmod(int(j),len(methods))
                added.append(dict(msg=got[0],mode=branch+'-'+methods[method],rank=k+1,
                                  hz=float(hz),dt=float(pos[shift]/a.RATE-.5)))
                known.add(got[0].upper())
                break
    return added

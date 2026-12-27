#include "frame.cc"
// Adjacent half-symbol observations. Attach the tone prior once, on arrival.
static void extrinsic8(const double *edge,const double *prior,double *out){
    double score[78*64];
    std::copy_n(edge,78*64,score);
    constexpr int gray[]={0,1,3,2,5,6,4,7};
    for(int m=0;m<58;m++){
        int row=m+6+(m>=29?7:0);
        for(int k=0;k<8;k++){
            double value=0;
            for(int b=0;b<3;b++)if(k&(4>>b))value-=prior[3*m+b];
            for(int a=0;a<8;a++)score[row*64+8*a+gray[k]]+=value;
        }
    }
    soft8(score,out);
    for(int i=0;i<174;i++)out[i]-=prior[i];
}
static void damp8(double *prior,const double *extra){
    for(int i=0;i<174;i++)prior[i]=.25*prior[i]+.75*std::clamp(.85*extra[i],-8.,8.);
}
extern "C" UE8_EXPORT int iterate8(const double *edge,double *prior,double *out,int rounds,int cq){
    int bits[174];
    double extra[174];
    extrinsic8(edge,prior,out);
    // Standard plain CQ token (28 bits) and no /R suffix.
    if(cq)for(int i=0;i<29;i++)out[i]=(i==26?-24:24);
    if(ue8::receive(out,bits,extra,rounds))return 1;
    damp8(prior,extra);
    return 0;
}
#include <complex>
using Complex=std::complex<double>;
constexpr int edges8=78*64;

// Input is [frequency/time hypothesis, transition]. Each worker owns its
// scores. The caller commits successes in original frequency/phase order.
extern "C" UE8_EXPORT void search8(const Complex *c,const Complex *rot,
        double scale,int count,double *out,int *hits){
    int width=1;
#if defined(__SSE2__)
    if(count%2==0)width=2;
#endif
    #pragma omp parallel for if(count>1)
    for(int base=0;base<count;base+=width){
      for(int i=base;i<base+width;i++){
        double e[edges8];
        int bits[174];
        auto v=out+174*i;
        auto src=c+(i/5)*edges8;
        const double re=rot[i%5].real(),im=rot[i%5].imag();
        for(int j=0;j<edges8;j++)
            e[j]=(src[j].real()*re-src[j].imag()*im)*scale;
        soft8(e,v);
        if(width==1)hits[i]=ue8::receive(v,bits);
      }
#if defined(__SSE2__)
      if(width==2)ue8::receive_pair(out+174*base,hits+base);
#endif
    }
}

// Reproduce the feedback phase tracker with reflected Gaussian boundaries.
static void track8(const Complex *c,const double *prior,const double *kernel,double *e){
    constexpr int gray[]={0,1,3,2,5,6,4,7},sync[]={3,1,4,0,6,5,2};
    double p[79][8]={};
    for(int start:{0,36,72})for(int j=0;j<7;j++)p[start+j][sync[j]]=1;
    for(int m=0;m<58;m++){
        auto row=p[7+m+(m>=29?7:0)];
        for(int k=0;k<8;k++)
            for(int b=0;b<3;b++)if(k&(4>>b))row[gray[k]]-=prior[3*m+b];
        const double top=*std::max_element(row,row+8);
        double sum=0;
        for(int k=0;k<8;k++)sum+=row[k]=std::exp(row[k]-top);
        for(int k=0;k<8;k++)row[k]/=sum;
    }
    Complex z[78]={};
    for(int i=0;i<78;i++)for(int a=0;a<8;a++)for(int b=0;b<8;b++)
        z[i]+=c[i*64+a*8+b]*p[i][a]*p[i+1][b];
    for(int i=0;i<78;i++){
        Complex s{};
        for(int j=-12;j<=12;j++){
            int k=i+j;
            if(k<0)k=-1-k;
            if(k>=78)k=155-k;
            s+=kernel[j+12]*z[k];
        }
        double angle=.45*std::clamp(std::arg(s),-.8,.8);
        double re=3.8*std::cos(angle),im=3.8*std::sin(angle);
        for(int k=i*64;k<(i+1)*64;k++)e[k]=re*c[k].real()+im*c[k].imag();
    }
}

// Four trials per carrier: fixed 0, -0.2, +0.2, then tracked 0.
// Always return the last soft vector, including after seven failed steps:
// read_bits performs the original full-depth final attempt.
extern "C" UE8_EXPORT void feedback8(const Complex *c,const Complex *rot,
        const double *kernel,int count,double *out,int *cycles){
    int width=1;
#if defined(__SSE2__)
    if(count%2==0)width=2;
#endif
    #pragma omp parallel for schedule(dynamic,1)
    for(int base=0;base<count;base+=width){
        double e[2][edges8],prior[2][174]={},extra[348];
        auto v=out+174*base;
        for(int j=0;j<width;j++){
            int i=base+j;
            auto src=c+(i/4)*edges8;
            auto r=rot[i%4];
            for(int k=0;k<edges8;k++)
                e[j][k]=(src[k].real()*r.real()-src[k].imag()*r.imag())*3.8;
            cycles[i]=7;
        }
        for(int n=0;n<7;n++){
            int hits[2]={},active=0,lane=0;
            for(int j=0;j<width;j++)if(cycles[base+j]==7){
                extrinsic8(e[j],prior[j],v+174*j);
                lane=j;
                ++active;
            }
            if(!active)break;
            // Once a lane succeeds, freeze its vector and finish the other alone.
#if defined(__SSE2__)
            if(active==2)ue8::receive_pair(v,hits,extra,5);
            else
#endif
            {
                int bits[174];
                hits[lane]=ue8::receive(v+174*lane,bits,extra+174*lane,5);
            }
            for(int j=0;j<width;j++){
                int i=base+j;
                if(cycles[i]!=7)continue;
                if(hits[j])cycles[i]=n;
                else if(n<6){
                    damp8(prior[j],extra+174*j);
                    if(i%4==3)track8(c+(i/4)*edges8,prior[j],kernel,e[j]);
                }
            }
        }
    }
}

// Scores for the coherent, energy and sliding three-symbol trials.
// Maximize squared magnitude before taking the square root.
extern "C" UE8_EXPORT void trials8(const Complex *obs,double *out){
    constexpr int gray[]={0,1,3,2,5,6,4,7};
    for(int m=0;m<58;m++){
        auto z=obs+8*(m+7+(m>=29?7:0));
        double scores[3][8];
        for(int k=0;k<8;k++){
            auto tone=z[gray[k]];
            scores[0][k]=tone.real();
            scores[1][k]=std::abs(tone);
            double best=0;
            for(int a=-8;a<0;a++){
                auto x=z[a]+tone;
                for(int b=8;b<16;b++)best=std::max(best,std::norm(x+z[b]));
            }
            scores[2][k]=std::sqrt(best);
        }
        for(int h=0;h<3;h++)for(int j=0;j<3;j++){
            double peak[2]={-INFINITY,-INFINITY};
            for(int k=0;k<8;k++){
                int bit=(k>>(2-j))&1;
                peak[bit]=std::max(peak[bit],scores[h][k]);
            }
            out[h*174+3*m+j]=peak[0]-peak[1];
        }
    }
}

// Gate the full-depth retry in pairs. The caller still unpacks only the
// successful candidates in original order, using the scalar decoder.
extern "C" UE8_EXPORT void retry8(const double *v,int count,int *hits){
    #pragma omp parallel for
    for(int i=0;i<count;i+=2){
#if defined(__SSE2__)
        if(i+1<count){
            ue8::receive_pair(v+i*174,hits+i);
            continue;
        }
#endif
        int bits[174];
        for(int j=i;j<std::min(i+2,count);j++)
            hits[j]=ue8::receive(v+j*174,bits);
    }
}

// Local carrier phase from neighbouring symbols only. Each observation
// contributes eleven independent sets of 174 soft bits in trial order.
static void local_metrics(const Complex *x,const Complex *rot,double *out){
    constexpr int sync[]={3,1,4,0,6,5,2},gray[]={0,1,3,2,5,6,4,7};
    constexpr int widths[]={3,5,9,15,2,4};
    double projection[79][8][16],prefix[80][16]={},best[79][16];
    for(int i=0;i<79;i++){
        for(int d=0;d<16;d++){
            double top=-INFINITY;
            for(int k=0;k<8;k++){
                auto v=x[i*8+k];
                double y=v.real()*rot[d].real()-v.imag()*rot[d].imag();
                projection[i][k][d]=y;
                top=std::max(top,y);
            }
            best[i][d]=i%36<7?projection[i][sync[i%36]][d]:top;
            prefix[i+1][d]=prefix[i][d]+best[i][d];
        }
    }
    for(int m=0;m<58;m++){
        int i=m+7+(m>=29?7:0);
        double scores[11][8];
        for(int k=0;k<8;k++)scores[0][k]=std::norm(x[8*i+k]);
        int h=1;
        for(int w:widths){
            bool sliding=w%2;
            int left=sliding?i-w/2:i-i%w;
            double s[16],top=-INFINITY,sum=0,weight[16]={};
            for(int d=0;d<16;d++){
                s[d]=prefix[left+w][d]-prefix[left][d]-best[i][d];
                top=std::max(top,s[d]);
            }
            if(sliding)for(int d=0;d<16;d++){
                weight[d]=std::exp((s[d]-top)*1.6);
                sum+=weight[d];
            }
            for(int k=0;k<8;k++){
                double mx=-INFINITY,mean=0;
                for(int d=0;d<16;d++){
                    auto v=projection[i][k][d];
                    mx=std::max(mx,v+s[d]);
                    mean+=weight[d]*v;
                }
                scores[h][k]=mx;
                if(sliding)scores[h+1][k]=mean/sum;
            }
            h+=sliding?2:1;
        }
        for(int n=0;n<11;n++)for(int b=0;b<3;b++){
            double peak[]={-INFINITY,-INFINITY};
            for(int k=0;k<8;k++){
                int bit=(k>>(2-b))&1;
                peak[bit]=std::max(peak[bit],scores[n][gray[k]]);
            }
            out[n*174+m*3+b]=peak[0]-peak[1];
        }
    }
}
extern "C" UE8_EXPORT void local8(const Complex *x,const Complex *rot,int count,double *out){
    #pragma omp parallel for
    for(int i=0;i<count;i++)local_metrics(x+632*i,rot,out+11*174*i);
}

// RC3: order-two reprocessing of a single FT8 frame. The CRC is checked
// only on the nearest LDPC word, never used to pick from the list.
#include <bitset>

static bool list_frame(const double *ll,int *word){
    using Bits=std::bitset<174>;
    double ext[174]={};
    if(ue8::receive(ll,word,ext,8))return true;
    Bits check[83],hard,base;
    int order[174],pivot[83],n=0;
    double rel[174],sum=0;
    for(int i=0;i<174;i++){
        if(!std::isfinite(ll[i]))return false;
        rel[i]=ll[i]+ext[i]*.65;
        hard[i]=ll[i]<0;
        base[i]=rel[i]<0;
        sum+=std::abs(ll[i]);
        order[i]=i;
    }
    std::sort(order,order+174,[&](int i,int j){return std::abs(rel[i])<std::abs(rel[j]);});
    for(int j=0;j<83;j++)for(int b:Nm[j])if(b)check[j].set(b-1);
    Bits fixed;
    for(int i:order){
        int k=n;
        while(k<83 && !check[k][i])++k;
        if(k==83)continue;
        std::swap(check[k],check[n]);
        for(int j=0;j<83;j++)if(j!=n && check[j][i])check[j]^=check[n];
        fixed.set(i);
        pivot[n++]=i;
        if(n==83)break;
    }
    if(n!=83)return false;
    base &= ~fixed;
    for(int j=0;j<n;j++)base[pivot[j]]=(base&check[j]).count()%2;
    Bits flips[92],best;
    int count=1;
    for(int i:order)if(!fixed[i]){
        auto &v=flips[count++];
        v.set(i);
        for(int j=0;j<n;j++)v[pivot[j]]=check[j][i];
    }
    double cost=.16*sum;
    for(int i=0;i<count;i++)for(int j=i?i+1:0;j<count;j++){
        auto candidate=base^flips[i]^flips[j];
        auto diff=candidate^hard;
        if(diff.count()>35)continue;
        double d=0;
        for(int b=0;b<174 && d<cost;b++)if(diff[b])d+=std::abs(ll[b]);
        if(d<cost){cost=d;best=candidate;}
    }
    for(int i=0;i<174;i++)word[i]=best[i];
    return ue8::valid(word);
}
extern "C" UE8_EXPORT int refine8(const double *v,int count,char *msg,int *bits){
    int words[64][174];
    bool hit[64];
    if(count<1 || count>64)return 0;
    #pragma omp parallel for
    for(int i=0;i<count;i++)hit[i]=list_frame(v+174*i,words[i]);
    for(int i=0;i<count;i++)if(hit[i]){
        auto s=unpack(words[i]);
        if(s.empty() || s.size()>95)continue;
        std::copy_n(words[i],174,bits);
        std::memcpy(msg,s.c_str(),s.size()+1);
        return i+1;
    }
    return 0;
}

// Rectangular matched filters on original PCM. Share 10 ms sums across
// timing hypotheses instead of evaluating a separate DFT for every window.
extern "C" UE8_EXPORT void raw8(const short* pcm,int start,double hz,Complex* out){
    constexpr double tau=6.283185307179586;
    #pragma omp parallel for
    for(int k=0;k<8;k++){
        const double w=-tau*(hz/12000.+k/1920.);
        Complex step=std::polar(1.,w),prefix[1282]={};
        for(int b=0;b<1280;b++){
            int n=start+b*120;
            Complex osc=std::polar(1.,w*n),sum=0;
            for(int j=0;j<120;j++,osc*=step)
                if(unsigned(n+j)<180000)sum+=double(pcm[n+j])*osc;
            prefix[b+1]=prefix[b]+sum;
        }
        for(int s=0;s<17;s++){
            auto phase=std::polar(1.,tau*k*(start+s*120)/1920.);
            for(int i=0;i<79;i++){
                int b=s+16*i;
                out[(s*79+i)*8+k]=(prefix[b+16]-prefix[b])*phase;
            }
        }
    }
}

// Estimate per-tone interference from adjacent symbols, excluding the
// current observation. Limit attenuation to preserve persistent weak tones.
extern "C" UE8_EXPORT void whiten8(const Complex* z,int count,Complex* out){
    #pragma omp parallel for
    for(int m=0;m<count;m++){
        auto x=z+632*m;
        for(int i=0;i<79;i++){
            double noise[8]={},total=1e-18;
            for(int j=std::max(0,i-5);j<=std::min(78,i+5);j++)if(j!=i)
                for(int k=0;k<8;k++)noise[k]+=std::norm(x[j*8+k]);
            for(double v:noise)total+=v;
            for(int k=0;k<8;k++)
                out[632*m+8*i+k]=x[8*i+k]/std::sqrt(.55+3.6*noise[k]/total);
        }
    }
}

// Circular 200 Hz complex stream. Re-anchor each symbol to bound drift.
extern "C" UE8_EXPORT void mix_stream(const Complex* y, const int* start,
        const double* freq, int count, double phase, int trim, Complex* out) {
    const int length=79*32-2*trim;
    for(int j=0;j<count;++j){
        const double step=-6.283185307179586*freq[j]/200;
        const Complex delta=std::polar(1.,step);
        int pos=(start[j]%3000+3000+trim)%3000;
        for(int k=0;k<length;k+=32){
            Complex rot=std::polar(1.,step*(k+(trim ? -1248 : 0))-phase);
            for(int i=0;i<32;++i){
                *out++=y[pos]*rot;
                rot*=delta;
                if(++pos==3000)pos=0;
            }
        }
    }
}

#include "frame.cc"
// Adjacent half-symbol observations. Attach the tone prior once, on arrival.
extern "C" UE8_EXPORT int iterate8(const double *edge,double *prior,double *out,int rounds,int cq){
    double score[78*64],extra[174];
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
    int bits[174];
    for(int i=0;i<174;i++)out[i]-=prior[i];
    // Standard plain CQ token (28 bits) and no /R suffix.
    if(cq)for(int i=0;i<29;i++)out[i]=(i==26?-24:24);
    if(ue8::receive(out,bits,extra,rounds))return 1;
    for(int i=0;i<174;i++)prior[i]=.25*prior[i]+.75*std::clamp(.85*extra[i],-8.,8.);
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
    #pragma omp parallel for schedule(dynamic,1)
    for(int i=0;i<count;i++){
        const auto src=c+(i/4)*edges8;
        auto v=out+i*174;
        auto r=rot[i%4];
        double e[edges8],prior[174]={};
        for(int j=0;j<edges8;j++)
            e[j]=(src[j].real()*r.real()-src[j].imag()*r.imag())*3.8;
        int n=0;
        for(;n<7;n++){
            if(iterate8(e,prior,v,5,0))break;
            if(i%4==3 && n<6)track8(src,prior,kernel,e);
        }
        cycles[i]=n;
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

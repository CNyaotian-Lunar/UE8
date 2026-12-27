// UE8 receiver: only the fixed FT8 174-bit radio frame. Positive LLR favors zero.
#include <algorithm>
#include <array>
#include <type_traits>
#include <cmath>
#include <cstring>
#include "ft8_checks.inc"
namespace ue8 {
constexpr bool layered=true; // set once before launching the audio workers
bool valid(const int *v){
    for(const auto &row: Nm){
        int p=0;
        for(int k:row) if(k) p^=v[k-1];
        if(p) return false;
    }
    int crc=0, any=0;
    for(int i=0;i<82;++i){
        int b=i<77?v[i]:0;
        any|=b;
        int top=(crc>>13)^b;
        crc=((crc<<1)&16383)^(top?0x2757:0);
    }
    if(!any)return false;
    for(int i=0;i<14;i++)if(v[77+i]!=((crc>>(13-i))&1))return false;
    return true;
}
template<int n> inline void minsum(const double *q,double *r){
    double lo=INFINITY,second=INFINITY;
    bool sign=false;
    for(int j=0;j<n;++j){
        double a=std::abs(q[j]);
        sign^=q[j]<0;
        second=std::min(second,std::max(a,lo));
        lo=std::min(a,lo);
    }
    const double gain[]={0.8,-0.8};
    const double magnitude[]={lo,second};
    for(int j=0;j<n;++j)
        r[j]=gain[sign^(q[j]<0)]*magnitude[std::abs(q[j])==lo];
}
void product(const double *q,double *r,int n){
    double a[7],left[8]={1},right=1;
    for(int j=0;j<n;++j){
        a[j]=std::tanh(std::clamp(q[j],-30.,30.)*.5);
        left[j+1]=left[j]*a[j];
    }
    for(int j=n-1;j>=0;--j){
        r[j]=2*std::atanh(left[j]*right);
        right*=a[j];
    }
}
bool receive(const double *input,int *word,double *feedback=nullptr,int rounds=25){
    std::array<double,174> channel,post,next;
    for(int i=0;i<174;++i){
        if(!std::isfinite(input[i]))return false;
        channel[i]=std::clamp(input[i],-30.,30.);
    }
    post=channel;
    double old[83][7]={};
    for(int it=0;it<=25;++it){
        for(int i=0;i<174;++i)word[i]=post[i]<0;
        if(valid(word))return true;
        if(it==rounds)break;
        if(!layered)next=channel;
        for(int h=0;h<83;++h){
            const auto &row=Nm[h];
            // Specialize both check degrees, including the gathers and stores.
            auto update=[&](auto degree){
                constexpr int n=decltype(degree)::value;
                double q[n],r[n];
                for(int j=0;j<n;++j)q[j]=post[row[j]-1]-old[h][j];
                minsum<n>(q,r);
                for(int j=0;j<n;++j){
                    int i=row[j]-1;
                    old[h][j]=r[j];
                    if(layered)post[i]=q[j]+r[j];else next[i]+=r[j];
                }
            };
            if(row[6])update(std::integral_constant<int,7>{});
            else update(std::integral_constant<int,6>{});
        }
        if(!layered)post=next;
    }
    if(feedback)for(int i=0;i<174;++i)feedback[i]=post[i]-channel[i];
    return false;
}
}

#if defined(__SSE2__)
#include <emmintrin.h>
namespace ue8 {
// Two independent FT8 hypotheses, same row order and double precision.
// A hit is final for its lane. Only the scalar caller unpacks text.
template<int N>
inline void update_pair(const int *row,__m128d *post,__m128d *old){
    __m128d q[N],mag[N],sign[N];
    auto neg=_mm_set1_pd(-0.0),parity=_mm_setzero_pd();
    auto lo=_mm_set1_pd(INFINITY),second=lo;
    for(int j=0;j<N;j++){
        q[j]=_mm_sub_pd(post[row[j]-1],old[j]);
        sign[j]=_mm_and_pd(neg,_mm_cmplt_pd(q[j],_mm_setzero_pd()));
        parity=_mm_xor_pd(parity,sign[j]);
        mag[j]=_mm_andnot_pd(neg,q[j]);
        second=_mm_min_pd(second,_mm_max_pd(mag[j],lo));
        lo=_mm_min_pd(lo,mag[j]);
    }
    for(int j=0;j<N;j++){
        auto eq=_mm_cmpeq_pd(mag[j],lo);
        auto m=_mm_or_pd(_mm_and_pd(eq,second),_mm_andnot_pd(eq,lo));
        old[j]=_mm_xor_pd(_mm_mul_pd(m,_mm_set1_pd(.8)),_mm_xor_pd(parity,sign[j]));
        post[row[j]-1]=_mm_add_pd(q[j],old[j]);
    }
}
inline void receive_pair(const double *input,int *hits,double *extra=nullptr,int rounds=25){
    __m128d post[174],old[83][7]={};
    int words[2][174];
    hits[0]=hits[1]=0;
    for(int i=0;i<174;i++){
        double a=input[i],b=input[174+i];
        if(!std::isfinite(a)||!std::isfinite(b)){
            for(int j=0;j<2;j++)hits[j]=receive(input+174*j,words[j],extra?extra+174*j:nullptr,rounds);
            return;
        }
        post[i]=_mm_set_pd(std::clamp(b,-30.,30.),std::clamp(a,-30.,30.));
    }
    for(int it=0;it<=25;it++){
        for(int i=0;i<174;i++){
            int m=_mm_movemask_pd(_mm_cmplt_pd(post[i],_mm_setzero_pd()));
            words[0][i]=m&1;
            words[1][i]=m>>1;
        }
        for(int j=0;j<2;j++)hits[j]|=valid(words[j]);
        if(it==rounds || (hits[0] && hits[1]))break;
        for(int h=0;h<83;h++){
            if(Nm[h][6])update_pair<7>(Nm[h],post,old[h]);
            else update_pair<6>(Nm[h],post,old[h]);
        }
    }
    if(extra)for(int i=0;i<174;i++){
        double pair[2];
        _mm_storeu_pd(pair,post[i]);
        for(int j=0;j<2;j++)
            extra[174*j+i]=pair[j]-std::clamp(input[174*j+i],-30.,30.);
    }
}
}
#endif

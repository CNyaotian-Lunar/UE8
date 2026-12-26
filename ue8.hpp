// UE8 receiver: only the fixed FT8 174-bit radio frame. Positive LLR favors zero.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include "ft8_checks.inc"
namespace ue8 {
bool layered=false; // set once before launching the audio workers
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
void minsum(const double *q,double *r,int n){
    double lo=INFINITY,second=INFINITY;
    int idx=-1;bool sign=false;
    for(int j=0;j<n;++j){
        double a=std::abs(q[j]);
        sign^=q[j]<0;
        if(a<lo){second=lo;lo=a;idx=j;}
        else second=std::min(a,second);
    }
    for(int j=0;j<n;++j)
        r[j]=(sign^(q[j]<0)?-0.8:0.8)*(j==idx?second:lo);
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
            int n=row[6]?7:6;
            double q[7],r[7];
            for(int j=0;j<n;++j)q[j]=post[row[j]-1]-old[h][j];
            if(layered)minsum(q,r,n);else product(q,r,n);
            for(int j=0;j<n;++j){
                int i=row[j]-1;
                old[h][j]=r[j];
                if(layered)post[i]=q[j]+r[j];else next[i]+=r[j];
            }
        }
        if(!layered)post=next;
    }
    if(feedback)for(int i=0;i<174;++i)feedback[i]=post[i]-channel[i];
    return false;
}
}

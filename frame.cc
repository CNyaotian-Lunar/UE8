#ifdef _WIN32
#define UE8_EXPORT __declspec(dllexport)
#else
#define UE8_EXPORT
#endif
#include "ue8.hpp"
#include <string>
#include "unpack.h"
// Speculative workers must never read or modify the callsign tables.
extern "C" UE8_EXPORT int probe8(double *soft,int *bits,char *msg){
    msg[0]=0;
    return ue8::receive(soft,bits);
}
extern "C" UE8_EXPORT int ft8frame(double *soft,int *bits,char *msg){
    if(!ue8::receive(soft,bits))return 0;
    auto text=unpack(bits);
    if(text.empty() || text.size()>95)return 0;
    std::memcpy(msg,text.c_str(),text.size()+1);
    return 1;
}
// Matched GFSK transition scores, two runs bounded by known Costas tones.
static double ladd(double a,double b){
    if(a<b)std::swap(a,b);
    return a-b>20?a:a+std::log1p(std::exp(b-a));
}
static void reference8(const double *edge,double *ll){
    constexpr int gray[]={0,1,3,2,5,6,4,7};
    for(int first:{6,42}){
        double f[31][8],r[31][8];
        for(int k=0;k<8;k++){f[0][k]=(k==2?0:-1e6);r[30][k]=(k==3?0:-1e6);}
        for(int i=0;i<30;i++){
            for(int a=0;a<8;a++)f[i+1][a]=r[29-i][a]=-1e6;
            for(int a=0;a<8;a++)for(int b=0;b<8;b++){
                f[i+1][b]=ladd(f[i+1][b],f[i][a]+edge[64*(first+i)+8*a+b]);
                r[29-i][a]=ladd(r[29-i][a],r[30-i][b]+edge[64*(first+29-i)+8*a+b]);
            }
        }
        for(int i=1;i<30;i++)for(int mask:{4,2,1}){
            double bins[]={-1e6,-1e6};
            for(int k=0;k<8;k++){
                int bit=(k&mask)!=0;
                bins[bit]=ladd(bins[bit],f[i][gray[k]]+r[i][gray[k]]);
            }
            *ll++=bins[0]-bins[1];
        }
    }
}

// Common scale factors cancel in the final odds. Reuse each weight in
// both directions and normalize each vector before the next transition.
static bool scaled8(const double *edge,double *ll){
    constexpr int gray[]={0,1,3,2,5,6,4,7};
    for(int first:{6,42}){
        double w[30][64],f[31][8]={},r[31][8]={};
        f[0][2]=r[30][3]=1;
        for(int i=0;i<30;i++){
            const auto e=edge+64*(first+i);
            double top=*std::max_element(e,e+64);
            for(int k=0;k<64;k++)w[i][k]=std::exp(e[k]-top);
        }
        for(int i=0;i<30;i++){
            for(int a=0;a<8;a++)for(int b=0;b<8;b++){
                f[i+1][b]+=f[i][a]*w[i][8*a+b];
                r[29-i][a]+=r[30-i][b]*w[29-i][8*a+b];
            }
            for(auto v:{f[i+1],r[29-i]}){
                double scale=*std::max_element(v,v+8);
                if(!(scale>1e-100))return false;
                double inv=1/scale;
                for(int k=0;k<8;k++)v[k]*=inv;
            }
        }
        for(int i=1;i<30;i++){
            double p[8];
            for(int k=0;k<8;k++)p[k]=f[i][gray[k]]*r[i][gray[k]];
            for(int mask:{4,2,1}){
                double bins[2]={};
                for(int k=0;k<8;k++)bins[(k&mask)!=0]+=p[k];
                if(!(bins[0]>1e-100 && bins[1]>1e-100))return false;
                *ll++=std::log(bins[0]/bins[1]);
            }
        }
    }
    return true;
}
extern "C" UE8_EXPORT void soft8(const double *edge,double *ll){
    if(!scaled8(edge,ll))reference8(edge,ll);
}

#ifdef _WIN32
#include <omp.h>
// The statically linked OpenMP runtime does not export its control API.
extern "C" UE8_EXPORT void single_worker8(){
    omp_set_num_threads(1);
}
#endif

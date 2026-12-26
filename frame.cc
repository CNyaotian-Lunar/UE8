#ifdef _WIN32
#define UE8_EXPORT __declspec(dllexport)
#else
#define UE8_EXPORT
#endif
#include "ue8.hpp"
#include <string>
#include "unpack.h"
extern "C" UE8_EXPORT int ft8frame(double *soft,int *bits,char *msg){
    ue8::layered=true;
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
extern "C" UE8_EXPORT void soft8(const double *edge,double *ll){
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

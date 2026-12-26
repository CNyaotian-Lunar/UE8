#include "frame.cc"
// Adjacent half-symbol observations. Attach the tone prior once, on arrival.
extern "C" UE8_EXPORT int iterate8(const double *edge,double *prior,double *out,int rounds,int cq){
    ue8::layered=true;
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

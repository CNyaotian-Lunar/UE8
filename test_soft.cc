#include "frame.cc"
#include <random>
#include <iostream>

int main(){
    std::mt19937 rng(37);
    std::normal_distribution<double> noise;
    double edges[78*64],ref[174],out[174],worst=0;
    for(int i=0;i<256;i++){
        for(double &v:edges)v=noise(rng)*(i%12);
        reference8(edges,ref);
        if(!scaled8(edges,out))return 1;
        for(int k=0;k<174;k++){
            double error=std::abs(ref[k]-out[k]);
            if(!(error<1e-6))return 2;
            worst=std::max(worst,error);
        }
    }
    std::fill_n(edges,78*64,0.);
    edges[6*64]=1000; // unreachable from the known start tone
    if(scaled8(edges,out))return 3;
    soft8(edges,out);
    reference8(edges,ref);
    if(!std::equal(out,out+174,ref))return 4;
    std::cout<<"max LLR difference "<<worst<<" fallback OK\n";
}

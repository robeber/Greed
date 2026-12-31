#include <cstdio>
#include <cstring>
#include <cstdint>
#include <vector>
#include <string>
typedef int64_t i64;typedef uint8_t u8;
static i64 nx(i64 x){return (x*1103515245+12345)%2147483648LL;}
void mandel(){i64 n=2000,t=0;for(i64 y=0;y<n;y++)for(i64 x=0;x<n;x++){double cr=(double)x/n*3.0-2.0,ci=(double)y/n*2.0-1.0,a=0,b=0;i64 i=0;while(i<500&&a*a+b*b<=4.0){double na=a*a-b*b+cr;b=2.0*a*b+ci;a=na;i++;}t+=i;}printf("%lld\n",(long long)t);}
void matrix(){i64 n=1200;std::vector<double>a(n*n),b(n*n),c(n*n);for(i64 i=0;i<n*n;i++){a[i]=i%100;b[i]=i%7;}for(i64 i=0;i<n;i++)for(i64 k=0;k<n;k++){double v=a[i*n+k];for(i64 j=0;j<n;j++)c[i*n+j]+=v*b[k*n+j];}double t=0;for(double v:c)t+=v;printf("%lld\n",(long long)t);}
void search(){i64 n=50000000,x=1,f=0;std::vector<u8>s(n);for(i64 i=0;i<n;i++){x=nx(x);s[i]=(x>>16)%4;}for(i64 p=0;p<6;p++){i64 at=1000003*(p+1);for(i64 i=0;i<n-8;i++){if(!memcmp(&s[i],&s[at],8))f++;}}printf("%lld\n",(long long)f);}
void search_loop(){i64 n=50000000,x=1,f=0;std::vector<u8>s(n);for(i64 i=0;i<n;i++){x=nx(x);s[i]=(x>>16)%4;}for(i64 p=0;p<6;p++){i64 at=1000003*(p+1);for(i64 i=0;i<n-8;i++){i64 k=0;while(k<8&&s[i+k]==s[at+k])k++;if(k==8)f++;}}printf("%lld\n",(long long)f);}
static i64 key(const u8*s){i64 h=0;for(int k=0;k<12;k++)h=h*26+s[k];return h;}
void reassemble(){i64 P=1000000,n=P*8+12,x=1;std::vector<u8>t(n),cut(P*20);for(i64 i=0;i<n;i++){x=nx(x);t[i]=(x>>16)%26;}std::vector<i64>o(P);for(i64 i=0;i<P;i++)o[i]=i;for(i64 i=0;i<P-1;i++){x=nx(x);i64 j=i+x%(P-i),v=o[i];o[i]=o[j];o[j]=v;}for(i64 i=0;i<P;i++)for(i64 k=0;k<20;k++)cut[i*20+k]=t[o[i]*8+k];
i64 M=4194303;std::vector<i64>K(M+1,-1),W(M+1),nxt(P,-1);std::vector<u8>hp(P,0);for(i64 i=0;i<P;i++){i64 h=key(&cut[i*20]),s=(h^(h>>21))&M;while(K[s]!=-1)s=(s+1)&M;K[s]=h;W[s]=i;}for(i64 i=0;i<P;i++){i64 h=key(&cut[i*20+8]),s=(h^(h>>21))&M;while(K[s]!=-1){if(K[s]==h){nxt[i]=W[s];hp[W[s]]=1;break;}s=(s+1)&M;}}
i64 at=0;for(i64 i=0;i<P;i++)if(!hp[i])at=i;i64 pos=0,w=0;while(at>=0){for(i64 k=0;k<8;k++)if(cut[at*20+k]!=t[pos+k])w++;pos+=8;at=nxt[at];}printf("%lld %lld\n",(long long)pos,(long long)w);}
static i64 fib(i64 n){return n<2?n:fib(n-1)+fib(n-2);}
void calls(){volatile i64 n=38;printf("%lld\n",(long long)fib(n));}
__attribute__((noinline)) static i64 work(i64 n){std::vector<i64>a(n,1);i64 t=0;for(i64 i=0;i<n;i++){a[i]=i;t+=a[i];}return t;}
void alloc(){i64 t=0,x=1;for(i64 r=0;r<3000000;r++){x=nx(x);t+=work((x>>16)%64+1);}printf("%lld\n",(long long)t);}
int main(int c,char**v){std::string k=v[1];if(k=="mandel")mandel();else if(k=="matrix")matrix();else if(k=="search")search();else if(k=="search_loop")search_loop();else if(k=="calls")calls();else if(k=="alloc")alloc();else reassemble();}

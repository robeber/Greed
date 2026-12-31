#include <cstdio>
#include <cstdint>
#include <vector>
#include <string>
#include <algorithm>
#include <cmath>
typedef uint64_t u;
static u nx(u x){return (x*1103515245+12345)%2147483648ULL;}
u nbody(){const u n=3000;std::vector<double>p[3],v[3];for(int k=0;k<3;k++){p[k].resize(n);v[k].assign(n,0);}u x=1;for(u i=0;i<n;i++)for(int k=0;k<3;k++){x=nx(x);p[k][i]=(double)((x>>16)%1000)/1000.0;}
double*px=p[0].data(),*py=p[1].data(),*pz=p[2].data();for(int s=0;s<30;s++){for(u i=0;i<n;i++){double ax=0,ay=0,az=0;for(u j=0;j<n;j++){double dx=px[j]-px[i],dy=py[j]-py[i],dz=pz[j]-pz[i],r=dx*dx+dy*dy+dz*dz+0.01,q=1.0/(r*std::sqrt(r));ax+=dx*q;ay+=dy*q;az+=dz*q;}v[0][i]+=ax*0.000001;v[1][i]+=ay*0.000001;v[2][i]+=az*0.000001;}for(int k=0;k<3;k++)for(u i=0;i<n;i++)p[k][i]+=v[k][i]*0.001;}
double t=0;for(u i=0;i<n;i++)t+=std::fabs(px[i])+std::fabs(py[i])+std::fabs(pz[i]);return (u)(t*1000);}
u path(){u W=3000,N=W*W,x=1;std::vector<u>w(N),d(N,1000000000000ULL),h(4*N);for(u i=0;i<N;i++){x=nx(x);w[i]=(x>>16)%100+1;}d[0]=0;u n=1;
while(n>0){u top=h[0];n--;u v=h[n],i=0;while(2*i+1<n){u c=2*i+1;if(c+1<n&&h[c+1]<h[c])c++;if(h[c]>=v)break;h[i]=h[c];i=c;}h[i]=v;
u q=top&16777215,du=top>>24;if(du>d[q])continue;u r=q/W,k=q%W;u nb[4]={r>0?q-W:N,r<W-1?q+W:N,k>0?q-1:N,k<W-1?q+1:N};
for(u t:nb){if(t<N&&du+w[t]<d[t]){d[t]=du+w[t];u key=(d[t]<<24)+t,j=n++;while(j>0){u p=(j-1)/2;if(h[p]<=key)break;h[j]=h[p];j=p;}h[j]=key;}}}return d[N-1];}
u lcs(){u n=30000,x=7;std::vector<uint32_t>s,row(n+1);for(u i=0;i<2*n;i++){x=nx(x);s.push_back((x>>16)%4);}
for(u i=0;i<n;i++){uint32_t c=s[i],diag=0;for(u j=1;j<=n;j++){uint32_t up=row[j];if(c==s[n+j-1])row[j]=diag+1;else if(row[j-1]>up)row[j]=row[j-1];diag=up;}}return row[n];}
u queens(u full,u cols,u a,u b){if(cols==full)return 1;u fr=full&~(cols|a|b),t=0;while(fr){u bit=fr&-fr;fr^=bit;t+=queens(full,cols|bit,((a|bit)<<1)&full,(b|bit)>>1);}return t;}
u sorting(){u n=30000000,x=1,t=0;std::vector<u>a(n);for(u i=0;i<n;i++){x=nx(x);a[i]=x;}std::sort(a.begin(),a.end());for(u i=0;i<n;i+=1000)t+=a[i];return t;}
u hashing(){const u M=16777215;std::vector<u>K(M+1),V(M+1);for(u i=0;i<8000000;i++){u k=nx(i)+1,s=((k*2654435761ULL)>>8)&M;while(K[s])s=(s+1)&M;K[s]=k;V[s]=i;}
u x=5,t=0;for(u q=0;q<30000000;q++){x=nx(x);u k=nx((x>>4)%16000000)+1,s=((k*2654435761ULL)>>8)&M;while(K[s]){if(K[s]==k){t+=V[s];break;}s=(s+1)&M;}}return t;}
int main(int c,char**v){std::string k=v[1];u r=k=="nbody"?nbody():k=="path"?path():k=="lcs"?lcs():k=="queens"?queens(32767,0,0,0):k=="sort"?sorting():hashing();printf("%llu\n",(unsigned long long)r);}

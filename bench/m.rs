fn nx(x:u64)->u64{(x.wrapping_mul(1103515245).wrapping_add(12345))%2147483648}
fn nbody()->u64{let n=3000usize;let(mut px,mut py,mut pz)=(vec![0.0f64;n],vec![0.0f64;n],vec![0.0f64;n]);let(mut vx,mut vy,mut vz)=(vec![0.0f64;n],vec![0.0f64;n],vec![0.0f64;n]);let mut x=1u64;
for i in 0..n{x=nx(x);px[i]=((x>>16)%1000) as f64/1000.0;x=nx(x);py[i]=((x>>16)%1000) as f64/1000.0;x=nx(x);pz[i]=((x>>16)%1000) as f64/1000.0;}
for _ in 0..30{for i in 0..n{let(mut ax,mut ay,mut az)=(0.0,0.0,0.0);for j in 0..n{let dx=px[j]-px[i];let dy=py[j]-py[i];let dz=pz[j]-pz[i];let r=dx*dx+dy*dy+dz*dz+0.01;let q=1.0/(r*f64::sqrt(r));ax+=dx*q;ay+=dy*q;az+=dz*q;}vx[i]+=ax*0.000001;vy[i]+=ay*0.000001;vz[i]+=az*0.000001;}
for i in 0..n{px[i]+=vx[i]*0.001;}for i in 0..n{py[i]+=vy[i]*0.001;}for i in 0..n{pz[i]+=vz[i]*0.001;}}
let mut t=0.0;for i in 0..n{t+=px[i].abs()+py[i].abs()+pz[i].abs();}(t*1000.0) as u64}
fn path()->u64{let w_=3000usize;let n_=w_*w_;let mut x=1u64;let mut w=vec![0u64;n_];for i in 0..n_{x=nx(x);w[i]=(x>>16)%100+1;}
let mut d=vec![1000000000000u64;n_];d[0]=0;let mut h=vec![0u64;4*n_];let mut n=1usize;
while n>0{let top=h[0];n-=1;let v=h[n];let mut i=0;while 2*i+1<n{let mut c=2*i+1;if c+1<n&&h[c+1]<h[c]{c+=1;}if h[c]>=v{break;}h[i]=h[c];i=c;}h[i]=v;
let q=(top&16777215) as usize;let du=top>>24;if du>d[q]{continue;}let r=q/w_;let k=q%w_;
let nb=[if r>0{q-w_}else{n_},if r<w_-1{q+w_}else{n_},if k>0{q-1}else{n_},if k<w_-1{q+1}else{n_}];
for t in nb{if t<n_&&du+w[t]<d[t]{d[t]=du+w[t];let key=(d[t]<<24)+t as u64;let mut j=n;n+=1;while j>0{let p=(j-1)/2;if h[p]<=key{break;}h[j]=h[p];j=p;}h[j]=key;}}}d[n_-1]}
fn lcs()->u64{let n=30000usize;let mut x=7u64;let mut s=Vec::new();for _ in 0..2*n{x=nx(x);s.push(((x>>16)%4) as u32);}let mut row=vec![0u32;n+1];
for i in 0..n{let c=s[i];let mut diag=0;for j in 1..=n{let up=row[j];if c==s[n+j-1]{row[j]=diag+1;}else if row[j-1]>up{row[j]=row[j-1];}diag=up;}}row[n] as u64}
fn queens(full:u64,cols:u64,a:u64,b:u64)->u64{if cols==full{return 1;}let mut fr=full&!(cols|a|b);let mut t=0;while fr!=0{let bit=fr&fr.wrapping_neg();fr^=bit;t+=queens(full,cols|bit,((a|bit)<<1)&full,(b|bit)>>1);}t}
fn sorting()->u64{let n=30000000usize;let mut x=1u64;let mut a=vec![0u64;n];for i in 0..n{x=nx(x);a[i]=x;}a.sort_unstable();let mut t=0;let mut i=0;while i<n{t+=a[i];i+=1000;}t}
fn hashing()->u64{const M:u64=16777215;let mut kk=vec![0u64;16777216];let mut vv=vec![0u64;16777216];for i in 0..8000000u64{let k=nx(i)+1;let mut s=(k.wrapping_mul(2654435761)>>8)&M;while kk[s as usize]!=0{s=(s+1)&M;}kk[s as usize]=k;vv[s as usize]=i;}
let mut x=5u64;let mut t=0;for _ in 0..30000000{x=nx(x);let k=nx((x>>4)%16000000)+1;let mut s=(k.wrapping_mul(2654435761)>>8)&M;while kk[s as usize]!=0{if kk[s as usize]==k{t+=vv[s as usize];break;}s=(s+1)&M;}}t}
fn main(){let k=std::env::args().nth(1).unwrap();println!("{}",match k.as_str(){"nbody"=>nbody(),"path"=>path(),"lcs"=>lcs(),"queens"=>queens(std::hint::black_box(32767),0,0,0),"sort"=>sorting(),_=>hashing()});}

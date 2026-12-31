fn nx(x:i64)->i64{(x*1103515245+12345)%2147483648}
fn mandel(){let n=2000i64;let mut t=0i64;for y in 0..n{for x in 0..n{let cr=x as f64/n as f64*3.0-2.0;let ci=y as f64/n as f64*2.0-1.0;let(mut a,mut b)=(0.0f64,0.0f64);let mut i=0;while i<500&&a*a+b*b<=4.0{let na=a*a-b*b+cr;b=2.0*a*b+ci;a=na;i+=1;}t+=i;}}println!("{}",t);}
fn matrix(){let n=1200usize;let(mut a,mut b,mut c)=(vec![0.0f64;n*n],vec![0.0f64;n*n],vec![0.0f64;n*n]);for i in 0..n*n{a[i]=(i%100) as f64;b[i]=(i%7) as f64;}for i in 0..n{for k in 0..n{let v=a[i*n+k];for j in 0..n{c[i*n+j]+=v*b[k*n+j];}}}let mut t=0.0;for v in &c{t+=v;}println!("{}",t as i64);}
fn search(){let n=50000000usize;let mut x=1;let mut f=0i64;let mut s=vec![0u8;n];for i in 0..n{x=nx(x);s[i]=((x>>16)%4) as u8;}for p in 0..6{let at=1000003*(p+1);for i in 0..n-8{if s[i..i+8]==s[at..at+8]{f+=1;}}}println!("{}",f);}
fn search_loop(){let n=50000000usize;let mut x=1;let mut f=0i64;let mut s=vec![0u8;n];for i in 0..n{x=nx(x);s[i]=((x>>16)%4) as u8;}for p in 0..6{let at=1000003*(p+1);for i in 0..n-8{let mut k=0;while k<8&&s[i+k]==s[at+k]{k+=1;}if k==8{f+=1;}}}println!("{}",f);}
fn key(s:&[u8])->i64{let mut h=0i64;for k in 0..12{h=h*26+s[k] as i64;}h}
fn reassemble(){let p=1000000usize;let n=p*8+12;let mut x=1;let mut t=vec![0u8;n];let mut cut=vec![0u8;p*20];for i in 0..n{x=nx(x);t[i]=((x>>16)%26) as u8;}let mut o:Vec<usize>=(0..p).collect();for i in 0..p-1{x=nx(x);let j=i+(x as usize)%(p-i);o.swap(i,j);}for i in 0..p{for k in 0..20{cut[i*20+k]=t[o[i]*8+k];}}
let m=4194303i64;let mut kk=vec![-1i64;4194304];let mut w=vec![0usize;4194304];let mut nxt=vec![usize::MAX;p];let mut hp=vec![false;p];for i in 0..p{let h=key(&cut[i*20..]);let mut s=(h^(h>>21))&m;while kk[s as usize]!=-1{s=(s+1)&m;}kk[s as usize]=h;w[s as usize]=i;}for i in 0..p{let h=key(&cut[i*20+8..]);let mut s=(h^(h>>21))&m;while kk[s as usize]!=-1{if kk[s as usize]==h{nxt[i]=w[s as usize];hp[w[s as usize]]=true;break;}s=(s+1)&m;}}
let mut at=0;for i in 0..p{if !hp[i]{at=i;}}let mut pos=0;let mut wr=0;while at!=usize::MAX{for k in 0..8{if cut[at*20+k]!=t[pos+k]{wr+=1;}}pos+=8;at=nxt[at];}println!("{} {}",pos,wr);}
fn fib(n:i64)->i64{if n<2{n}else{fib(n-1)+fib(n-2)}}
fn calls(){println!("{}",fib(std::hint::black_box(38)));}
#[inline(never)] fn work(n:usize)->i64{let mut a=vec![1i64;n];let mut t=0;for i in 0..n{a[i]=i as i64;t+=a[i];}t}
fn alloc(){let mut t=0;let mut x=1;for _ in 0..3000000{x=nx(x);t+=work(((x>>16)%64+1) as usize);}println!("{}",t);}
fn main(){match std::env::args().nth(1).unwrap().as_str(){"mandel"=>mandel(),"matrix"=>matrix(),"search"=>search(),"search_loop"=>search_loop(),"calls"=>calls(),"alloc"=>alloc(),_=>reassemble()}}

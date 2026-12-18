// YAMNet topology adapted from Google TensorFlow Models, Copyright 2019
// The TensorFlow Authors, Apache-2.0. Classifier is Team 13 Balans+Fon, three mean-pooled MLPs.
import manifest from './manifest.js';

// All activations in NHWC order. Pointwise kernels in H,W,Cin,Cout order.
// Skip exact zeros after ReLU, but make no other sparsity approximations.
function pointwise(src,out,count,n,m,k,scale,bias,sum) {
  for(let p=0,io=0,oo=0;p<count;p++,io+=n,oo+=m){
    sum.fill(0,0,m);
    for(let j=0;j<n;j++){
      const value=src[io+j];
      if(value===0) continue;
      for(let c=0,t=j*m;c<m;c+=4,t+=4){
        sum[c]   += value*k[t];
        sum[c+1] += value*k[t+1];
        sum[c+2] += value*k[t+2];
        sum[c+3] += value*k[t+3];
      }
    }
    for(let c=0;c<m;c++)out[oo+c]=Math.max(0,sum[c]*scale[c]+bias[c]);
  }
}

// The initial 3x3 convolution has one input channel. Subsequent spatial
// layers are depthwise with multiplier 1. SAME pads only bottom/right
// for stride 2 and both sides for stride 1.
function spatial(src,out,h,w,n,m,stride,k,scale,bias,sum) {
  const pad=stride===2?0:1;
  let dst=0;
  for(let y=0;y<h;y+=stride){
    const iy=y-pad, ky0=Math.max(0,-iy), ky1=Math.min(3,h-iy);
    for(let x=0;x<w;x+=stride){
      const ix=x-pad,kx0=Math.max(0,-ix),kx1=Math.min(3,w-ix);
      sum.fill(0,0,m);
      for(let dy=ky0;dy<ky1;dy++)for(let dx=kx0;dx<kx1;dx++){
        const of=((iy+dy)*w+ix+dx)*n, wt=(3*dy+dx)*m;
        if(n===1){
          const val=src[of];
          for(let c=0;c<m;c++)sum[c]+=val*k[wt+c];
        } else {
          for(let c=0;c<m;c++)sum[c]+=src[of+c]*k[wt+c];
        }
      }
      for(let c=0;c<m;c++)out[dst++]=Math.max(0,sum[c]*scale[c]+bias[c]);
    }
  }
}

function linear(x,weights,bias,result,relu){
  const n=x.length;
  for(let i=0;i<bias.length;i++){
    let dot=0;
    for(let j=0,t=i*n;j<n;j+=4,t+=4){
      dot+=x[j]*weights[t]+x[j+1]*weights[t+1]+x[j+2]*weights[t+2]+x[j+3]*weights[t+3];
    }
    result[i]=relu?Math.max(0,dot+bias[i]):dot+bias[i];
  }
}

export function createModel(buffer){
  if(buffer.byteLength!==manifest.length)throw Error('Balans+Fon model ölçüsü uyğun gəlmir.');
  const data=buffer instanceof ArrayBuffer?new Float32Array(buffer):
      new Float32Array(buffer.buffer,buffer.byteOffset,buffer.byteLength/4);
  let cursor=0;
  const take=n=>data.subarray(cursor,cursor+=n);
  const layers=manifest.layers.map(([kind,n,m,stride])=>{
    const k=take(kind==='p'?n*m:9*m);
    const beta=take(m),mean=take(m),variance=take(m);
    const scale=new Float64Array(m),bias=new Float64Array(m);
    for(let i=0;i<m;i++){
      scale[i]=1/Math.sqrt(variance[i]+.0001);
      bias[i]=beta[i]-mean[i]*scale[i];
    }
    return {kind,n,m,stride,k,scale,bias};
  });
  const heads=manifest.seeds.map(()=>[take(256*1024),take(256),take(5*256),take(5)]);
  if(cursor!==data.length)throw Error('Model tam oxunmadı.');
  const a=new Float32Array(48*32*64),b=new Float32Array(a.length),sum=new Float64Array(1024);
  function embed(patch){
    if(patch.length!==6144)throw Error('96 × 64 log-mel gözlənilir.');
    let h=96,w=64,src=patch,dst=a;
    for(const layer of layers){
      const {kind,n,m,stride,k,scale,bias}=layer;
      if(kind==='p')pointwise(src,dst,h*w,n,m,k,scale,bias,sum);
      else spatial(src,dst,h,w,n,m,stride,k,scale,bias,sum);
      h/=stride;w/=stride;
      src=dst;dst=dst===a?b:a;
    }
    const out=new Float32Array(1024);
    const count=h*w;
    for(let i=0;i<1024;i++){
      let acc=0;
      for(let j=0;j<count;j++)acc+=src[1024*j+i];
      out[i]=acc/count;
    }
    return out;
  }
  function predict(embeddings){
    if(embeddings.length!==3||embeddings.some(e=>e.length!==1024))throw Error('Üç tam YAMNet vektoru tələb olunur.');
    const [x,y,z]=embeddings,mean=new Float32Array(1024);
    for(let i=0;i<1024;i++){
      mean[i]=(x[i]+y[i]+z[i])/3;
    }
    const hidden=new Float32Array(256),logits=new Float32Array(5),scores=new Float64Array(5);
    for(const [w1,b1,w2,b2] of heads){
      linear(mean,w1,b1,hidden,true);
      linear(hidden,w2,b2,logits,false);
      const max=Math.max(...logits);
      let norm=0;
      for(let j=0;j<5;j++)norm+=Math.exp(logits[j]-max);
      const weight=1/(heads.length*norm);
      for(let j=0;j<5;j++)scores[j]+=Math.exp(logits[j]-max)*weight;
    }
    return scores;
  }
  return {embed,predict};
}

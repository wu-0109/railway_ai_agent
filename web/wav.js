function resampleTo16k(samples,inputRate){
  const targetRate=16000;
  if(inputRate===targetRate)return samples;
  const length=Math.round(samples.length*targetRate/inputRate);
  const output=new Float32Array(length);
  for(let i=0;i<length;i++){
    const position=i*inputRate/targetRate;
    const a=Math.floor(position), b=Math.min(a+1,samples.length-1);
    const t=position-a;
    output[i]=(samples[a]||0)*(1-t)+(samples[b]||0)*t;
  }
  return output;
}
function createWave(samples,sampleRate){
  const n=samples.length;
  const buf=new ArrayBuffer(44+n*2);
  const view=new DataView(buf);
  function s(offset,str){for(let i=0;i<str.length;i++)view.setUint8(offset+i,str.charCodeAt(i))}
  s(0,'RIFF');view.setUint32(4,36+n*2,true);s(8,'WAVE');s(12,'fmt ');
  view.setUint32(16,16,true);view.setUint16(20,1,true);view.setUint16(22,1,true);
  view.setUint32(24,sampleRate,true);view.setUint32(28,sampleRate*2,true);
  view.setUint16(32,2,true);view.setUint16(34,16,true);
  s(36,'data');view.setUint32(40,n*2,true);
  for(let i=0;i<n;i++){
    const x=Math.max(-1,Math.min(1,samples[i]));
    view.setInt16(44+i*2,x<0?x*32768:x*32767,true);
  }
  return new Blob([buf],{type:'audio/wav'});
}


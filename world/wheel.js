// Tyre hiss and the hub ratchet are mechanical noise. One two-second sample
// contains an integer number of revolutions to avoid a click at the seam.
globalThis.worldRolling=function(pose){
  const speed=pose.mode==="bike"?Math.abs(pose.speed):0;
  return {gain:.18*Math.min(1,speed/4),rate:Math.max(.16,Math.min(2,speed/5.25))};
};
globalThis.worldTyre=function(rate){
  const samples=new Float32Array(2*rate);
  let seed=90314,hiss=0,last=0;
  for(let i=0;i<samples.length;i++){
    seed=(Math.imul(seed,1664525)+1013904223)>>>0;
    const n=seed/2147483648-1,t=i/rate;
    hiss+=.23*(n-hiss);
    const tick=Math.exp(-620*(t%(1/45)));
    const rough=.82+.17*Math.cos(5*Math.PI*t);
    samples[i]=.32*rough*hiss+tick*(n-last)*.24;
    last=n;
  }
  return samples;
};
globalThis.worldWheel=function(context){
  const voice=context.createBufferSource(),gain=context.createGain(),filter=context.createBiquadFilter();
  const pcm=worldTyre(context.sampleRate);
  voice.buffer=context.createBuffer(1,pcm.length,context.sampleRate);
  voice.buffer.copyToChannel(pcm,0);voice.loop=true;
  filter.type="lowpass";filter.frequency.value=7400;
  gain.gain.value=0;
  voice.connect(filter).connect(gain).connect(context.destination);
  voice.start();
  return (pose,at=context.currentTime)=>{
    const roll=worldRolling(pose);
    gain.gain.setTargetAtTime(roll.gain,at,.08);
    voice.playbackRate.setTargetAtTime(roll.rate,at,.055);
  };
};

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
// Two blade passages per revolution, with a low engine pulse and filtered
// air noise. Two seconds holds a whole number of turns at the base speed.
globalThis.worldPropeller=function(p){
  const flight=p.mode==="fly"&&p.flight;
  const speed=flight?Math.max(0,p.speed):0;
  const power=Math.min(1,speed/100);
  return {gain:Math.min(1,speed/13)*(.091+.087*power),
    rate:.78+.43*power+(flight?.pitch||0)*.24};
};
globalThis.worldRotorLoop=function(rate){
  const pcm=new Float32Array(2*rate),tau=2*Math.PI;
  let noise=0,seed=182;
  for(let i=0;i<pcm.length;i++){
    const t=i/rate,shaft=tau*38*t+.16*Math.sin(tau*2.5*t)+.079*Math.sin(tau*9*t);
    const blades=2*shaft,air=Math.sin(blades);
    seed=(Math.imul(seed,1664525)+1013904223)>>>0;
    noise+=.16*(seed/2147483648-1-noise);
    const fade=Math.min(1,i*.002,(pcm.length-i)*.002);
    pcm[i]=.14*Math.sin(shaft)+.25*air+.125*Math.sin(2*blades+.74)+
      .073*Math.sin(3*blades+.51)+noise*(.36+.19*air)*fade;
  }
  return pcm;
};
// The town car shifts over a short speed band so holding the accelerator
// near the change point can't switch rapidly between two engine pitches.
globalThis.worldMotor=function(p){
  const speed=p.mode==="drive"?Math.min(24,Math.abs(p.speed)):0;
  const shift=at=>Math.min(1,Math.max(0,(speed-at)/1.5));
  const gearing=.182-.079*shift(6)-.036*shift(12);
  return {gain:Math.min(1,speed/3)*(.105+.0032*speed)*(p.driving?.braking ? .52 : 1),
    rate:.53+speed*gearing};
};
globalThis.worldMotorLoop=function(rate){
  const pcm=new Float32Array(2*rate),tau=2*Math.PI;
  let seed=1057,induction=0;
  for(let i=0;i<pcm.length;i++){
    // Four cylinders at 1,680 rpm. Vary successive exhaust pulses and
    // soften the intake noise at both ends of this two-second loop.
    const t=i/rate,shaft=tau*28*t+.17*Math.sin(tau*1.5*t)+.06*Math.sin(tau*6*t);
    const fire=2*shaft,pressure=.9+.07*Math.sin(shaft*.5)+.03*Math.sin(shaft);
    seed=(Math.imul(seed,1664525)+1013904223)>>>0;
    induction+=.17*(seed/2147483648-1-induction);
    const air=induction*Math.min(1,i/360,(pcm.length-i)/360);
    pcm[i]=pressure*(.23*Math.sin(fire)+.12*Math.sin(2*fire+.4)+
      .074*Math.sin(3*fire+.84)+.04*Math.sin(5*fire)+.047*Math.sin(shaft))+
      air*(.25+.13*Math.cos(fire));
  }
  return pcm;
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
  function engine(loop,settings,smoothing){
    const player=context.createBufferSource(),level=context.createGain();
    const samples=loop(context.sampleRate);
    player.buffer=context.createBuffer(1,samples.length,context.sampleRate);
    player.buffer.copyToChannel(samples,0);
    player.loop=true;
    level.gain.value=0;
    player.connect(level).connect(context.destination);
    player.start();
    return (p,at)=>{
      const {gain,rate}=settings(p);
      level.gain.setTargetAtTime(gain,at,smoothing);
      player.playbackRate.setTargetAtTime(rate,at,smoothing);
    };
  }
  const rotor=engine(worldRotorLoop,worldPropeller,.14);
  const car=engine(worldMotorLoop,worldMotor,.09);
  return (pose,at=context.currentTime)=>{
    const roll=worldRolling(pose);
    gain.gain.setTargetAtTime(roll.gain,at,.08);
    voice.playbackRate.setTargetAtTime(roll.rate,at,.055);
    rotor(pose,at);
    car(pose,at);
  };
};

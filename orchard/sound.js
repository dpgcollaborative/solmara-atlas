// The listener looks down -Z at zero yaw. Pan is the projection onto
// the listener's right, softened at arm's length so walking through a
// moving model doesn't flip the sound from one ear to the other.
globalThis.orchardMix=function(listener,sources){
  const rightX=Math.cos(listener.yaw),rightZ=Math.sin(listener.yaw);
  function place(source,scale,range){
    const dx=source.x-listener.x,dz=source.z-listener.z;
    const d=Math.hypot(dx,dz),r=Math.hypot(d,1.3);
    const pan=.86*(dx*rightX+dz*rightZ)/r;
    const gain=Math.max(0,1-(d/range)**2)**2/(1+(d/scale)**2)**.78;
    return {gain,pan,d,radial:(dx*(source.vx||0)+dz*(source.vz||0))/r};
  }
  function voices(source){
    const {gain,pan,d}=place(source,7.6,31);
    // Keep the rise and fall of the murmur, even standing beside a speaker.
    return {gain:.93*gain,pan,rate:1,cutoff:490+610/(1+d/18)};
  }
  const {gain,pan,d,radial}=place(sources.motor,8.1,79);
  const throttle=Math.min(1,sources.motor.speed/5.1);
  const rate=(.7+.3*throttle)*343/(343+radial);
  return {
    motor:{gain:gain*(.88+.52*throttle),pan,rate,cutoff:680+6700/(1+d/12)},
    family:voices(sources.family),
    neighbours:voices(sources.neighbours)
  };
};

// The walk and the film use the same signal path. Decode the embedded
// loops only after a gesture in the walk, or on an offline film clock.
globalThis.orchardSound=async function(context){
  const master=context.createGain();
  master.connect(context.destination);
  const tracks=await Promise.all(Object.entries(orchardClips).map(async([name,uri])=>{
    const bytes=Uint8Array.from(atob(uri.split(",")[1]),c=>c.charCodeAt(0));
    const buffer=await context.decodeAudioData(bytes.buffer);
    const player=context.createBufferSource(),tone=context.createBiquadFilter();
    const pan=context.createStereoPanner(),level=context.createGain();
    player.buffer=buffer;
    player.loop=true;
    level.gain.value=0;
    tone.type="lowpass";
    tone.Q.value=-3;
    player.connect(tone).connect(pan).connect(level).connect(master);
    // Let the natural rise in throttle fall in the tracking shot.
    player.start(0,name==="motor"?3.8:0);
    return {name,player,tone,pan,level};
  }));
  function update(pose,sources,at=context.currentTime){
    const mix=orchardMix(pose,sources);
    for(const {name,player,tone,pan,level} of tracks){
      const params=mix[name];
      level.gain.setTargetAtTime(params.gain,at,.065);
      pan.pan.setTargetAtTime(params.pan,at,.045);
      tone.frequency.setTargetAtTime(params.cutoff,at,.07);
      if(name==="motor")player.playbackRate.setTargetAtTime(params.rate,at,.06);
    }
  }
  return {update};
};

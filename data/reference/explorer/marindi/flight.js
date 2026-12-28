// Shape-preserving cubic interpolation avoids overshooting the ground or a
// doorway even where the speed changes by several orders of magnitude.
globalThis.MarindiFlight=function() {
  const keys=[
    // seconds, eye x y z, aim x y z, vertical field of view in degrees
    [ 0,-4080,2520,3910, -690,255,-910, 49],
    [ 4,-3140,1790,2460, -730,45,-600, 46],
    [ 7,-2120, 960,1030, -725,5,-175, 46],
    [10,-1060, 478, 658, -310,0,-28, 48],
    [13,-411,  214, 432,  -84,0,90, 50],
    [16,-144,   94, 247,   -6,4,0, 51],
    [19,-39,    39, 114,    1,4,0, 52],
    [22,-5.7, 13.8,  61,    0,4.7,8, 52],
    [24, -2.7,   6,  40,    0,4.8,13, 54],
    [26, -.4,  2.8,  27,    0,3.8,13, 56],
    [28, .12, 1.94,  17,    0,2.1,2, 55],
    [31, .75, 1.78,  7.7,   0,1.95,-7, 52],
    [34, .42, 1.65,  .6,   -.1,1.72,-9, 48],
    [37,-.29, 1.56, -3.8,   0,1.54,-9.6, 44],
    [40,-.12, 1.58, -5.25,  0,1.50,-9.75, 42],
    [43, .03, 1.58, -5.65,  0,1.53,-9.76, 41]
  ];
  const chapters=[
    {time:0,title:"A morning in Marindi",place:"Solmara"},
    {time:4.5,title:"Lake Indara",place:"Marindi Valley"},
    {time:11.5,title:"The north bank",place:"River Road"},
    {time:19.5,title:"Market Square",place:"Marindi"},
    {time:28,title:"Inside the hall",place:"Marindi Market Hall"},
    {time:36,title:"Elvessa Corgan",place:"Stall 12 · Corgan Produce"}
  ];
  const duration=keys.at(-1)[0];
  const tangent=keys.map((p,i)=>p.map((v,k)=>{
    if(!i || i===keys.length-1) return 0;
    const a=keys[i-1], b=keys[i+1];
    const l=(v-a[k])/(p[0]-a[0]),r=(b[k]-v)/(b[0]-p[0]);
    return l*r>0?2*l*r/(l+r):0;
  }));
  function at(time,aspect=16/9) {
    const t=Math.max(0,Math.min(time,duration));
    const i=keys.findIndex((p,j)=>j>0&&p[0]>=t);
    const a=keys[i-1],b=keys[i],dt=b[0]-a[0],u=(t-a[0])/dt;
    const v=a.map((val,k)=>val+(b[k]-val)*u*u*(3-2*u)+
      dt*u*(1-u)*((1-u)*tangent[i-1][k]-u*tangent[i][k]));
    const eye=v.slice(1,4);
    const portrait=Math.min(1,Math.max(0,1-aspect/1.26));
    const inside=Math.max(0,Math.min(1,(t-23)/6));
    const fov=v[7]+portrait*(35+20*inside*inside*(3-2*inside));
    const settle=Math.max(0,Math.min(1,(t-32)/9));
    eye[2]+=Math.max(0,1.03-aspect)*3.75*settle*settle*(3-2*settle);
    return {eye,look:v.slice(4,7),fov,chapter:chapters.findLastIndex(c=>t>=c.time)};
  }
  return {at,chapters,duration};
};

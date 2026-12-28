// Traffic faces +Z. One shared, feathered patch follows each vehicle since
// the town's shadow map only records fixed objects.
globalThis.MarindiVehicle = (() => {
  const patch = new THREE.PlaneGeometry(1,1,6,6).rotateX(-Math.PI/2);
  const position = patch.attributes.position, rgba = [];
  for (let i=0; i<position.count; i++) {
    const x = 2*position.getX(i), z = 2*position.getZ(i);
    const alpha = Math.max(0, 1-x**4-z**4);
    rgba.push(1,1,1,alpha);
  }
  patch.setAttribute("color", new THREE.Float32BufferAttribute(rgba,4));
  const shade = new THREE.MeshBasicMaterial({
    color:"#392c22", vertexColors:true, transparent:true, opacity:.58,
    depthWrite:false, polygonOffset:true, polygonOffsetFactor:-1, polygonOffsetUnits:-2
  });

  return function (kit, {kind = "car", paint = "#e46a34"} = {}) {
    const model = new THREE.Group();
    model.name = kind;
    const bus = kind === "bus", van = kind === "van", sides = [-1,1];
    const w = bus ? 1.18 : van ? 1.033 : .939;
    const d = bus ? 4.68 : van ? 2.346 : 2.131;
    const r = bus ? .493 : van ? .382 : .345;
    const glass = "#234250", trim = "#fff1c8", dark = "#23272e", teal = "#176a61";
    const box = (...args) => kit.box(model,...args);

    // Clipped corners and raked glass give each silhouette a distinct profile.
    function band(color, lower, upper) {
      function outline([y, half, back, front, cut]) {
        return [[-half+cut,y,back],[half-cut,y,back],[half,y,back+cut],[half,y,front-cut],
          [half-cut,y,front],[-half+cut,y,front],[-half,y,front-cut],[-half,y,back+cut]];
      }
      const a = outline(lower), b = outline(upper), points = [];
      for (let i=0; i<8; i++) {
        const j = (i+1)%8;
        points.push(a[i], b[i], a[j], b[i], b[j], a[j]);
      }
      for (let i=1; i<7; i++) points.push(b[0], b[i+1], b[i]);
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute("position",new THREE.Float32BufferAttribute(points.flat(),3));
      geometry.computeVertexNormals();
      kit.mesh(model,color,geometry);
    }

    const belt = bus ? 1.424 : van ? 1.234 : 1.013;
    box(dark, 0,r+.069,0,2*w-.33,.251,2*d-.343);
    band(paint, [r*.82,w-.086,-d+.044,d-.044,.174], [belt,w,-d,d,.213]);
    box(trim, 0,belt-.16,0,2*w+.018,.081,2*d-.336);
    for (const s of sides) {
      box("#bbbbb0", 0,r+.097,s*d,2*w-.227,.151,.149);
      for (const side of sides) {
        box(s>0 ? "#fff3c6" : "#b0201f", side*(w-.359),belt-.272,s*d,.339,.174,.071);
        const z = s*d*.629;
        kit.cylinder(model,dark,side*(w-.096),r,z,r,r,.313,8).rotation.z = Math.PI/2;
        kit.cylinder(model,trim,side*(w+.069),r,z,.531*r,.531*r,.046,6).rotation.z = Math.PI/2;
      }
    }
    box(dark, 0,belt-.288,d,.811,.136,.06);

    if (bus) {
      const upper = [2.67,w-.038,-d+.056,d-.241,.221];
      band(glass, [belt,w-.02,-d+.026,d-.049,.182], upper);
      band(trim, upper, [2.847,w-.074,-d+.085,d-.294,.312]);
      band(paint, [2.847,w-.074,-d+.085,d-.294,.312], [2.96,w-.204,-d+.221,d-.469,.27]);
      for (let j=-4; j<=4; j++) box(trim,0,2.027,j*1.013,2*w-.026,1.256,.112);
      for (const s of sides) {
        kit.beam(model,trim,[s*(w-.18),belt,d-.047],[s*(w-.242),2.691,d-.238],.132);
        box(teal,s*.822,3.126,-.812,.107,.319,5.585);
        box(teal,0,3.126,-.812+s*2.733,1.673,.319,.126);
      }
      kit.beam(model,trim,[0,belt,d-.043],[0,2.672,d-.231],.079);
      // The racks and strapped bags remain visible from the valley approach.
      box(teal, 0,3.021,-.812,1.68,.17,5.465);
      for (const [z,color,h] of [[-2.67,"#f7b236",.596],[-1.222,"#d35739",.744],[.235,"#51ac9b",.473]]) {
        box(color,0,3.096+h/2,z,1.483,h,1.251);
        for (const s of sides) box(trim,.385*s,3.096+h/2,z,.085,h+.022,1.271);
      }
      box(trim,0,3.021,3.119,1.313,.156,1.073);
    } else if (van) {
      const upper = [2.112,w-.09,-d+.024,d-.462,.159];
      band(glass,[belt,w-.012,-d+.012,d-.116,.165],upper);
      band(trim,upper,[2.352,w-.235,-d+.158,d-.569,.236]);
      band(paint,[belt,w,-d,.572,.106],[2.116,w-.068,-d,.465,.101]);
      box(trim,0,1.674,-d-.009,.043,.844,.021);
      for (const s of sides) {
        box(teal,s*(w-.009),1.418,-.896,.035,.201,2.669);
        kit.beam(model,trim,[s*(w-.12),belt,d-.135],[s*(w-.201),2.124,d-.476],.133);
      }
      for (let j=-1; j<=1; j++) box("#e3ca9e",j*.442,2.37,-.59,.097,.067,2.787);
    } else {
      const upper = [1.579,w-.203,-1.082,.616,.156];
      band(glass,[belt,w-.065,-1.59,1.126,.196],upper);
      band(paint,upper,[1.681,w-.252,-1.025,.554,.207]);
      for (const s of sides) {
        kit.beam(model,trim,[s*(w-.07),belt,-.191],[s*(w-.213),1.585,-.191],.081);
        kit.beam(model,paint,[s*(w-.206),belt,1.111],[s*(w-.329),1.586,.612],.085);
        kit.beam(model,paint,[s*(w-.206),belt,-1.56],[s*(w-.329),1.586,-1.064],.126);
      }
    }

    kit.finish(model);
    for (const part of model.children) part.castShadow = false;
    kit.mesh(model,shade,patch,0,.041,0).scale.set(2*w+.229,1,2*d+.49);
    return model;
  };
})();

globalThis.carrowenJourneys = function (season, access) {
  // Seasonal speeds in km/h from the atlas travel profile, including ferry FR-02.
  const { trail, road, boat } = {
    dry: { trail: 3, road: 4, boat: 27 },
    rainy: { trail: 2, road: 3, boat: 20 },
  }[season];

  function journey(origin, mode) {
    const id = `${origin}/hospital/${season}/${mode}`;
    const data=globalThis.solmara;
    const schedule=(!access && data.comparison?.travel) || data.travel;
    const route = schedule.routes.features.find(f => f.properties.travelId === id);
    const { settlementName: name, distanceKm, minutes, ferryWaitMinutes } = route.properties;
    const original = route.geometry.coordinates;
    // Current routes include the fitted vertices and exact model minutes.
    // Re-fitting them would change the path and double-count its detours.
    const timings=route.properties.segmentMinutes;
    const adapt=access && !timings;
    const points = adapt ? [original[0]] : original;
    const [first,endSail]=route.properties.sailing ?? [1,original.length-2];
    const landings = [original[first],original[endSail]];
    const wait = ferryWaitMinutes ?? 0;
    let length = 0;
    let movingTime = 0;
    const segments = original.slice(1).flatMap((end, i) => {
      const start = original[i];
      // Local distances in kilometres near Carrowen, 10.5 degrees south.
      const east = (end[0] - start[0]) * 109.45;
      const north = (end[1] - start[1]) * 110.61;
      const distance = Math.hypot(east, north);
      // Pyr has one walking segment at either end. Orvan joins a local road last.
      const last = i === original.length - 2;
      const sailing = mode === "ferry" && i >= first && i < endSail;
      const speed = sailing ? boat : mode === "foot" && last ? road : trail;
      const duration = timings ? timings[i] : distance / speed * 60;
      // Keep time at every authored waypoint. Distribute that leg's duration
      // along the fitted path, including any bends between those waypoints.
      const path=adapt && !sailing ? access.leg(start,end) : [start,end];
      if (adapt) points.push(...path.slice(1));
      let total=0;
      const parts=path.slice(1).map((b,j)=>{
        const a=path[j];
        const dx=(b[0]-a[0])*109.45, dy=(b[1]-a[1])*110.61;
        const run=Math.hypot(dx,dy);
        total+=run;
        return {start:a,end:b,sailing,distance:run,heading:Math.atan2(dx,dy)};
      });
      for(const part of parts) {
        part.offset=length;
        part.departure=movingTime;
        part.duration=duration*(part.distance/total);
        length+=part.distance;
        movingTime+=part.duration;
      }
      return parts;
    });

    // Fit motion to the published whole-minute total, preserving the exact wait.
    const scale = (minutes - wait) / movingTime;
    let boarded=false;
    for (const segment of segments) {
      if (segment.sailing) boarded=true;
      segment.departure = segment.departure * scale + (boarded ? wait : 0);
      segment.duration *= scale;
    }

    function at(elapsedMinutes) {
      const time = Math.max(0, elapsedMinutes);
      if (time >= minutes) {
        return { position: points.at(-1), heading: segments.at(-1).heading, state: "arrived", progress: 1 };
      }
      const segment = segments.find(s => time < s.departure + s.duration) ?? segments.at(-1);
      const { start, end, heading, departure, duration, sailing } = segment;
      const fraction = Math.max(0, (time - departure) / duration);
      return {
        position: start.map((value, i) => value + (end[i] - value) * fraction),
        heading,
        state: time < departure ? "waiting" : sailing ? "sailing" : "walking",
        progress: (segment.offset + segment.distance * fraction) / length,
      };
    }

    return { name, mode, distanceKm:adapt?length:distanceKm, minutes, wait, points, landings, at };
  }

  return [journey("ST-0904", "foot"), journey("ST-0739", "ferry")];
};

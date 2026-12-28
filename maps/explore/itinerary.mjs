import { readAddressPlace } from "./local.mjs";

// A scene marker has no address. For a selectable pin, use the directory
// only to identify the door. Its precise position comes from the local plan.
function guide(chart, id, stops) {
  const { doors } = readAddressPlace(id);
  function entrance(key, label, prefer = [0, -1]) {
    const door = key.startsWith("D-") ? key : chart.sites.find((s) => s.place === id && s.id === key)?.door;
    const d = doors.find((d) => d.id === door);
    if (!d) throw Error(`Missing guide entrance ${key} in ${id}`);
    return { name: label ?? d.label, xy: [d.x, d.y], door, prefer };
  }
  return { id, stops: stops(entrance) };
}

export function readItineraries(chart) {
  return {
    eastmere: guide(chart, "ST-0012", (door) => [
      {
        title: "The working quay",
        text: "A freighter lies between two yellow cranes. Look north along the quay for a line of smaller boats.",
        xy: [393937, 8899774],
        span: 250,
        pins: [
          { name: "North crane", xy: [393916.96, 8899799.13], offset: [-78, -37] },
          { name: "Freighter", xy: [393947.88, 8899777.49], offset: [85, -34] },
        ],
      },
      {
        title: "New Gardens",
        text: "Even inland, the lane names recall the port. Follow the parallel rows of roofs from Wharf Lane past Vale and Tide to Sea Lane.",
        xy: [394630, 8898258],
        span: 425,
        pins: [door("D-0012-141738", null, [0, 1]), door("D-0012-139038", null, [0, 1])],
      },
      {
        title: "Across Island Road",
        text: "The ID centre and the civil registration office stand on opposite sides of Island Road. Their paths reach the road just 25 metres apart.",
        xy: [393476, 8899966],
        span: 295,
        pins: [door("ID-005", "ID centre"), door("PS-010", "Civil registration")],
      },
    ]),
    marindi: guide(chart, "ST-0516", (door) => [
      {
        title: "Market Square",
        text: "Rows of stalls fill the loop around the market hall. Two paths cut through to the south door and the ATM on the east wall.",
        xy: [301916.6, 8857228.2],
        span: 180,
        pins: [door("MK-001", "South door", [-1, 1]), door("AT-002", "East wall ATM", [1, -1])],
      },
      {
        title: "4 Orchard Lane",
        text: "Orchard Lane is a footpath here. From the door of number 4 it’s just 18 metres through the gate to School Lane.",
        xy: [301481, 8857406],
        span: 110,
        pins: [door("D-0516-10584", null, [-1, 1])],
      },
      {
        title: "Hospital Road",
        text: "Follow Civic Avenue north to Hospital Road. The hospital entrance is halfway between this junction and East Lane.",
        xy: [302452, 8858012],
        span: 385,
        pins: [
          door("HF-002", "District hospital"),
          { name: "Civic Avenue", xy: [302396.35, 8858059.63], offset: [-60, 42] },
        ],
      },
    ]),
    odrena: guide(chart, "ST-0692", (door) => [
      {
        title: "Water between the fields",
        text: "On the northern edge of Odrena, flooded plots lie beside green ones. Trace the narrow channels between their earthen banks.",
        xy: [296590, 8852850],
        span: 340,
        pins: [{ name: "Flooded plot", xy: [296539, 8852838] }],
      },
      {
        title: "The irrigation store",
        text: "The store sits well back from the Salvet coast road. Follow the path north for nearly 60 metres to reach the door.",
        xy: [296439, 8852072],
        span: 150,
        pins: [door("AG-002", "Irrigation store")],
      },
      {
        title: "The bend in the coast road",
        text: "The coast road turns north-east in the village centre. Compare the numbered address on Rain Terrace with Rose Ginger House across the bend.",
        xy: [296747, 8852034],
        span: 540,
        pins: [door("D-0692-15692"), door("D-0692-104092", null, [0, 1])],
      },
    ]),
    orvan: guide(chart, "ST-0904", (door) => [
      {
        title: "The western terraces",
        text: "On Orvan’s western slope, stone walls follow the curves of the hillside. Look for the narrow strips of planting between them.",
        xy: [384350, 8835570],
        span: 340,
        pins: [{ name: "Stone terraces", xy: [384363, 8835562] }],
      },
      {
        title: "Two Nutmeg houses",
        text: "In Meeting Green, the doors of Upper and Lower Nutmeg House are 38 metres apart. Both paths meet the same stretch of the Orvan trail.",
        xy: [384695, 8835605],
        span: 155,
        pins: [door("D-0904-100479", "Upper Nutmeg", [0, 1]), door("D-0904-100733", "Lower Nutmeg", [0, 1])],
      },
      {
        title: "The lower trail",
        text: "East Nutmeg House lies west of the trail. Across the trail a longer path angles south-east to Rose Breadfruit House.",
        xy: [384704, 8835342],
        span: 250,
        pins: [
          door("D-0904-100968", "East Nutmeg", [0, 1]),
          door("D-0904-100440", "Rose Breadfruit", [0, 1]),
        ],
      },
    ]),
  };
}

// The first cross-section of a lowland strip belongs to its first bed.
// Stages 0 and 1 carry water. Anchor the label there after planting so a
// regenerated panorama cannot label a dry nursery or a neighbouring yard.
export function bedAnchor(tile, centre) {
  let nearest,
    best = Infinity;
  for (const [phase, ring] of tile.fabric.fields.strips) {
    if (phase >= 2) continue;
    const xy = tile.origin.map(
      (v, k) => v + (ring[k] + ring[k + 2] + ring.at(-4 + k) + ring.at(-2 + k)) / 400
    );
    const dist = Math.hypot(xy[0] - centre[0], xy[1] - centre[1]);
    if (dist < best) {
      nearest = xy;
      best = dist;
    }
  }
  if (best > 90) throw Error("No suitable flooded bed in " + tile.id);
  return nearest;
}

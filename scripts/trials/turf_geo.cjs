// Public WGS84 GeoJSON only. No map service or location/device access.
const fs=require('node:fs'),area=require('/home/node/build/node_modules/@turf/area').default,
 distance=require('/home/node/build/node_modules/@turf/distance').default,
 inside=require('/home/node/build/node_modules/@turf/boolean-point-in-polygon').default;
const p=JSON.parse(fs.readFileSync('/input/payload.txt','utf8'));
function point(c){if(!Array.isArray(c)||c.length!==2||c.some(v=>!Number.isFinite(v))||Math.abs(c[0])>180||Math.abs(c[1])>90)throw Error('WGS84_POINT');return c;}
if(!Array.isArray(p.points)||p.points.length>100||!Array.isArray(p.polygon)||p.polygon.length>10)throw Error('GEOMETRY_BOUND');
let count=0;for(const ring of p.polygon){if(!Array.isArray(ring)||ring.length<4||ring.length>500)throw Error('RING_BOUND');ring.forEach(point);count+=ring.length;if(JSON.stringify(ring[0])!==JSON.stringify(ring.at(-1)))throw Error('CLOSED_RING_REQUIRED');}
if(count>1000)throw Error('VERTEX_BOUND');
const polygon={type:'Polygon',coordinates:p.polygon};
const result={area_square_metres:area(polygon),points:p.points.map(c=>({coordinates:point(c),inside_or_boundary:inside(c,polygon)})),scope:'WGS84 spherical area, great-circle distance, point membership with holes; input topology must be valid'};
if(p.distance){if(!Array.isArray(p.distance)||p.distance.length!==2)throw Error('DISTANCE_PAIR');result.distance_km=distance(point(p.distance[0]),point(p.distance[1]),{units:'kilometers'});}
fs.writeFileSync('/output/result.json',JSON.stringify(result));

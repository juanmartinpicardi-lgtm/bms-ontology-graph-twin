// The building's real sky (round 2, items 5-7): where the sun is for the building's place, date and local time, what
// the season does to the trees and the ground, and the weather now (weather.py, from Open-Meteo) drawn as clouds,
// rain, snow, fog and wet ground. Nothing here is data about the building: it is the setting it stands in.
import * as THREE from "three";

const RAD = Math.PI / 180;

/** The sun's elevation and azimuth (degrees; azimuth from north, clockwise) at a UTC instant, for a place. The NOAA
 *  solar calculator's formulas: good to a fraction of a degree, which is far more than a shadow needs. */
export function sunPosition(ms, lat, lng) {
  const jd = ms / 86400000 + 2440587.5, T = (jd - 2451545) / 36525;
  const L0 = ((280.46646 + T * (36000.76983 + T * .0003032)) % 360 + 360) % 360;
  const M = 357.52911 + T * (35999.05029 - .0001537 * T);
  const e = .016708634 - T * (.000042037 + .0000001267 * T);
  const C = Math.sin(M * RAD) * (1.914602 - T * (.004817 + .000014 * T)) + Math.sin(2 * M * RAD) * (.019993 - .000101 * T)
    + Math.sin(3 * M * RAD) * .000289;
  const omega = 125.04 - 1934.136 * T, lambda = L0 + C - .00569 - .00478 * Math.sin(omega * RAD);
  const eps = 23 + (26 + (21.448 - T * (46.815 + T * (.00059 - T * .001813))) / 60) / 60 + .00256 * Math.cos(omega * RAD);
  const decl = Math.asin(Math.sin(eps * RAD) * Math.sin(lambda * RAD));
  const y = Math.tan(eps * RAD / 2) ** 2;
  const eqTime = 4 / RAD * (y * Math.sin(2 * L0 * RAD) - 2 * e * Math.sin(M * RAD) + 4 * e * y * Math.sin(M * RAD) * Math.cos(2 * L0 * RAD)
    - .5 * y * y * Math.sin(4 * L0 * RAD) - 1.25 * e * e * Math.sin(2 * M * RAD));
  const d = new Date(ms), minutes = d.getUTCHours() * 60 + d.getUTCMinutes() + d.getUTCSeconds() / 60;
  const tst = ((minutes + eqTime + 4 * lng) % 1440 + 1440) % 1440;
  const ha = (tst / 4 < 0 ? tst / 4 + 180 : tst / 4 - 180) * RAD, la = lat * RAD;
  const cosZ = Math.min(1, Math.max(-1, Math.sin(la) * Math.sin(decl) + Math.cos(la) * Math.cos(decl) * Math.cos(ha)));
  const elev = 90 - Math.acos(cosZ) / RAD;
  const az = (Math.atan2(Math.sin(ha), Math.cos(ha) * Math.sin(la) - Math.tan(decl) * Math.cos(la)) / RAD + 180 + 360) % 360;
  return { elev, az };
}

/** Day of the year (0-365) of a "YYYY-MM-DD" date, shifted half a year in the south so seasons line up. */
function seasonDay(date, lat) {
  const [y, m, d] = date.split("-").map(Number);
  const doy = (Date.UTC(y, m - 1, d) - Date.UTC(y, 0, 1)) / 86400000;
  return lat < 0 ? (doy + 182) % 365 : doy;
}

export const SEASON_WORDS = { winter: "Winter", spring: "Spring", summer: "Summer", autumn: "Autumn" };

/**
 * What the season does on `date` at latitude `lat`: the season's name, the state of the deciduous trees
 * (`phase` bare / bud / summer / turn / fall and how far into it, `k`), and snow on the ground (0-1) when the place's
 * climate gets snow (weather.py climate) and it is the heart of winter. The tropics keep their leaves all year.
 * With no date (the Season toggle off) it is a summer's day.
 */
export function seasonState(date, lat, climate) {
  if (!date) return { name: "summer", phase: "summer", k: 0, snow: 0, off: true };
  const t = seasonDay(date, lat), m = ((+date.slice(5, 7) - 1) + (lat < 0 ? 6 : 0)) % 12;  // 0 = northern January
  const name = m < 2 || m === 11 ? "winter" : m < 5 ? "spring" : m < 8 ? "summer" : "autumn";
  if (Math.abs(lat) < 23.5) return { name: "summer", phase: "summer", k: 0, snow: 0, tropics: true };
  const mild = Math.abs(lat) < 33;  // subtropics: a little colour in autumn, no bare winter
  let phase = "summer", k = 0;
  if (t < 72 || t >= 334) phase = mild ? "summer" : "bare";
  else if (t < 125) { phase = "bud"; k = (t - 72) / 53; }
  else if (t < 250) phase = "summer";
  else if (t < 300) { phase = "turn"; k = (t - 250) / 50 * (mild ? .5 : 1); }
  else { phase = mild ? "turn" : "fall"; k = mild ? .5 : (t - 300) / 34; }
  const snowy = !!climate?.snowy, heavy = (climate?.snow_days ?? 0) >= 15;
  // snow lies from mid December to the end of February where winters bring it (from late November into March
  // where they bring a lot)
  const snow = snowy && (heavy ? (t >= 325 || t < 75) : (t >= 345 || t < 59)) ? 1 : 0;
  return { name, phase, k, snow };
}

/** The weather now as the twin draws it: 0-1 amounts for cloud, rain, snowfall, fog and storm; null without weather. */
export function weatherState(w) {
  if (!w) return null;
  const kind = w.kind;
  const rain = kind === "rain" || kind === "storm" ? Math.max(.25, Math.min(1, (w.rain_mm || w.precip_mm || 0) / 4)) : 0;
  const snow = kind === "snow" ? Math.max(.25, Math.min(1, (w.snow_cm || 0) / 1.5)) : 0;
  const cloud = Math.max(w.cloud ?? 0, kind === "overcast" || rain || snow ? .85 : kind === "cloudy" ? .5 : 0);
  return { cloud, rain, snow, fog: kind === "fog" ? 1 : 0, storm: kind === "storm" ? 1 : 0,
    lying: (w.snow_depth_m || 0) > .005 ? Math.min(1, .5 + (w.snow_depth_m || 0) * 10) : 0,
    wind: (w.wind_kmh || 0) / 3.6, windDir: (w.wind_dir || 0) * RAD };
}

function cloudTexture() {
  const c = document.createElement("canvas"); c.width = c.height = 512; const g = c.getContext("2d");
  for (let i = 0; i < 140; i++) {
    const x = Math.random() * 512, y = Math.random() * 512, r = 30 + Math.random() * 90;
    for (const [dx, dy] of [[0, 0], [512, 0], [-512, 0], [0, 512], [0, -512]]) {  // wrap, so the tiles meet
      const grd = g.createRadialGradient(x + dx, y + dy, 0, x + dx, y + dy, r);
      grd.addColorStop(0, "rgba(255,255,255,.55)"); grd.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = grd; g.beginPath(); g.arc(x + dx, y + dy, r, 0, 7); g.fill();
    }
  }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(3, 3); return t;
}
function flakeTexture() {
  const c = document.createElement("canvas"); c.width = c.height = 32; const g = c.getContext("2d");
  const grd = g.createRadialGradient(16, 16, 0, 16, 16, 16); grd.addColorStop(0, "rgba(255,255,255,1)"); grd.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = grd; g.fillRect(0, 0, 32, 32); return new THREE.CanvasTexture(c);
}

const RAIN = 9000, SNOW = 7000, BOX = 160, TOP = 90;

/** Clouds, rain and snow around the camera. `set(state, night)` with weatherState's amounts; `tick(dt, centre)`. */
export function createWeather(scene) {
  const group = new THREE.Group(); group.name = "weather"; scene.add(group);
  const cloudMat = new THREE.MeshBasicMaterial({ map: cloudTexture(), transparent: true, opacity: 0, depthWrite: false, fog: true });
  const clouds = new THREE.Mesh(new THREE.PlaneGeometry(3200, 3200), cloudMat);
  clouds.rotation.x = Math.PI / 2; clouds.position.y = 300; clouds.renderOrder = -1; group.add(clouds);

  const rp = new Float32Array(RAIN * 6), rs = new Float32Array(RAIN);
  for (let i = 0; i < RAIN; i++) {
    const x = (Math.random() - .5) * BOX, y = Math.random() * TOP, z = (Math.random() - .5) * BOX;
    rp.set([x, y, z, x, y + 1, z], i * 6); rs[i] = 16 + Math.random() * 6;
  }
  const rainGeo = new THREE.BufferGeometry(); rainGeo.setAttribute("position", new THREE.BufferAttribute(rp, 3));
  const rain = new THREE.LineSegments(rainGeo, new THREE.LineBasicMaterial({ color: 0xb8c6d4, transparent: true, opacity: .45, depthWrite: false }));
  rain.frustumCulled = false; group.add(rain);

  const sp = new Float32Array(SNOW * 3), sv = new Float32Array(SNOW);
  for (let i = 0; i < SNOW; i++) { sp.set([(Math.random() - .5) * BOX, Math.random() * TOP, (Math.random() - .5) * BOX], i * 3); sv[i] = Math.random() * 6; }
  const snowGeo = new THREE.BufferGeometry(); snowGeo.setAttribute("position", new THREE.BufferAttribute(sp, 3));
  const snow = new THREE.Points(snowGeo, new THREE.PointsMaterial({ size: .45, map: flakeTexture(), transparent: true, depthWrite: false, color: 0xffffff }));
  snow.frustumCulled = false; group.add(snow);

  let W = null, t = 0;
  const centre = new THREE.Vector3();
  function set(w, night) {
    W = w;
    const on = !!w;
    cloudMat.opacity = on ? Math.min(.92, w.cloud * 1.05) : 0;
    cloudMat.color.setScalar(night ? .1 : on ? 1 - .38 * Math.max(0, w.cloud - .4) - .2 * w.storm : 1);
    clouds.visible = on && w.cloud > .05;
    rain.visible = on && w.rain > 0; rainGeo.setDrawRange(0, Math.round(RAIN * (w?.rain || 0)) * 2);
    snow.visible = on && w.snow > 0; snowGeo.setDrawRange(0, Math.round(SNOW * (w?.snow || 0)));
    rain.material.color.setScalar(night ? .35 : .75);
  }
  function tick(dt, at) {
    if (!W || !group.visible) return;
    t += dt; centre.copy(at);
    const wx = Math.sin(W.windDir) * W.wind, wz = -Math.cos(W.windDir) * W.wind;  // wind blows from windDir
    clouds.position.x = at.x; clouds.position.z = at.z;
    cloudMat.map.offset.x -= dt * wx * .00002; cloudMat.map.offset.y += dt * wz * .00002;
    if (rain.visible) {
      const p = rainGeo.attributes.position.array, n = rainGeo.drawRange.count / 2, vx = wx * .8, vz = wz * .8;
      for (let i = 0; i < n; i++) {
        const o = i * 6; let x = p[o] + vx * dt, y = p[o + 1] - rs[i] * dt, z = p[o + 2] + vz * dt;
        if (y < 0) { y += TOP; x = centre.x + (Math.random() - .5) * BOX; z = centre.z + (Math.random() - .5) * BOX; }
        const k = 1.1 / rs[i];  // the streak trails the drop, along its path
        p[o] = x; p[o + 1] = y; p[o + 2] = z; p[o + 3] = x - vx * k; p[o + 4] = y + 1.1; p[o + 5] = z - vz * k;
      }
      rainGeo.attributes.position.needsUpdate = true;
    }
    if (snow.visible) {
      const p = snowGeo.attributes.position.array, n = snowGeo.drawRange.count;
      for (let i = 0; i < n; i++) {
        const o = i * 3; p[o + 1] -= (1 + sv[i] * .12) * dt;
        p[o] += (Math.sin(t * .7 + sv[i]) * .5 + wx * .25) * dt; p[o + 2] += (Math.cos(t * .5 + sv[i]) * .5 + wz * .25) * dt;
        if (p[o + 1] < 0) { p[o + 1] += TOP; p[o] = centre.x + (Math.random() - .5) * BOX; p[o + 2] = centre.z + (Math.random() - .5) * BOX; }
      }
      snowGeo.attributes.position.needsUpdate = true;
    }
  }
  // the particles start around the origin; the first tick moves each one into the box around the camera as it falls
  return { group, set, tick };
}

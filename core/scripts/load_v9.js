// SPDX-License-Identifier: Apache-2.0
// T02 / porte V9 : charge k6 sur le cœur (API Features, tuiles MVT, jobs).
// Lancé par core/scripts/load_v9.py (amorçage, cœur + worker, nettoyage) ; budgets p95 ci-dessous,
// gardés contre la dérive par core/tests/test_load_v9.py. Seuil franchi = k6 sort en 99.
import http from "k6/http";
import { check, sleep } from "k6";
import { Counter, Trend } from "k6/metrics";

const BASE = __ENV.BASE_URL || "http://127.0.0.1:8765";
const DURATION = __ENV.DURATION || "60s";
// Facteur de débit (exploration du coude de saturation) ; la porte s'évalue à 1.
const RATE = Number(__ENV.RATE || "1");
const per = (ms) => `${Math.round(ms / RATE)}ms`;
const PTS = __ENV.PTS_TABLE || "bench_load_pts";
const JOBS = __ENV.JOBS_TABLE || "bench_load_jobs";
const HEADERS = { Authorization: "Bearer load", "Content-Type": "application/json" };
// Emprise des points amorcés (cf. measure_tiles._seed).
const W = -4.8,
  S = 42.3,
  E = 8.2,
  N = 51.1;

const tileCold = new Trend("tile_cold", true);
const tileWarm = new Trend("tile_warm", true);
const jobSubmit = new Trend("job_submit", true);
const jobDone = new Trend("job_done", true);
const jobFailed = new Counter("job_failed");
const tile503 = new Counter("tile_503");

export const options = {
  // Charge nominale mixte (~35 req/s + sondes de jobs) sur UN process uvicorn, comme le cœur de
  // production (docker-compose.yml). Mesures : docs/revue/2026-12-23-charge-k6-v9.md.
  scenarios: {
    api: {
      executor: "constant-arrival-rate",
      rate: 10,
      timeUnit: per(1000),
      duration: DURATION,
      preAllocatedVUs: 10,
      maxVUs: 100,
      exec: "api",
    },
    tiles_cold: {
      executor: "constant-arrival-rate",
      rate: 5,
      timeUnit: per(1000),
      duration: DURATION,
      preAllocatedVUs: 10,
      maxVUs: 100,
      exec: "tilesCold",
    },
    tiles_warm: {
      executor: "constant-arrival-rate",
      rate: 20,
      timeUnit: per(1000),
      duration: DURATION,
      preAllocatedVUs: 10,
      maxVUs: 100,
      exec: "tilesWarm",
    },
    jobs: {
      executor: "constant-arrival-rate",
      rate: 1,
      timeUnit: per(2000),
      duration: DURATION,
      preAllocatedVUs: 10,
      maxVUs: 100,
      exec: "jobs",
    },
  },
  thresholds: {
    // SLO slo-api-features-latency-p95 (deploy/observability/.../rules.yaml).
    "http_req_duration{scenario:api}": ["p(95)<200"],
    // V9 : tuile p95 < 250 ms à froid, < 30 ms en cache (measure_tiles.COLD_P95_MS/WARM_P95_MS).
    tile_cold: ["p(95)<250"],
    tile_warm: ["p(95)<30"],
    tile_503: ["count==0"],
    // Jobs : pas de budget chiffré dans V9 ; budgets T02 (soumission 202, puis job terminé).
    job_submit: ["p(95)<500"],
    job_done: ["p(95)<10000"],
    job_failed: ["count==0"],
    // SLO slo-api-5xx-rate : moins de 1 % d'échecs.
    http_req_failed: ["rate<0.01"],
    // Une itération abandonnée faute de VU = charge non délivrée : le p95 mentirait.
    dropped_iterations: ["count==0"],
  },
};

function lonLatToTile(lon, lat, z) {
  const n = 2 ** z;
  const r = (lat * Math.PI) / 180;
  const x = Math.floor(((lon + 180) / 360) * n);
  const y = Math.floor(((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2) * n);
  return [Math.min(Math.max(x, 0), n - 1), Math.min(Math.max(y, 0), n - 1)];
}

function rand(a, b) {
  return a + Math.random() * (b - a);
}

export function setup() {
  const ids = {};
  for (const table of [PTS, JOBS]) {
    const r = http.post(
      `${BASE}/v1/collections`,
      JSON.stringify({ tableName: table, isPublic: true }),
      { headers: HEADERS },
    );
    if (r.status !== 201) throw new Error(`POST /v1/collections ${table} : ${r.status} ${r.body}`);
    ids[table] = r.json("id");
  }
  const rule = {
    id: "nom-court",
    kind: "batch",
    field: "name",
    expression: "size(name) < 8",
    message: "Nom trop long.",
  };
  const p = http.patch(
    `${BASE}/v1/collections/${ids[JOBS]}`,
    JSON.stringify({ attributeRules: [rule] }),
    { headers: HEADERS },
  );
  if (p.status !== 200) throw new Error(`PATCH règles : ${p.status} ${p.body}`);
  return { pts: ids[PTS], jobs: ids[JOBS] };
}

export function api(ids) {
  const lon = rand(W, E - 0.5),
    lat = rand(S, N - 0.5);
  const r = http.get(
    `${BASE}/v1/collections/${ids.pts}/items?limit=100&bbox=${lon},${lat},${lon + 0.5},${lat + 0.5}`,
    {
      headers: HEADERS,
      tags: { name: "items" },
    },
  );
  check(r, { "items 200": (x) => x.status === 200 });
}

function tile(ids, z, x, y) {
  const r = http.get(`${BASE}/v1/collections/${ids.pts}/tiles/${z}/${x}/${y}.mvt`, {
    headers: HEADERS,
    tags: { name: "tile" },
  });
  if (r.status === 503) tile503.add(1);
  check(r, { "tuile 200/204": (x_) => x_.status === 200 || x_.status === 204 });
  // Classement par l'en-tête du cœur, jamais par la position dans le scénario :
  // une « froide » servie en hit n'est pas une mesure à froid.
  const cache = r.headers["X-Tile-Cache"];
  if (cache === "miss") tileCold.add(r.timings.duration);
  else if (cache === "hit") tileWarm.add(r.timings.duration);
}

export function tilesCold(ids) {
  const z = Math.floor(rand(0, 15));
  const [x, y] = lonLatToTile(rand(W, E), rand(S, N), z);
  tile(ids, z, x, y);
}

const WARM = [];
for (let dx = -1; dx <= 1; dx++) {
  for (let dy = -1; dy <= 1; dy++) {
    const [x, y] = lonLatToTile(2.35, 48.85, 11);
    WARM.push([11, x + dx, y + dy]);
  }
}

export function tilesWarm(ids) {
  const [z, x, y] = WARM[Math.floor(Math.random() * WARM.length)];
  tile(ids, z, x, y);
}

export function jobs(ids) {
  const base = `${BASE}/v1/collections/${ids.jobs}/quality-checks`;
  const t0 = Date.now();
  const r = http.post(base, "{}", { headers: HEADERS, tags: { name: "job_submit" } });
  jobSubmit.add(r.timings.duration);
  if (r.status !== 202) {
    jobFailed.add(1);
    return;
  }
  const id = r.json("id");
  for (let i = 0; i < 240; i++) {
    sleep(0.25);
    const g = http.get(`${base}/${id}`, { headers: HEADERS, tags: { name: "job_poll" } });
    const status = g.status === 200 ? g.json("status") : "failed";
    if (status === "done") {
      jobDone.add(Date.now() - t0);
      return;
    }
    if (status === "failed") break;
  }
  jobFailed.add(1);
}

export function handleSummary(data) {
  const out = { stdout: "" };
  const path = __ENV.SUMMARY_JSON;
  if (path) out[path] = JSON.stringify(data, null, 2);
  const lines = Object.entries(data.metrics)
    .filter(([, m]) => m.thresholds)
    .map(([name, m]) => {
      const ok = Object.values(m.thresholds).every((t) => t.ok);
      const v = m.values;
      const shown =
        v["p(95)"] !== undefined
          ? `p95=${v["p(95)"].toFixed(1)} ms med=${v.med.toFixed(1)} ms max=${v.max.toFixed(1)} ms`
          : JSON.stringify(v);
      return `${ok ? "OK " : "KO "} ${name} ${shown}`;
    });
  out.stdout = lines.join("\n") + "\n";
  return out;
}

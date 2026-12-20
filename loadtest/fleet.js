// k6 load test: a fleet of fictional ambulances sending GPS updates.
//
// Model: one virtual user (VU) = one ambulance. Each ambulance PATCHes its
// position every INTERVAL_S seconds (+/-10 % jitter, request time included),
// so the expected steady throughput is AMBULANCES / INTERVAL_S requests/s.
//   500 ambulances / 5 s  =>  100 req/s   (nominal hypothesis)
//
// Run (API must be up):  docker compose --profile loadtest run --rm k6
// Override:              K6_AMBULANCES=500 K6_INTERVAL_S=1 K6_STEADY=2m (stress)
import http from 'k6/http';
import exec from 'k6/execution';
import { check, sleep } from 'k6';
import { Counter, Trend } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8000';
const AMBULANCES = parseInt(__ENV.AMBULANCES || '500', 10);
const INTERVAL_S = parseFloat(__ENV.INTERVAL_S || '5');
const STEADY = __ENV.STEADY || '5m';

function seconds(duration) {
  const m = /^(\d+(?:\.\d+)?)(s|m)$/.exec(duration);
  if (!m) throw new Error(`STEADY must look like 300s or 5m, got ${duration}`);
  return parseFloat(m[1]) * (m[2] === 'm' ? 60 : 1);
}

const RAMP_S = 180; // three 1-minute ramp stages below
const STEADY_S = seconds(STEADY);
const EXPECTED_RPS = AMBULANCES / INTERVAL_S;
// Allow 10 % below the theoretical count (jitter, scheduling, request time).
const MIN_STEADY_UPDATES = Math.floor(EXPECTED_RPS * STEADY_S * 0.9);

// Metrics restricted to the steady phase, so the ramp does not dilute them.
const steadyUpdates = new Counter('steady_location_updates');
const steadyLatency = new Trend('steady_location_latency', true);

export const options = {
  scenarios: {
    fleet: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: '1m', target: Math.round(AMBULANCES * 0.2) },
        { duration: '1m', target: Math.round(AMBULANCES * 0.6) },
        { duration: '1m', target: AMBULANCES },
        { duration: STEADY, target: AMBULANCES },
        { duration: '30s', target: 0 },
      ],
      gracefulRampDown: '10s',
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'], // error rate < 1 %
    checks: ['rate>0.99'],
    steady_location_latency: ['p(95)<300', 'p(99)<1000'], // ms
    steady_location_updates: [`count>=${MIN_STEADY_UPDATES}`], // throughput
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

const ambulanceId = (n) => `AMB-${String(n).padStart(4, '0')}`;
const JSON_HEADERS = { headers: { 'Content-Type': 'application/json' } };
const SETUP_OK = http.expectedStatuses(201, 409);

export function setup() {
  console.log(
    `fleet=${AMBULANCES} interval=${INTERVAL_S}s expected=${EXPECTED_RPS.toFixed(1)} req/s ` +
      `steady=${STEADY_S}s min_steady_updates=${MIN_STEADY_UPDATES}`,
  );
  // Register the fleet idempotently (201 created, 409 already registered).
  for (let start = 1; start <= AMBULANCES; start += 50) {
    const batch = [];
    for (let n = start; n < Math.min(start + 50, AMBULANCES + 1); n++) {
      batch.push(['POST', `${BASE_URL}/ambulances`, JSON.stringify({ id: ambulanceId(n) }),
        {
        ...JSON_HEADERS,
        tags: { name: 'POST /ambulances (setup)' },
        // 409 = already registered by a previous run: expected, not an error.
        responseCallback: SETUP_OK,
      }]);
    }
    for (const res of http.batch(batch)) {
      if (res.status !== 201 && res.status !== 409) {
        throw new Error(`fleet registration failed: HTTP ${res.status} ${res.body}`);
      }
    }
  }
  return { start: Date.now() };
}

// Per-VU state (each VU has its own JS runtime): position of "its" ambulance.
// Fictional coordinates in a box around a city centre; no real routes.
let lat = null;
let lon = null;
const STATUSES = ['available', 'en_route', 'on_site', 'available'];

export default function (data) {
  const n = ((exec.vu.idInTest - 1) % AMBULANCES) + 1;
  if (lat === null) {
    lat = 36.75 + Math.random() * 0.15;
    lon = 10.05 + Math.random() * 0.25;
    sleep(Math.random() * INTERVAL_S); // desynchronise ambulances
  }
  lat += (Math.random() - 0.5) * 0.002;
  lon += (Math.random() - 0.5) * 0.002;

  const body = { latitude: lat, longitude: lon };
  if (Math.random() < 0.05) body.status = STATUSES[Math.floor(Math.random() * STATUSES.length)];

  const res = http.patch(`${BASE_URL}/ambulances/${ambulanceId(n)}/location`,
    JSON.stringify(body), { ...JSON_HEADERS, tags: { name: 'PATCH /ambulances/{id}/location' } });
  check(res, { 'location updated (200)': (r) => r.status === 200 });

  const elapsed = (Date.now() - data.start) / 1000;
  if (elapsed >= RAMP_S && elapsed < RAMP_S + STEADY_S) {
    steadyUpdates.add(1);
    steadyLatency.add(res.timings.duration);
  }

  // Keep the per-ambulance period at INTERVAL_S (+/-10 %), request time included.
  const period = INTERVAL_S * (0.9 + Math.random() * 0.2);
  sleep(Math.max(0, period - res.timings.duration / 1000));
}

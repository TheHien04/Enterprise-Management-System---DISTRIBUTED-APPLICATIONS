import http from 'k6/http'
import { check, sleep } from 'k6'

const baseUrl = (__ENV.BASE_URL || 'http://127.0.0.1:8080').replace(/\/$/, '')
const username = __ENV.DEMO_USERNAME || 'ops01'

export const options = {
  // Keep the default below the gateway's per-minute demo-account limit.
  // Increase VUS explicitly only in an isolated environment with an agreed profile.
  vus: Number(__ENV.VUS || 2),
  duration: __ENV.DURATION || '1m',
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<1000'],
  },
}

export function setup() {
  const response = http.post(
    `${baseUrl}/api/v1/auth/login`,
    JSON.stringify({ username, password: username }),
    { headers: { 'Content-Type': 'application/json' } },
  )
  const ok = check(response, { 'demo login succeeds': (r) => r.status === 200 })
  if (!ok) throw new Error(`Demo login failed with HTTP ${response.status}`)
  return { token: response.json('access_token') }
}

export default function ({ token }) {
  const response = http.get(`${baseUrl}/api/v1/operations/locations?limit=20`, {
    headers: { Authorization: `Bearer ${token}` },
    tags: { endpoint: 'location-search-readonly' },
  })
  check(response, {
    'location search responds successfully': (r) => r.status === 200,
    'location search returns a success envelope': (r) => r.json('success') === true,
  })
  sleep(2)
}

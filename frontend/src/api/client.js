import axios from 'axios'

const base = import.meta.env.VITE_API_BASE_URL || ''
const client = axios.create({
  baseURL: base,
  timeout: 15000,
  headers: { 'Content-Type': 'application/json' }
})

// Mock auth headers: use X-User-Id for demo. In real LMS, this would be a JWT.
// We persist a demo user id in localStorage so student identity is stable.
function getUserHeaders() {
  const uid = localStorage.getItem('ailabs_user_id') || '00000000-0000-0000-0000-000000000001'
  const role = localStorage.getItem('ailabs_role') || 'STUDENT'
  return { 'X-User-Id': uid, 'X-User-Role': role }
}

client.interceptors.request.use(cfg => {
  Object.assign(cfg.headers, getUserHeaders())
  return cfg
})

client.interceptors.response.use(
  res => {
    // Unwrap envelope {success, data, error}
    if (res.data && typeof res.data.success !== 'undefined') {
      if (!res.data.success) {
        const err = new Error(res.data.error?.message || 'Request failed')
        err.code = res.data.error?.code
        err.details = res.data.error?.details
        err.response = res
        throw err
      }
      // Return data wrapper for convenience but keep full envelope
      res.envelope = res.data
      res.data = res.data.data
    }
    return res
  },
  err => {
    // Axios error: try to surface envelope error
    if (err.response?.data?.error) {
      const e = new Error(err.response.data.error.message)
      e.code = err.response.data.error.code
      e.details = err.response.data.error.details
      throw e
    }
    throw err
  }
)

export default client

// Switch role (for testing instructor)
export function setRole(role, userId) {
  localStorage.setItem('ailabs_role', role)
  if (userId) localStorage.setItem('ailabs_user_id', userId)
}

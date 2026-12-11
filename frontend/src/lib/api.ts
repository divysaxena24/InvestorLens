
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL

type TokenProvider = () => Promise<string | null>

interface ApiOptions extends RequestInit {
  getToken: TokenProvider
}

export async function apiRequest<T>(
  path: string,
  { getToken, headers, ...options }: ApiOptions
): Promise<T> {
  if (!API_BASE_URL) {
    throw new Error("NEXT_PUBLIC_API_URL is not configured.")
  }

  const token = await getToken()

  if (!token) {
    throw new Error("Authentication required. Please sign in again.")
  }

  const response = await fetch(`${API_BASE_URL}/api/v1${path}`, {
    ...options,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(options.body instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
      ...headers,
    },
  })

  if (!response.ok) {
    let message = `API request failed (${response.status})`

    try {
      const error = await response.json()
      message = error.detail || message
    } catch {
      // Keep the default error message.
    }

    throw new Error(message)
  }

  if (response.status === 204) {
    return undefined as T
  }

  return response.json() as Promise<T>
}

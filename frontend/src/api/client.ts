interface FieldIssue {
  field: string
  message: string
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly fields: Record<string, string> = {},
  ) {
    super(message)
  }
}

interface ApiOptions {
  method?: 'GET' | 'POST' | 'PUT'
  body?: unknown
  signal?: AbortSignal
}

export async function apiRequest<T>(
  path: string,
  { method = 'GET', body, signal }: ApiOptions = {},
): Promise<T> {
  const headers = new Headers({ Accept: 'application/json' })
  if (method !== 'GET') headers.set('X-Skillion-Request', '1')
  if (body !== undefined) headers.set('Content-Type', 'application/json')

  let response: Response
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers,
      signal,
      credentials: 'same-origin',
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError(0, 'Could not reach Skillion. Check that the API is running and try again.')
  }

  if (response.status === 204) return undefined as T
  const json = response.headers.get('content-type')?.includes('application/json')
  const payload = json ? await response.json() : undefined
  if (response.ok && json) return payload as T

  const detail: string | FieldIssue[] | undefined = payload?.detail
  if (Array.isArray(detail)) {
    const fields: Record<string, string> = Object.create(null)
    for (const issue of detail) {
      const name = issue.field.split('.')[0]
      if (name) fields[name] ??= issue.message
    }
    throw new ApiError(response.status, 'Check the highlighted fields and try again.', fields)
  }
  const fallback = response.status >= 500 || !json
    ? 'Skillion is temporarily unavailable. Check that the API is running and try again.'
    : 'This request could not be completed.'
  throw new ApiError(response.status, typeof detail === 'string' ? detail : fallback)
}

export function errorMessage(error: unknown) {
  return error instanceof ApiError ? error.message : 'Something went wrong. Please try again.'
}

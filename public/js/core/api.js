/* Sunucuyla konuşma. */

/** Sunucunun geri çevirdiği istek; `message` kullanıcıya olduğu gibi gösterilir. */
export class ApiError extends Error {
  constructor(status, message, fields = []) {
    super(message);
    this.status = status;
    this.fields = fields;
  }
}

/** İnternet yok ya da sunucuya ulaşılamıyor. */
export class OfflineError extends Error {
  constructor() {
    super('İnternet bağlantısı yok.');
  }
}

const TIMEOUT = 25000;

export async function request(method, path, body, headers = {}) {
  const isFile = body instanceof Blob || body instanceof ArrayBuffer;
  let response;
  try {
    response = await fetch(`/api/${path}`, {
      method,
      credentials: 'same-origin',
      headers: {
        'X-ParaPusula': '1',
        ...(body !== undefined && !isFile ? { 'Content-Type': 'application/json' } : {}),
        ...headers,
      },
      body: body === undefined || isFile ? body : JSON.stringify(body),
      signal: AbortSignal.timeout?.(TIMEOUT),
    });
  } catch {
    throw new OfflineError();
  }
  const type = response.headers.get('content-type') ?? '';
  if (!type.includes('application/json')) {
    if (response.ok) return response;
    // Tünel ya da barındırma kendi hata sayfasını gösteriyorsa sunucuya ulaşılamamıştır.
    if (response.status >= 500) throw new OfflineError();
    throw new ApiError(response.status, 'İstek yapılamadı.');
  }
  const data = await response.json();
  if (!response.ok) throw new ApiError(response.status, data.error ?? 'İstek yapılamadı.', data.fields);
  return data;
}

export const get = (path) => request('GET', path);

export class ApiError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message);
    this.name = 'ApiError';
  }
}

export class ApiClient {
  constructor(
    private readonly baseUrl =
      import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000',
  ) {}

  async request<T>(path: string, init: RequestInit = {}, token?: string): Promise<T> {
    const headers = new Headers(init.headers);
    if (init.body && !(init.body instanceof FormData)) {
      headers.set('Content-Type', 'application/json');
    }
    if (token) headers.set('Authorization', `Bearer ${token}`);

    let response: Response;
    try {
      response = await fetch(`${this.baseUrl}${path}`, { ...init, headers });
    } catch {
      throw new ApiError(0, 'Không thể kết nối máy chủ. Vui lòng thử lại.');
    }
    if (!response.ok) {
      if (response.status === 401 && token) {
        window.dispatchEvent(new Event('ro-ai-session-expired'));
      }
      let message = 'Yêu cầu không thành công. Vui lòng thử lại.';
      try {
        const body = (await response.json()) as {
          detail?: string | { msg?: string }[];
        };
        if (typeof body.detail === 'string') message = body.detail;
        else if (Array.isArray(body.detail)) {
          message =
            body.detail.map(item => item.msg).filter(Boolean).join(', ') ||
            message;
        }
      } catch {
        // Phản hồi lỗi có thể không phải JSON.
      }
      throw new ApiError(response.status, message);
    }
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  }
}

export const apiClient = new ApiClient();

export interface User {
  id: string;
  email: string;
  created_at?: string;
}

export interface SessionResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: User;
}

export interface Credentials {
  email: string;
  password: string;
}

export type Registration = Credentials;

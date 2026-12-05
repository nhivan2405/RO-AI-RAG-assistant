export function validateEmail(email: string): string | null {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()) ? null : 'Vui lòng nhập email hợp lệ.';
}

export function validatePassword(password: string): string | null {
  return password.length >= 8 ? null : 'Mật khẩu cần ít nhất 8 ký tự.';
}

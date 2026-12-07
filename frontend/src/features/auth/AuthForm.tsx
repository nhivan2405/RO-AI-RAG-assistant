import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from './AuthProvider';
import { validateEmail, validatePassword } from './validation';
import styles from './AuthForm.module.css';

export function AuthForm({ mode }: { mode: 'login' | 'register' }) {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  const isRegister = mode === 'register';

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const invalid = validateEmail(email) || validatePassword(password);
    if (invalid) {
      setError(invalid);
      return;
    }
    setPending(true);
    setError('');
    try {
      if (isRegister) await register({ email: email.trim(), password });
      else await login({ email: email.trim(), password });
      navigate('/', { replace: true });
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : 'Không thể xác thực. Vui lòng thử lại.',
      );
    } finally {
      setPending(false);
    }
  }

  return (
    <div className={styles.card}>
      <p className={styles.eyebrow}>KHÔNG GIAN HỌC TẬP CỦA BẠN</p>
      <h1>{isRegister ? 'Bắt đầu cùng Rô AI' : 'Chào mừng bạn trở lại'}</h1>
      <p className={styles.intro}>
        {isRegister
          ? 'Tạo tài khoản để lưu thư viện và hành trình học tập của riêng bạn.'
          : 'Đăng nhập để tiếp tục khám phá tri thức từ tài liệu của bạn.'}
      </p>
      <form onSubmit={submit} noValidate>
        <label htmlFor="email">Email</label>
        <input
          id="email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={event => setEmail(event.target.value)}
          required
        />
        <label htmlFor="password">Mật khẩu</label>
        <div className={styles.password}>
          <input
            id="password"
            type={visible ? 'text' : 'password'}
            autoComplete={isRegister ? 'new-password' : 'current-password'}
            value={password}
            onChange={event => setPassword(event.target.value)}
            required
          />
          <button
            type="button"
            onClick={() => setVisible(!visible)}
            aria-label={visible ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
          >
            {visible ? 'Ẩn' : 'Hiện'}
          </button>
        </div>
        {error && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}
        <button className={styles.submit} type="submit" disabled={pending}>
          {pending
            ? 'Đang xử lý...'
            : isRegister
              ? 'Tạo tài khoản'
              : 'Đăng nhập'}
        </button>
      </form>
      <p className={styles.switch}>
        {isRegister ? 'Đã có tài khoản?' : 'Chưa có tài khoản?'}{' '}
        <Link to={isRegister ? '/login' : '/register'}>
          {isRegister ? 'Đăng nhập' : 'Đăng ký ngay'}
        </Link>
      </p>
    </div>
  );
}

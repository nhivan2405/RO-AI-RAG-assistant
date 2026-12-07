import styles from './RoPet.module.css';

export type PetState = 'welcome' | 'idle' | 'thinking' | 'reading' | 'success' | 'error' | 'sleep';

interface RoPetProps {
  state?: PetState;
  className?: string;
}

function stateLabel(state: PetState): string {
  const labels: Record<PetState, string> = {
    welcome: 'chào bạn',
    idle: 'chào bạn',
    thinking: 'suy nghĩ',
    reading: 'đọc',
    success: 'vui',
    error: 'báo lỗi',
    sleep: 'ngủ',
  };
  return labels[state];
}

export function RoPet({ state = 'idle', className = '' }: RoPetProps) {
  return (
    <svg
      className={`${styles.pet} ${styles[state]} ${className}`}
      viewBox="0 0 240 245"
      role="img"
      aria-label={`Rô Pet đang ${stateLabel(state)}`}
    >
    <defs>
      <linearGradient id="petBody" x2="1" y2="1">
        <stop stopColor="#fff" />
        <stop offset="1" stopColor="#CFEAE0" />
      </linearGradient>
      <linearGradient id="petFace" x2="1" y2="1">
        <stop stopColor="#131B2B" />
        <stop offset="1" stopColor="#2F4A63" />
      </linearGradient>
      <filter id="petShadow">
        <feDropShadow
          dx="0"
          dy="9"
          stdDeviation="10"
          floodColor="#2F4A63"
          floodOpacity=".25"
        />
      </filter>
    </defs>
      <ellipse cx="120" cy="226" rx="76" ry="11" fill="#131B2B" opacity=".13" />
      <g className={styles.body} filter="url(#petShadow)">
        <path
          d="M70 176c-13 0-20 11-19 24 1 12 16 21 32 18l37-8 37 8c16 3 31-6 32-18 1-13-6-24-19-24z"
          fill="url(#petBody)"
          stroke="#5B91A3"
          strokeWidth="4"
        />
        <path
          d="M50 92c0-34 29-60 70-60s70 26 70 60v47c0 37-30 61-70 61s-70-24-70-61z"
          fill="url(#petBody)"
          stroke="#5B91A3"
          strokeWidth="5"
        />
        <path
          d="M62 91c0-26 25-46 58-46s58 20 58 46v38c0 25-24 45-58 45s-58-20-58-45z"
          fill="url(#petFace)"
        />
        <path
          d="M55 100c-12-4-22 5-22 17s9 20 20 18M185 100c12-4 22 5 22 17s-9 20-20 18"
          fill="#CFEAE0"
          stroke="#5B91A3"
          strokeWidth="4"
        />
        <path
          d="M120 31V17"
          stroke="#5B91A3"
          strokeWidth="5"
          strokeLinecap="round"
        />
        <circle cx="120" cy="13" r="7" fill="#5B91A3" />
        <g className={styles.eyes} fill="#5B91A3">
          <rect x="83" y="94" width="21" height="15" rx="7" />
          <rect x="136" y="94" width="21" height="15" rx="7" />
        </g>
        <path
          d="M108 130q12 10 24 0"
          fill="none"
          stroke="#5B91A3"
          strokeWidth="4"
          strokeLinecap="round"
        />
        <circle cx="120" cy="188" r="7" fill="#5B91A3" />
      </g>
      {state === 'reading' && (
        <path
          d="M73 181q24-12 47 3 23-15 47-3v29q-24-11-47 4-23-15-47-4z"
          fill="#fff"
          stroke="#2F4A63"
          strokeWidth="3"
        />
      )}
    </svg>
  );
}

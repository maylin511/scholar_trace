/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,ts,tsx}'],
  corePlugins: {
    // 与 Element Plus 共存，关闭 preflight 避免样式互相覆盖
    preflight: false,
  },
  theme: {
    extend: {
      colors: {
        // 科技深蓝 · 青蓝主色 · 电光紫点缀
        paper: { DEFAULT: '#f0f2f5', 2: '#e8eaef', 3: '#d8dce4' },
        card: '#ffffff',
        line: { DEFAULT: '#e4e7ed', soft: '#f0f2f5', strong: '#c8ccd4' },
        ink: { DEFAULT: '#1a1a2e', 2: '#3d3d5c', 3: '#6b7280', 4: '#9ca3af' },
        brand: {
          DEFAULT: '#2563eb',
          50: '#eff6ff',
          100: '#dbeafe',
          200: '#bfdbfe',
          300: '#93c5fd',
          400: '#60a5fa',
          500: '#3b82f6',
          600: '#2563eb',
          700: '#1d4ed8',
          800: '#1e40af',
          900: '#1e3a8a',
          dark: '#1e40af',
        },
        accent: { DEFAULT: '#7c3aed', 50: '#f5f3ff', 100: '#ede9fe', 600: '#6d28d9' },
        // 科技感深色背景
        dark: {
          DEFAULT: '#0f0f1e',
          2: '#1a1a2e',
          3: '#16213e',
          card: '#1e1e36',
          border: '#2a2a4a',
        },
      },
      fontFamily: {
        display: [
          '-apple-system',
          'BlinkMacSystemFont',
          '"Segoe UI"',
          '"PingFang SC"',
          '"Microsoft YaHei"',
          'sans-serif',
        ],
        sans: [
          '-apple-system',
          'BlinkMacSystemFont',
          '"Segoe UI"',
          '"PingFang SC"',
          '"Hiragino Sans GB"',
          '"Microsoft YaHei"',
          'sans-serif',
        ],
        mono: ['"JetBrains Mono"', '"Fira Code"', '"Source Code Pro"', 'monospace'],
      },
      boxShadow: {
        card: '0 1px 3px rgba(0,0,0,0.04), 0 4px 12px -4px rgba(37,99,235,0.08)',
        lift: '0 4px 8px rgba(0,0,0,0.06), 0 12px 32px -8px rgba(37,99,235,0.15)',
        glow: '0 0 20px -4px rgba(37,99,235,0.3)',
      },
      backgroundImage: {
        'tech-grid':
          'linear-gradient(rgba(37,99,235,0.03) 1px, transparent 1px), linear-gradient(90deg, rgba(37,99,235,0.03) 1px, transparent 1px)',
        'tech-gradient': 'linear-gradient(135deg, #1e3a8a 0%, #2563eb 50%, #7c3aed 100%)',
      },
      backgroundSize: {
        grid: '24px 24px',
      },
    },
  },
  plugins: [],
}

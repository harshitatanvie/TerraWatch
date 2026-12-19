/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          950: '#060c18',
          900: '#0b1220',
          850: '#0f172a',
          800: '#162033',
          700: '#1e293b',
          600: '#334155',
        },
        terra: {
          green: '#10b981',
          greenDark: '#059669',
          orange: '#f97316',
          orangeDark: '#ea580c',
          red: '#ef4444',
          blue: '#3b82f6',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
    },
  },
  plugins: [],
};

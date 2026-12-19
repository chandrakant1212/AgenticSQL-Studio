import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "#F7F7F5",
        surface: "#FFFFFF",
        sidebar: "#F1F1EE",
        panel: "#F3F3F0",
        line: "#E4E4E0",
        "line-strong": "#D0D0CA",
        ink: "#171717",
        "ink-secondary": "#52524E",
        "ink-muted": "#787872",
        "code-bg": "#18181B",
        "code-surface": "#222225",
        "code-border": "#2E2E32",
        tealbrand: "#0F766E",
      },
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "-apple-system", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;

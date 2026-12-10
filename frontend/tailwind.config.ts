import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        studio: {
          bg: "#090B10",
          panel: "#111520",
          card: "#171C2B",
          border: "#252C40",
          accent: "#6366F1",
          accentHover: "#4F46E5",
          cyan: "#06B6D4",
        },
      },
    },
  },
  plugins: [],
};

export default config;

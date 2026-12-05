/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#19293A",
        soft: "#526273",
        slate: "#364A5E",
        line: "#D5DCE3",
        wash: "#F0F3F6",
        paper: "#FFFFFF",
        queue: "#F7F8FA",
        inset: "#E8EDF2",
        mast: "#14283F",
        action: "#284F73",
        actionHover: "#193B5B",
        accent: "#396B99",
        risk: "#794B10",
        amber: "#FBF2DF",
        reviewEdge: "#A47025",
        green: "#216347",
        successSurface: "#EDF5EF",
        decline: "#893B49",
        declineSurface: "#FAF0F1",
      },
      fontFamily: {
        sans: ["Inter", "Segoe UI", "Microsoft YaHei UI", "sans-serif"],
        mono: ["IBM Plex Mono", "Consolas", "monospace"],
        serif: ["Georgia", "Times New Roman", "serif"],
      },
    },
  },
  plugins: [],
};

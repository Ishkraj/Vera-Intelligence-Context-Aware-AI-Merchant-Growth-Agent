/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Poppins", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      colors: {
        magic: {
          purple: "#4217BC",
          deep: "#281080",
          pink: "#ED1479",
          lavender: "#F2ECFF",
          bg: "#F7F5FC",
          ink: "#191524",
        },
      },
    },
  },
  plugins: [],
};

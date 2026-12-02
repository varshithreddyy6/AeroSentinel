/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // Jocata-faithful palette: deep midnight navy + confident electric blue
        // on calm, near-white surfaces. Tuned to the reference's trust aesthetic.
        navy: {
          950: "#050E22",
          900: "#0A1E3F",
          800: "#0E2A52",
          700: "#16396B",
          600: "#1D4F86",
        },
        brand: {
          50: "#EAF1FF",
          100: "#D2E0FF",
          200: "#A6C2FF",
          300: "#79A3FF",
          400: "#4D83FA",
          500: "#2B62E0",
          600: "#1D4ED8",
          700: "#1A40AE",
          800: "#1A3688",
          900: "#172F6E",
        },
        ink: {
          900: "#0B1220",
          800: "#152033",
          700: "#1F2937",
          600: "#334155",
          500: "#4B5563",
          400: "#6B7280",
          300: "#9CA3AF",
          200: "#CBD5E1",
        },
        canvas: "#F5F7FB",
        surface: "#FFFFFF",
        line: "#E6EAF2",
        success: "#15A34A",
        warning: "#D97706",
        danger: "#DC2626",
        info: "#2563EB",
      },
      fontFamily: {
        sans: [
          "Inter",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "Roboto",
          "Helvetica Neue",
          "Arial",
          "sans-serif",
        ],
        display: [
          "Sora",
          "Inter",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "sans-serif",
        ],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      boxShadow: {
        card: "0 1px 2px rgba(11, 18, 32, 0.04), 0 10px 30px -16px rgba(11, 18, 32, 0.18)",
        "card-hover":
          "0 2px 4px rgba(11, 18, 32, 0.05), 0 20px 44px -18px rgba(27, 78, 216, 0.35)",
        hero: "0 30px 70px -30px rgba(5, 14, 34, 0.7)",
      },
      borderRadius: {
        xl: "14px",
        "2xl": "18px",
        "3xl": "24px",
      },
      maxWidth: {
        page: "1200px",
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(16px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "fade-in": {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" },
        },
        "fade-down": {
          "0%": { opacity: "0", transform: "translateY(-16px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "pulse-ring": {
          "0%": { boxShadow: "0 0 0 0 rgba(34, 197, 94, 0.45)" },
          "70%": { boxShadow: "0 0 0 8px rgba(34, 197, 94, 0)" },
          "100%": { boxShadow: "0 0 0 0 rgba(34, 197, 94, 0)" },
        },
        float: {
          "0%, 100%": { transform: "translateY(0)" },
          "50%": { transform: "translateY(-10px)" },
        },
        "sweep": {
          "0%": { transform: "rotate(0deg)" },
          "100%": { transform: "rotate(360deg)" },
        },
      },
      animation: {
        "fade-up": "fade-up 0.6s ease-out both",
        "fade-in": "fade-in 0.5s ease-out both",
        "fade-down": "fade-down 0.6s ease-out both",
        "pulse-ring": "pulse-ring 2s infinite",
        float: "float 6s ease-in-out infinite",
        sweep: "sweep 6s linear infinite",
      },
    },
  },
  plugins: [],
};

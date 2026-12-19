import { createTheme } from "@mui/material/styles";
import { RISK_HEX } from "./risk";

// One restrained light theme for a dispatch console: a single neutral surface,
// tabular figures so numeric columns align, colour reserved for risk. Risk
// colours are exposed as theme tokens so components never hard-code hex.
declare module "@mui/material/styles" {
  interface Palette {
    risk: typeof RISK_HEX;
  }
  interface PaletteOptions {
    risk?: typeof RISK_HEX;
  }
}

const theme = createTheme({
  palette: {
    mode: "light",
    background: { default: "#f4f5f7", paper: "#ffffff" },
    primary: { main: "#1f3a5f" },
    text: { primary: "#1a1f29", secondary: "#55607a" },
    divider: "#dce0e8",
    risk: RISK_HEX,
  },
  typography: {
    fontFamily: ['"Roboto"', "system-ui", "Arial", "sans-serif"].join(","),
    fontSize: 13,
    h6: { fontWeight: 600, letterSpacing: 0.2 },
    subtitle2: { fontWeight: 600 },
  },
  shape: { borderRadius: 6 },
  components: {
    MuiCssBaseline: {
      styleOverrides: {
        // Tabular figures everywhere, so times, miles and speeds line up.
        "html, body, #root": { height: "100%", margin: 0 },
        ".tnum": { fontVariantNumeric: "tabular-nums" },
      },
    },
    MuiPaper: {
      defaultProps: { elevation: 0 },
      styleOverrides: { root: { border: "1px solid #dce0e8" } },
    },
    MuiButton: { defaultProps: { disableElevation: true } },
  },
});

export default theme;
